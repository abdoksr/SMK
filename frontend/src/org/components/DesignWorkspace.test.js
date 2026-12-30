import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import DesignStudy from "./DesignStudy";
import { levelExample, levelMatch } from "./LevelStudy";
import { downloadLocal } from "./studyFiles";
import { cadEdits } from "./CadStudy";

jest.mock("@/org/context/AuthContext",()=>({useAuth:()=>({user:{role:"direction"}})}));
jest.mock("@/org/lib/api",()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn()}}));
jest.mock("./studyFiles",()=>({...jest.requireActual("./studyFiles"),downloadLocal:jest.fn()}));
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
  delete URL.createObjectURL;delete URL.revokeObjectURL;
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
  expect(find("levels-sheet-detail").textContent).toContain("classique");
  expect(find("levels-pdf-both")).toBeNull();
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

describe("displayed sheets and downloads",()=>{
  const stacked = {...preview,kind:"levels",floors:preview.floors.map(f=>({...f,workspace:{comfort:[],sheets:{
    presentation:'<svg xmlns="http://www.w3.org/2000/svg"><text>Colour '+f.level.label+'</text></svg>',
    technique:'<svg xmlns="http://www.w3.org/2000/svg"><text>Dimensions '+f.level.label+'</text></svg>'
  }}}))};
  const approved={lang:"fr",text:levelExample(2,true),token:report.token,confirmed:true};
  const file = new Blob(["mock"]);
  const exportFile=async(id,url,request,name)=>{
    api.post.mockResolvedValueOnce({data:file});
    await click(id);
    expect(api.post).toHaveBeenLastCalledWith(path+"/levels/"+url,request,{responseType:"blob"});
    expect(downloadLocal).toHaveBeenLastCalledWith(file,name);
  };
  beforeEach(()=>{
    let count=0;
    URL.createObjectURL=jest.fn(()=>"blob:sheet-"+(++count));
    URL.revokeObjectURL=jest.fn();
  });
  async function showStack(data=stacked) {
    await mount();
    await click("design-mode-levels");
    await click("levels-example-2");
    api.post.mockResolvedValueOnce({data:report});
    await click("levels-review");
    await click("levels-confirm");
    api.post.mockResolvedValueOnce({data});
    await click("levels-preview");
  }
  test("the visible floor and style drive all three 2D exports, IFC stays independent",async()=>{
    await showStack();
    expect(find("levels-sheet-presentation").getAttribute("aria-pressed")).toBe("true");
    expect(find("levels-sheet-preview").querySelector("svg")).toBeNull();
    expect(find("levels-sheet-preview").querySelector("img").alt).toBe("Présentation · RDC");
    await exportFile("levels-pdf","export/pdf?sheet_style=presentation",{...approved,index:0},"SMK-NIVEAU-0-presentation.pdf");
    await click("levels-sheet-zoom");
    expect(find("levels-sheet-zoom").getAttribute("aria-pressed")).toBe("true");
    await click("levels-sheet-technique");
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:sheet-1");
    expect(find("levels-sheet-zoom").getAttribute("aria-pressed")).toBe("false");
    await click("levels-floor-2");
    expect(find("levels-sheet-preview").querySelector("img").alt).toBe("Technique · R+2");
    expect(api.post).toHaveBeenCalledTimes(3);
    const payload = {...approved,index:2};
    for (const fmt of ["pdf","dxf","png"]) {
      await exportFile("levels-"+fmt,"export/"+fmt+"?sheet_style=technique",payload,"SMK-NIVEAU-2-technique."+fmt);
    }
    await exportFile("levels-ifc","export/ifc",payload,"SMK-NIVEAUX.ifc");
    await exportFile("levels-pdf-both","export/pdf?sheet_style=both",payload,"SMK-NIVEAUX-both.pdf");
    await click("levels-sheet-classic");
    expect(find("levels-architecture-svg")).toBeTruthy();
    expect(find("levels-sheet-preview")).toBeNull();
    await exportFile("levels-pdf","export/pdf",payload,"SMK-NIVEAU-2.pdf");
    await click("levels-confirm");
    expect(find("levels-pdf-both")).toBeNull();
  });

  test("restored storeys require fresh approval and use only the history path",async()=>{
    api.get.mockImplementation(async url=>({data:url.endsWith("/history") ?
      {items:[{id:"item",layout:"levels",count:3,created:"2026-12-30",area:75}]} :
      {plan:stacked,study:{text:levelExample(2,false)}}}));
    await mount("en");
    await tick();
    await field("design-history","item");
    await click("levels-floor-1");
    expect(find("levels-sheet-preview").querySelector("img").alt).toBe("Presentation · R+1");
    await click("levels-pdf-both");
    await click("levels-pdf");
    expect(api.post).not.toHaveBeenCalled();
    await click("levels-reprint");
    const payload={confirmed:true,lang:"en",index:1};
    await exportFile("levels-pdf-both","history/item/export/pdf?sheet_style=both",payload,"SMK-NIVEAUX-both.pdf");
    await click("levels-sheet-technique");
    await exportFile("levels-dxf","history/item/export/dxf?sheet_style=technique",payload,"SMK-NIVEAU-1-technique.dxf");
  });

  test("a missing sheet disables the dossier and preserves the interactive classic floor",async()=>{
    await showStack({...stacked,floors:[stacked.floors[0],preview.floors[1],stacked.floors[2]]});
    expect(find("levels-pdf-both")).toBeNull();
    await click("levels-floor-1");
    expect(find("levels-architecture-svg")).toBeTruthy();
    expect(find("levels-sheet-detail").textContent).toContain("classique");
    await exportFile("levels-pdf","export/pdf",{...approved,index:1},"SMK-NIVEAU-1.pdf");
  });
});
