import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import { metres } from "./ArchitectureStudy";
import DesignStudy from "./DesignStudy";

jest.mock("@/org/context/AuthContext", () => ({ useAuth: () => ({ user: { role:"direction" } }) }));
jest.mock("@/org/lib/api", () => ({__esModule:true, default:{ get:jest.fn(), post:jest.fn() }}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const base = "/projects/test/design";
const text = "Studio 7 × 5 m, murs 20 cm et cloisons 10 cm";
const rooms = [
  {name:"Entrée",area:3,count:1,group:"circulation"},
  {name:"Séjour avec coin nuit",area:18,count:1,group:"living"},
  {name:"Cuisine ouverte",area:5,count:1,group:"service"},
  {name:"Salle d'eau avec WC",area:4,count:1,group:"service"},
];
const envelope = {width:7,depth:5,wall:.2,partition:.1,min_door:.8};
const analysis = {program:{version:"2.8", building_type:"studio", levels:1},studio:true,rooms,envelope,constraints:["Entrée au nord"],notes:[],instructions:[]};
const line = [[100,300],[200,400]];
const polygon = [[3000,3500],[5000,3500],[5000,5000],[3000,5000]];
const plan = {kind:"architecture", dimensions:[[0,0,7000,100,100],[1,0,5000,100,100],[1,300,1100,600,600]],width:7,depth:5,envelope,area:29.95,requested_area:30,
  cells:rooms.map((r,i)=>({...r,number:i+1,requested:r.area,area:i===1?17.95:r.area,
    polygon,label:[1000+i*1500,3300]})),
  geometry:{walls:[polygon],partitions:[polygon],doors:[line],windows:[line],fixtures:[line],sanitary:[line],limits:[line]},
};
const form = {...envelope, layout:"horizontal",grouped:true,rooms,text,lang:"fr",engine:"2.8"};
const variant = {id:"first", cells:plan.cells, area:plan.area, reasons:["Conserver les surfaces."], score:9};
const report = {feasible:true,token:"test-only",issues:[],
  requirements:[{id:"R1",source:"Entrée au nord",status:"applied",message:"Orientation nord"}],
  variants:[variant,{...variant,id:"second"}]};
const approved = {...form,token:report.token,confirmed:true,variant:"second"};
async function check(data=report) {
  api.post.mockResolvedValueOnce({data});
  await click("design-feasibility");
}
const diagram = {width:7,depth:3,area:21,outdoor:0,cells:[{...rooms[1],area:21,number:1,x:0,y:0,w:7,h:3}]};
let client,host,root;
const find = id => host.querySelector('[data-testid="'+id+'"]');
const click = id => act(async () => find(id).click());
async function setField(id,value) {
  await act(async () => {
    const el = find(id);
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
    el.dispatchEvent(new Event(el.tagName==="SELECT" ? "change" : "input",{bubbles:true}));
  });
}

async function mount(lang="fr") {
  localStorage.setItem("smk_lang",lang);
  await act(async () => root.render(<QueryClientProvider client={client}>
    <LangProvider><DesignStudy id="test"/></LangProvider>
  </QueryClientProvider>));
}

async function analyse(lang="fr") {
  await mount(lang);
  await setField("design-text",text);
  api.post.mockResolvedValueOnce({data:analysis});
  await click("design-analyse");
  expect(api.post).toHaveBeenLastCalledWith(base+"/analyse",{text,lang});
}

beforeEach(() => {
  jest.resetAllMocks();
  api.get.mockResolvedValue({data:{items:[]}});
  client = new QueryClient({ defaultOptions:{ queries:{ retry:false } } });
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  client.clear();
  localStorage.clear();
});

test("only a reviewed and confirmed variant draws, saves or exports", async () => {
  await analyse();
  expect(find("design-studio")).toBeNull();
  expect(find("design-architecture").checked).toBe(true);
  expect(find("design-depth").value).toBe("5");
  expect(find("design-min_door").value).toBe("0.8");
  expect(find("design-draw").disabled).toBe(true);
  await setField("design-wall","20 cm");
  await setField("design-partition","100 mm");
  await setField("design-width","7,00");
  await check();
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",form);
  expect(find("design-comparison").textContent).toContain("29,95");
  expect(find("design-comparison").textContent).toContain("-0,28 %");
  expect(find("design-requirements").textContent).toContain("Appliquée");
  expect(find("design-plan")).toBeNull();
  await click("design-draw");
  expect(api.post).toHaveBeenCalledTimes(2);
  await click("design-confirm");
  await click("design-variant-1");
  expect(find("design-confirm").checked).toBe(false);
  expect(find("design-draw").disabled).toBe(true);
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",approved);
  expect(find("architecture-svg").querySelectorAll("circle")).toHaveLength(4);
  expect(find("design-plan").textContent).not.toContain("fenêtres hautes");
  await click("architecture-dimensions");
  expect(find("architecture-svg").querySelector('[data-layer="dimensions"]').textContent).toBe("800");
  api.post.mockResolvedValueOnce({data:{id:"a"}});
  await click("design-save");
  expect(api.post).toHaveBeenLastCalledWith(base+"/save",approved);
  for(const fmt of ["dxf","pdf","png"]) {
    api.post.mockRejectedValueOnce({response:{status:409,data:{detail:"Variante à vérifier."}}});
    await click("design-"+fmt);
    expect(api.post).toHaveBeenLastCalledWith(base+"/export/"+fmt,approved,{responseType:"blob"});
    expect(host.querySelector('[role="alert"]').textContent).toContain("Variante");
  }
  await setField("room-area-0","4");
  for(const id of ["design-plan","design-confirm","design-pdf"]) expect(find(id)).toBeNull();
  await setField("design-text","Entrée à l’est");
  expect(find("design-feasibility").disabled).toBe(true);
});

test("incomplete, infeasible or blocked requirements prevent drawing, including in English", async () => {
  await analyse("en");
  for(const [key,value] of [["depth",""],["wall","? cm"],["min_door","79 cm"]]) {
    await setField("design-"+key,value);
    expect(find("design-feasibility").disabled).toBe(true);
    await setField("design-"+key,String(envelope[key]));
  }
  const issues = [{id:"short",severity:"error",location:"Hall",message:"Too narrow",suggestion:"Increase by 1 m"}];
  await check({feasible:false,issues,requirements:[],variants:[]});
  expect(find("design-issues").textContent).toContain("Increase by 1 m");
  expect(find("design-confirm")).toBeNull();
  expect(find("design-draw").disabled).toBe(true);
  await check({...report, requirements:[{...report.requirements[0],status:"blocked"}]});
  expect(find("design-requirements").textContent).toContain("Blocking");
  expect(find("design-draw").disabled).toBe(true);
  await check();
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:diagram});
  await click("design-draw");
  expect(find("design-plan")).toBeNull();
  expect(host.querySelector('[role="alert"]').textContent).toContain("requested sketch");
  await click("design-architecture");
  expect(find("design-scope").textContent).toContain("not applied");
  api.post.mockResolvedValueOnce({data:diagram});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",
    {width:7,layout:"horizontal",grouped:true,rooms,text,lang:"en",studio:false});
});

