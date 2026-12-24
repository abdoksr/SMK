import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import DesignStudy from "./DesignStudy";

jest.mock("@/org/context/AuthContext", () => ({useAuth:()=>({user:{role:"direction"}})}));
jest.mock("@/org/lib/api", () => ({__esModule:true,default:{get:jest.fn(),post:jest.fn()}}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const path = "/projects/example/design";
const rooms = [
  {name:"Séjour",area:20,count:1,group:"living"},
  {name:"Chambre 1",area:10,count:1,group:"private"}
];
const envelope = {width:7, depth:5, wall:.2, partition:.1, min_door:.8};
const study = {text:"Étude fictive",lang:"fr",layout:"horizontal",grouped:true,engine:"2.8",rooms,...envelope};
const source = {id:"initial",kind:"architecture",area:30,requested_area:30,envelope,width:7,depth:5,
  geometry:{windows:[[[0,0],[1300,0]]]},
  cells:rooms.map((r,i)=>({...r,number:i+1,role:i?"bedroom":"living",requested:r.area,
    polygon:[[0,0],[1000,0],[1000,2200],[0,2200]],label:[500,1200]}))};
const proposal = {id:"changed",area:30,cells:source.cells,changes:["Nouvelle fenêtre dans la chambre."],reasons:["Façade disponible."]};
const report = {feasible:true,token:"draft",variants:[proposal,{...proposal,id:"other"}],issues:[]};
const instruction = "Ajoute une fenêtre dans la chambre 1";
const body = {source_id:"original",instruction,locked_rooms:[1],lock_envelope:false,lang:"fr"};
const accepted = {...body,token:report.token,variant:proposal.id,confirmed:true};
const revision = {...source,id:proposal.id,revision:{number:1,instruction,parent_id:"original",locked_rooms:[1],lock_envelope:false}};
const items = [{id:"original",created:"2026-12-24",count:2,area:30},
  {id:"child",revision:1,created:"2026-12-24",count:2,area:30}];

let host, root, client;
const find = id=>host.querySelector('[data-testid="'+id+'"]');
const click = id=>act(async()=>find(id).click());
async function change(id, value) {
  await act(async()=>{
    const el = find(id);
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
    el.dispatchEvent(new Event(el.tagName==="SELECT" ? "change" : "input",{bubbles:true}));
  });
}
async function response(id, data) {
  api.post.mockResolvedValueOnce({data});
  await click(id);
}
async function mount(lang="fr") {
  localStorage.setItem("smk_lang",lang);
  await act(async()=>root.render(<QueryClientProvider client={client}>
    <LangProvider><DesignStudy id="example"/></LangProvider>
  </QueryClientProvider>));
  for (let i=0; i<20&&!find("design-history");i++) await act(async()=>{await new Promise(r=>setTimeout(r,10));});
}
async function begin(lang="fr") {
  await mount(lang);
  await change("design-history","original");
  await click("revision-start");
  await change("revision-instruction",instruction);
  await click("revision-lock-envelope");
  await click("revision-lock-1");
}
async function proposalWithApproval() {
  await response("revision-propose",report);
  await click("revision-confirm");
}

beforeEach(()=>{
  jest.resetAllMocks();
  api.get.mockImplementation(async url=>{
    if (url.endsWith("/history/original")) return {data:{study,plan:source}};
    if (url.endsWith("/history/child")) return {data:{study,plan:revision}};
    return {data:{items}};
  });
  client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});
afterEach(async()=>{
  await act(async()=>root.unmount());
  client.clear(); host.remove(); localStorage.clear();
});

test("editing a new preview explicitly saves the parent once",async()=>{
  await mount();
  await change("design-text",study.text);
  await response("design-analyse",{program:{version:"2.8"},rooms,envelope,instructions:[],notes:[]});
  await response("design-feasibility",report);
  await click("design-confirm");
  await response("design-draw",source);
  expect(find("revision-start").textContent).toContain("Enregistrer");
  expect(api.post.mock.calls.some(c=>c[0].endsWith("/save"))).toBe(false);
  await response("revision-start",{id:"original"});
  expect(api.post).toHaveBeenLastCalledWith(path+"/save",{...study,token:"draft",variant:proposal.id,confirmed:true});
  expect(find("revision-lock-envelope").checked).toBe(true);
  expect(find("revision-source")).toBeTruthy();
  expect(find("revision-propose").disabled).toBe(true);
  await click("revision-cancel");
  await click("revision-start");
  expect(api.post.mock.calls.filter(c=>c[0].endsWith("/save"))).toHaveLength(1);
});

test("a saved source keeps its own locks, consent and downloads separate from its child",async()=>{
  await begin();
  await response("revision-propose",report);
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/propose",body);
  expect(find("revision-comparison").textContent).toContain("Avant");
  expect(find("revision-changes").textContent).toContain("fenêtre");
  expect(find("revision-preview").disabled).toBe(true);
  expect(find("revision-save")).toBeNull();
  await click("revision-confirm");
  await response("revision-preview",revision);
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/preview",accepted);
  expect(find("revision-result").querySelector("svg")).toBeTruthy();
  await click("revision-compare");
  expect(find("revision-save")).toBeNull();
  expect(find("revision-dxf")).toBeNull();
  await click("revision-compare");
  for (const fmt of ["dxf","pdf","png"]) {
    api.post.mockRejectedValueOnce({response:{status:409,data:{detail:"Erreur temporaire"}}});
    await click("revision-"+fmt);
    expect(api.post).toHaveBeenLastCalledWith(path+"/revision/export/"+fmt,accepted,{responseType:"blob"});
    expect(find("revision-instruction").value).toBe(instruction);
  }
  await response("revision-save",{id:"child"});
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/save",accepted);
  expect(find("revision-save")).toBeNull();
  await click("revision-open-saved");
  expect(api.get).toHaveBeenLastCalledWith(path+"/history/child");
  expect(find("design-saved-version").textContent).toContain(instruction);
  expect(find("design-feasibility")).toBeNull();
  expect(find("design-draw")).toBeNull();
  expect(find("saved-confirm").checked).toBe(false);
  await click("saved-pdf");
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/save",accepted);
  await click("saved-confirm");
  api.post.mockRejectedValueOnce({response:{status:409,data:{detail:"Erreur temporaire"}}});
  await click("saved-pdf");
  expect(api.post).toHaveBeenLastCalledWith(path+"/history/child/export/pdf",{lang:"fr",confirmed:true},{responseType:"blob"});
  await click("revision-start");
  expect(find("revision-lock-envelope").checked).toBe(false);
  expect(find("revision-lock-1").checked).toBe(true);
  await click("revision-cancel");
  expect(find("saved-confirm").checked).toBe(false);
  await click("revision-parent");
  expect(api.get).toHaveBeenLastCalledWith(path+"/history/original");
  expect(find("saved-confirm").checked).toBe(false);
  expect(find("design-architecture")).toBeTruthy();
});

test("changing option, instruction, room locks or envelope invalidates every stale approval",async()=>{
  await begin();
  await proposalWithApproval();
  await click("revision-variant-1");
  expect(find("revision-confirm").checked).toBe(false);
  expect(find("revision-preview").disabled).toBe(true);
  await click("revision-confirm");
  await response("revision-preview",{...revision,id:"other"});
  expect(find("revision-save")).toBeTruthy();
  await click("revision-lock-1");
  expect(find("revision-result")).toBeNull();
  expect(find("revision-report")).toBeNull();
  await proposalWithApproval();
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/propose",{...body,locked_rooms:[]});
  await click("revision-lock-envelope");
  expect(find("revision-confirm")).toBeNull();
  await proposalWithApproval();
  await change("revision-instruction","Optimise les circulations");
  expect(find("revision-report")).toBeNull();
  expect(find("revision-source")).toBeTruthy();
});

test("blocked proposals and a stale preview never expose the save or export actions",async()=>{
  await begin("en");
  const critical = {severity:"critical",message:"Door collision",suggestion:"Clear the entrance"};
  await response("revision-propose",{...report,issues:[critical]});
  expect(find("revision-report").textContent).toContain("Clear the entrance");
  expect(find("revision-confirm")).toBeNull();
  for (const patch of [{issues:[critical]}, {revision:{...revision.revision,parent_id:"unrelated"}}, {id:"unexpected"}]) {
    await proposalWithApproval();
    expect(api.post).toHaveBeenLastCalledWith(path+"/revision/propose",{...body,lang:"en"});
    await response("revision-preview",{...revision,...patch});
    expect(find("revision-result")).toBeNull();
    expect(find("revision-save")).toBeNull();
    expect(find("revision-dxf")).toBeNull();
    expect(find("revision-confirm")).toBeNull();
    expect(host.querySelector('[role="alert"]').textContent).toContain("differs");
    expect(find("revision-instruction").value).toBe(instruction);
  }
});
