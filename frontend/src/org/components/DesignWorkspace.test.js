import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import DesignStudy from "./DesignStudy";
import { levelExample, levelMatch } from "./LevelStudy";
import { cadEdits } from "./CadStudy";

jest.mock("@/org/context/AuthContext",()=>({useAuth:()=>({user:{role:"direction"}})}));
jest.mock("@/org/lib/api",()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn()}}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let host, root, client;
const path = "/projects/project/design";
const find = id=>host.querySelector('[data-testid="'+id+'"]');
const click = id=>act(async()=>find(id).click());
const tick = ()=>act(async()=>{await new Promise(resolve=>setTimeout(resolve,12));});
async function field(id,value) {
  await act(async()=>{
    const el = find(id);
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
    el.dispatchEvent(new Event(el.tagName==="SELECT"?"change":"input",{bubbles:true}));
  });
}
async function mount(lang="fr") {
  localStorage.setItem("smk_lang",lang);
  await act(async()=>root.render(
    <QueryClientProvider client={client}><LangProvider><DesignStudy id="project"/></LangProvider></QueryClientProvider>
  ));
}
beforeEach(()=>{
  jest.resetAllMocks();
  api.get.mockResolvedValue({data:{items:[]}});
  client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});
afterEach(async()=>{
  await act(async()=>root.unmount());
  client.clear();host.remove();localStorage.clear();
});
const polygon = [[15,15],[3000,15],[3000,4015],[15,4015]];
const summary = [0,1,2].map(index=>({
  label:index?"R+"+index:"RDC",elevation_mm:3000*index,area:25,usable_area:20,
  cells:[{number:1,name:"Bureau",requested:20,area:20},{number:2,name:"Escalier",requested:5,area:5,automatic:true}],
}));
const report = {feasible:true,token:"verified",floors:summary,issues:[],checks:["Escalier superposé."]};
const preview = {...report,floors:summary.map((floor,index)=>({
  area:25, usable_area:20, requested_area:25, level:{index,label:floor.label,elevation_mm:floor.elevation_mm,
    stairs:{rise_mm:167,going_mm:270,flight_width_mm:900,risers:18}},width:7,depth:5,
  cells:floor.cells.map(c=>({...c,polygon,label:[1000,1000]})),geometry:{walls:[polygon]},kind:"architecture",
}))};

test("levels share only explicitly copied text, switching modes preserves input and never submits",async()=>{
  await mount("en");
  await field("design-text", "House R+2");
  await click("design-to-levels");
  expect(find("levels-text").value).toBe("House R+2");
  await field("levels-text","House R+1");
  await click("design-mode-study");
  expect(find("design-text").value).toBe("House R+2");
  await click("design-mode-levels");
  expect(find("levels-text").value).toBe("House R+1");
  expect(api.post).not.toHaveBeenCalled();
});

test("direct check and explicit approval are required before viewing and exporting the chosen floor",async()=>{
  await mount();
  await click("design-mode-levels");
  await click("levels-example-2");
  const body = {lang:"fr",text:levelExample(2,true)};
  expect(find("levels-text").value).toBe(body.text);
  expect(body.text).toContain("Hauteur d’étage 3 m");
  expect(api.post).not.toHaveBeenCalled();
  api.post.mockResolvedValueOnce({data:report});
  await click("levels-review");
  expect(api.post).toHaveBeenLastCalledWith(path+"/levels/review",body);
  expect(find("levels-report").textContent).toContain("—");
  expect(find("levels-preview").disabled).toBe(true);
  expect(find("levels-architecture-svg")).toBeNull();
  await click("levels-confirm");
  api.post.mockResolvedValueOnce({data:preview});
  const approved={...body,token:report.token,confirmed:true};
  await click("levels-preview");
  expect(api.post).toHaveBeenLastCalledWith(path+"/levels/preview",approved);
  expect(find("levels-architecture-svg")).toBeTruthy();
  expect(find("levels-stair").textContent).toContain("900");
  await click("levels-floor-2");
  expect(find("levels-pdf").textContent).toContain("R+2");
  expect(find("levels-ifc").textContent).toContain("tous les niveaux");
  for(const fmt of ["pdf","dxf","png","ifc"]) {
    api.post.mockRejectedValueOnce({response:{status:503}});
    await click("levels-"+fmt);
    expect(api.post).toHaveBeenLastCalledWith(path+"/levels/export/"+fmt,
      {...approved,index:2},{responseType:"blob"});
  }
  await field("levels-text",body.text+"  ");
  expect(find("levels-confirm")).toBeNull();
  expect(find("levels-architecture-svg")).toBeNull();
  expect(find("levels-dxf")).toBeNull();
});