test("saved architectural study is read only until a fresh check and approval",async () => {
  api.get.mockResolvedValueOnce({data:{items:[{id:"saved",created:"2026-12-24",area:29.95,count:4}]}});
  await mount();
  for (let i=0;i<20&&!find("design-history");i++)
    await act(async () => { await new Promise(r=>setTimeout(r,10)); });
  api.get.mockResolvedValueOnce({data:{study:approved,plan}});
  await setField("design-history","saved");
  expect(find("architecture-svg")).toBeTruthy();
  for(const id of ["design-pdf","design-dxf","design-png","design-save","design-draw"]) await click(id);
  expect(api.post).not.toHaveBeenCalled();
  await check();
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",form);
  expect(find("design-confirm").checked).toBe(false);
  expect(find("design-plan")).toBeNull();
});

test("dimension parser accepts metric units and rejects truncated or ambiguous input",() => {
  for(const value of ["0,2", "0,2 m","20 cm", "200MM", ".20"]) expect(metres(value)).toBe(.2);
  for(const value of [null,"", "1.2.3", "1 ft", "0.4 mm", "-1", "0", "Infinity", "20 80"]) {
    expect(metres(value)).toBeNull();
  }
});

test("an inconsistent or critical preview never reaches the drawing or exports", async () => {
  await analyse();
  for (const patch of [{width:12}, {issues:[{severity:"critical",message:"Collision"}]}]) {
    await check();
    await click("design-confirm");
    api.post.mockResolvedValueOnce({data:{...plan,...patch}});
    await click("design-draw");
    expect(find("design-plan")).toBeNull();
    expect(find("design-pdf")).toBeNull();
    expect(find("design-confirm")).toBeNull();
    expect(host.querySelector('[role="alert"]')).toBeTruthy();
  }
});