test("invalid, changed or unverified levels never reach SVG, IFC or CAD",async()=>{
  expect(levelMatch(report,preview)).toBe(true);
  expect(levelMatch(report,{...preview,token:"different"})).toBe(false);
  for (const patch of [{level:{...preview.floors[1].level,elevation_mm:1000}},{usable_area:12},{cells:[]}]) {
    expect(levelMatch(report,{...preview,floors:[preview.floors[0],{...preview.floors[1],...patch},preview.floors[2]]})).toBe(false);
  }
  await mount("en");
  await click("design-mode-levels");
  await click("levels-example-1");
  api.post.mockResolvedValueOnce({data:{feasible:false,issues:[{severity:"critical",message:"Stair cannot fit"}]}});
  await click("levels-review");
  expect(find("levels-report").textContent).toContain("Stair cannot fit");
  expect(find("levels-confirm")).toBeNull();
  api.post.mockResolvedValueOnce({data:report});
  await click("levels-review");
  await click("levels-confirm");
  api.post.mockResolvedValueOnce({data:{...preview,floors:preview.floors.slice(0,2)}});
  await click("levels-preview");
  expect(find("levels-confirm")).toBeNull();
  expect(find("levels-ifc")).toBeNull();
  expect(find("levels-architecture-svg")).toBeNull();
});

const cad = {
  units:"mm",bounds:[-200,-300,8000,5000],geometry:{walls:[polygon]},feasible:true,token:"source",source_id:"hash",
  cells:[1,2].map(n=>({number:n,name:"Space "+n,original_name:"Space "+n,area:12,original_area:12,
    polygon,label:[1200,1200],edges:n===1?["east"]:[]})),
  layers:[{name:"SURFACES",kind:"surfaces",count:2}],issues:[], checks:["Omitted entities · 2"],
};
async function file(name,size=4) {
  await act(async()=>{
    const f = new File(["s".repeat(size)],name);
    Object.defineProperty(find("cad-file"),"files",{configurable:true,value:[f]});
    find("cad-file").dispatchEvent(new Event("change",{bubbles:true}));
  });
}
async function reviewCad(data) {
  api.post.mockResolvedValueOnce({data});
  await click("cad-review");
  await tick();
}

test("DXF selection never uploads automatically and a changed source cannot be substituted",async()=>{
  await mount("en");
  await click("design-mode-dxf");
  await file("drawing.dwg");
  expect(find("cad-review")).toBeNull();
  await file("drawing.dxf",2097153);
  expect(find("cad-review")).toBeNull();
  await file("drawing.dxf");
  expect(api.post).not.toHaveBeenCalled();
  await reviewCad(cad);
  expect(api.post).toHaveBeenCalledWith(path+"/cad/review",
    {file_b64:btoa("ssss"),lang:"en",locked_rooms:[],changes:[]});
  expect(find("cad-result").textContent).toContain("SURFACES");
  expect(find("cad-svg").getAttribute("viewBox").split(" ")[0]*1).toBeLessThan(-200);
  expect(find("cad-export").disabled).toBe(true);
  await click("cad-lock-2");
  expect(find("cad-name-2")).toBeNull();
  expect(find("cad-export")).toBeNull();
  await reviewCad({...cad,source_id:"substituted"});
  expect(host.querySelector('[role="alert"]').textContent).toContain("original");
  expect(find("cad-export")).toBeNull();
  expect(find("cad-original")).toBeTruthy();
  expect(api.post.mock.calls.at(-1)[1].locked_rooms).toEqual([2]);
});