test("a proposed room area changes only the form after confirmation and invalidates drawings",async () => {
  await analyse();
  await check();
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  await click("design-edit-open");
  const phrase = "Passe le séjour à 20 m²";
  await setField("design-edit-text",phrase);
  const result = {data:{index:1,area:20,name:rooms[1].name}};
  api.post.mockResolvedValueOnce(result);
  await click("design-edit-propose");
  expect(api.post).toHaveBeenLastCalledWith(base+"/edit",{text:phrase,lang:"fr",rooms});
  expect(find("design-edit-proposal").textContent).toContain("18,00 m² → 20,00 m²");
  expect(find("room-area-1").value).toBe("18");
  expect(find("design-plan")).toBeTruthy();
  await click("design-edit-cancel");
  expect(find("design-edit-proposal")).toBeNull();
  expect(find("design-plan")).toBeTruthy();
  await setField("design-edit-text",phrase);
  api.post.mockResolvedValueOnce(result);
  await click("design-edit-propose");
  await click("design-edit-apply");
  expect(find("design-text").value).toBe(text);
  expect(find("room-area-1").value).toBe("20");
  expect(find("design-total").textContent).toContain("32 m²");
  for(const id of ["design-plan","design-confirm","design-variants","design-dxf","design-edit-proposal"]) {
    expect(find(id)).toBeNull();
  }
  expect(find("design-draw").disabled).toBe(true);
  await check({feasible:false,issues:[]});
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",
    {...form,rooms:rooms.map((row,i)=>i===1?{...row,area:20}:row)});
});

test("an ambiguous, stale or cancelled English edit cannot change a room",async () => {
  await analyse("en");
  await click("design-edit-open");
  const phrase = "Set the kitchen to 6 m²";
  await setField("design-edit-text",phrase);
  api.post.mockRejectedValueOnce({response:{status:422,data:{detail:"Please specify the room."}}});
  await click("design-edit-propose");
  expect(api.post).toHaveBeenLastCalledWith(base+"/edit",{text:phrase,lang:"en",rooms});
  expect(host.querySelector('[role="alert"]').textContent).toBe("Please specify the room.");
  expect(find("design-edit-apply")).toBeNull();
  api.post.mockResolvedValueOnce({data:{index:1,area:6,name:rooms[2].name}});
  await click("design-edit-propose");
  expect(find("design-edit-apply")).toBeNull();
  api.post.mockResolvedValueOnce({data:{index:2,area:6,name:rooms[2].name}});
  await click("design-edit-propose");
  expect(find("design-edit-proposal").textContent).toContain("5.00 m² → 6.00 m²");
  await setField("room-area-0","2.95");
  expect(find("design-edit-apply")).toBeNull();
  expect(find("room-area-2").value).toBe("5");
});