test("DXF only transmits edits against the local original, consent is specific to the new contours",async()=>{
  await mount();
  await click("design-mode-dxf");
  api.get.mockResolvedValueOnce({data:new Blob(["dxf"])});
  await click("cad-example");
  expect(api.post).not.toHaveBeenCalled();
  await reviewCad(cad);
  await field("cad-name-1","Salon");
  await field("cad-edge-1","east");
  expect(find("cad-review").disabled).toBe(true);
  await field("cad-offset-1","+100");
  const request={file_b64:btoa("dxf"),lang:"fr",locked_rooms:[],
    changes:[{number:1,name:"Salon",edge:"east",offset_mm:100}]};
  const changed = {...cad,token:"accepted",cells:[{...cad.cells[0],name:"Salon",area:12.2},{...cad.cells[1],area:11.8}]};
  await reviewCad(changed);
  expect(api.post).toHaveBeenLastCalledWith(path+"/cad/review",request);
  expect(find("cad-areas").textContent).toContain("Salon");
  await click("cad-confirm");
  await click("cad-before");
  expect(find("cad-export")).toBeNull();
  expect(find("cad-areas").textContent).not.toContain("Salon");
  await click("cad-before");
  expect(find("cad-confirm").checked).toBe(false);
  await click("cad-confirm");
  api.post.mockRejectedValueOnce({response:{status:409,data:{detail:"Refaire le contrôle."}}});
  await click("cad-export");
  await tick();
  expect(api.post).toHaveBeenLastCalledWith(path+"/cad/export",{...request,token:"accepted",confirmed:true},{responseType:"blob"});
  expect(find("cad-export")).toBeNull();
  expect(find("cad-offset-1").value).toBe("+100");
  expect(find("cad-original")).toBeTruthy();
});

test("line-only DXF offers layer inspection without editable surfaces, approval or copy",async()=>{
  await mount();
  await click("design-mode-dxf");
  await file("sample.dxf");
  await reviewCad({...cad,cells:[],feasible:false,token:null,issues:[{id:"missing",message:"Contour fermé requis."}]});
  expect(find("cad-svg")).toBeTruthy();
  expect(find("cad-report").textContent).toContain("Contour fermé requis.");
  expect(find("cad-export")).toBeNull();
  expect(find("cad-name-1")).toBeNull();
});

test("DXF offsets are integral, signed and limited to the editable edges of the source",()=>{
  for(const offset of ["+","1,2","1.5","30 mm","0","3e2","3001","-3001"]) {
    expect(cadEdits(cad.cells,{1:{edge:"east",offset}}).invalid).toContain(1);
  }
  expect(cadEdits(cad.cells,{1:{edge:"north",offset:"10"}}).invalid).toContain(1);
  expect(cadEdits(cad.cells,{1:{edge:"east",offset:"-110"}}).changes).toEqual([{number:1,edge:"east",offset_mm:-110}]);
});

test("manual multistorey plan opens stair study with the saved walking direction and entered section dimensions",async()=>{
  await mount();
  await click("design-mode-levels");
  await click("levels-example-2");
  api.post.mockResolvedValueOnce({data:report});
  await click("levels-review");
  await click("levels-confirm");
  const source=JSON.parse(JSON.stringify(preview));
  for (const floor of source.floors) {
    Object.assign(floor.level.stairs,{up:true,run_mm:2160,landing_mm:1120,box:[0,0,1900,3380],
      floor_height_mm:3000,rail_mm:100});
    floor.geometry.stair_route=[[[1500,100],[1500,2900],[450,2900],[450,100]]];
  }
  api.post.mockResolvedValueOnce({data:source});
  await click("levels-preview");
  await field("stair-target","2020");
  await field("stair-slab","200");
  await click("stairs-from-plan");
  expect(find("stairs-width").value).toBe("1900");
  expect(find("stairs-turn").value).toBe("left");
  expect(find("stairs-clearance").value).toBe("2020");
  expect(find("stairs-slab").value).toBe("200");
  await field("stairs-slab","165");
  await click("stairs-back");
  expect(find("levels-confirm").checked).toBe(true);
  expect(find("stair-slab").value).toBe("200");
  expect(api.post).toHaveBeenCalledTimes(2);
});
