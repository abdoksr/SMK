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
  delete URL.createObjectURL; delete URL.revokeObjectURL;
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
  expect(api.post).toHaveBeenLastCalledWith(path+"/save",{...study,balanced:true,token:"draft",variant:proposal.id,confirmed:true});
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

async function protectedRevision(lang="fr", extra={}) {
  api.get.mockImplementation(async url=>url.endsWith("/history/original") ?
    {data:{study,plan:{...source,version:"2.8",engine_version:"2.9",...extra}}} :
    {data:{items}});
  await begin(lang);
}

test("versioned sketches guard original targets and use exact per-room minimums including decimal commas",async()=>{
  await protectedRevision();
  expect(find("revision-protect").checked).toBe(true);
  await response("revision-propose",report);
  const expected={...body,protect_initial:true,protected_minima:{}};
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/propose",expected);
  await click("revision-confirm");
  await click("revision-min-open");
  for (const value of ["3,222","nan","0","1e2","4 m²","-1","12.3.5"]) {
    await change("revision-min-1",value);
    expect(find("revision-propose").disabled).toBe(true);
    expect(find("revision-preview")).toBeNull();
  }
  await change("revision-min-1","19,25");
  expect(find("revision-propose").disabled).toBe(false);
  await response("revision-propose",report);
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/propose",
    {...expected,protected_minima:{"1":19.25}});
  await click("revision-confirm");
  await click("revision-protect");
  expect(find("revision-confirm")).toBeNull();
  expect(find("revision-min-1").value).toBe("19,25");
  await change("revision-min-1","");
  await response("revision-propose",report);
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/propose",{...expected,protect_initial:false});
});

test("explicit trade-off approval is bound to the chosen variant and saved separately",async()=>{
  const original_targets=[{number:1,requested:18.5},{number:2,requested:11.5}];
  const tradeoffs=["Living area 18.5 → 20 m²"];
  const revised = {...proposal,tradeoffs,original_targets,metrics:{area:80,daylight:91,storage:0,circulation:76,privacy:84}};
  const policy = {protect_initial:false,protected_minima:{"1":17.25},original_targets,tradeoffs};
  const withPolicy = {...source,revision:{...revision.revision,...policy,locked_rooms:[],lock_envelope:true}};
  await protectedRevision("en",withPolicy);
  expect(find("revision-min-1").value).toBe("17.25");
  expect(find("revision-protect").checked).toBe(false);
  await response("revision-propose",{...report,variants:[revised,{...revised,id:"other"}]});
  expect(find("revision-metrics").textContent).toContain("Storage");
  expect(find("revision-comparison").textContent).toContain("Original target");
  expect(find("revision-comparison").textContent).toContain("18.50");
  expect(find("revision-tradeoffs").textContent).toContain(tradeoffs[0]);
  await click("revision-confirm");
  expect(find("revision-preview").disabled).toBe(true);
  await click("revision-accept-tradeoffs");
  expect(find("revision-preview").disabled).toBe(false);
  await click("revision-variant-1");
  expect(find("revision-accept-tradeoffs").checked).toBe(false);
  expect(find("revision-confirm").checked).toBe(false);
  await click("revision-variant-0");
  await click("revision-accept-tradeoffs");
  await click("revision-confirm");
  const req = {...accepted,lang:"en",protect_initial:false,protected_minima:{"1":17.25},accept_tradeoffs:true};
  await response("revision-preview",{...revision,revision:{...revision.revision,...policy}});
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/preview",req);
  expect(find("revision-save")).toBeTruthy();
  await click("revision-accept-tradeoffs");
  expect(find("revision-save")).toBeNull();
  expect(find("revision-preview").disabled).toBe(true);
  await click("revision-accept-tradeoffs");
  await response("revision-preview",revision);
  expect(find("revision-save")).toBeNull();
  expect(find("revision-report")).toBeNull();
});

test("compound example is editable as a single request and does not send a message by itself",async()=>{
  await protectedRevision();
  await click("revision-example-3");
  const message=find("revision-instruction").value;
  expect(message).toMatch(/Agrandis .* et ajoute un dressing/);
  expect(api.post).not.toHaveBeenCalled();
  await response("revision-propose",report);
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/propose",
    {...body,instruction:message,protect_initial:true,protected_minima:{}});
});

test("extended layouts only suggest locks or wardrobe edits",async()=>{
  await protectedRevision("en",{...source,extended:"L"});
  expect(find("revision-editor").textContent).toContain("edit the brief");
  await click("revision-example-0");
  expect(find("revision-instruction").value).toBe("Add a wardrobe in Chambre 1");
  await click("revision-example-1");
  expect(find("revision-instruction").value).toBe("Lock the envelope");
  expect(find("revision-example-2")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});

test("a proposed conversion must identify the prior room and preserve locked identities",async()=>{
  await protectedRevision();
  await click("revision-advanced-0");
  const text=find("revision-instruction").value;
  expect(text).toMatch(/Transforme .*Chambre 1 en bureau/);
  const office={...source.cells[1],name:"Bureau",previous_name:"Chambre 1",role:"office"};
  const version = c=>({...report,variants:[{...proposal,cells:[source.cells[0],c]}]});
  await response("revision-propose",version({...office,previous_name:"Cuisine"}));
  expect(find("revision-confirm")).toBeNull();
  await click("revision-lock-2");
  await response("revision-propose",version(office));
  expect(find("revision-confirm")).toBeNull();
  await click("revision-lock-2");
  await response("revision-propose",version(office));
  expect(find("revision-comparison").textContent).toContain("Chambre 1 → Bureau");
  await click("revision-confirm");
  await response("revision-preview",{...revision,engine_version:"2.10",cells:[source.cells[0],office],
    revision:{...revision.revision,instruction:text}});
  expect(find("revision-result").textContent).toContain("Bureau");
  expect(find("revision-ifc")).toBeTruthy();
  await click("revision-compare");
  expect(find("revision-ifc")).toBeNull();
});

test("clarification replies are rechecked, editable and never grant approval", async()=>{
  await protectedRevision();
  await change("revision-instruction","Agrandis la chambre");
  const prompt = clarification=>({feasible:false,token:null,variants:[],issues:[],clarification});
  const room = prompt({key:"room_0",question:"Quelle pièce ?",choices:[{value:"2",label:"Chambre 1"}]});
  const amount = prompt({key:"delta_0",question:"Combien ?",choices:[]});
  await response("revision-propose",room);
  expect(find("revision-confirm")).toBeNull();
  await response("revision-answer-room_0-2",amount);
  expect(api.post.mock.calls.at(-1)[1].answers).toEqual({room_0:"2"});
  await response("revision-back",room);
  expect(api.post.mock.calls.at(-1)[1].answers).toBeUndefined();
  await response("revision-answer-room_0-2",amount);
  await change("revision-answer-amount","0");
  expect(find("revision-answer-submit").disabled).toBe(true);
  await change("revision-answer-amount","0,05");
  await response("revision-answer-submit",report);
  expect(api.post.mock.calls.at(-1)[1].answers).toEqual({room_0:"2",delta_0:"0.05"});
  expect(find("revision-turns").textContent).toContain("Chambre 1");
  expect(find("revision-confirm").checked).toBe(false);
  expect(find("revision-preview").disabled).toBe(true);
  await click("revision-confirm");
  await response("revision-back",amount);
  expect(find("revision-confirm")).toBeNull();
  await change("revision-instruction","Autre demande");
  expect(find("revision-turns")).toBeNull();
  expect(find("revision-clarification")).toBeNull();
});

test("a saved follow-up keeps its referent and authorisation is never reused on edit",async()=>{
  await protectedRevision("en",{revision:{number:1,instruction:"Add a wardrobe",focus_room:2,locked_rooms:[],lock_envelope:true}});
  expect(find("revision-context").textContent).toContain("Current room · Chambre 1");
  await click("revision-follow-up");
  expect(find("revision-instruction").value).toBe("Increase this room");
  expect(find("revision-release").checked).toBe(false);
  await click("revision-release");
  await response("revision-propose",report);
  expect(api.post.mock.calls.at(-1)[1].release_protections).toBe(true);
  await change("revision-instruction","Lock the room");
  expect(find("revision-release").checked).toBe(false);
  expect(find("revision-report")).toBeNull();
});

test("a revised sheet uses the approved revision and its own style, including on reopening",async()=>{
  URL.createObjectURL=jest.fn(()=>"blob:example");
  URL.revokeObjectURL=jest.fn();
  const sheets={presentation:"<svg><text>Furniture</text></svg>",technique:"<svg><text>Dimensions</text></svg>"};
  const plan={...revision,workspace:{sheets}};
  await begin();
  await proposalWithApproval();
  await response("revision-preview",plan);
  expect(find("revision-sheet-presentation").getAttribute("aria-pressed")).toBe("true");
  await click("revision-sheet-technique");
  await click("revision-compare");
  expect(find("revision-pdf")).toBeNull();
  await click("revision-compare");
  expect(find("revision-sheet-technique").getAttribute("aria-pressed")).toBe("true");
  api.post.mockRejectedValueOnce({response:{status:503}});
  await click("revision-pdf");
  expect(api.post).toHaveBeenLastCalledWith(path+"/revision/export/pdf?sheet_style=technique",accepted,{responseType:"blob"});
  await response("revision-save",{id:"child"});
  api.get.mockResolvedValueOnce({data:{study,plan}});
  await click("revision-open-saved");
  await click("saved-confirm");
  expect(find("design-sheet-presentation").getAttribute("aria-pressed")).toBe("true");
  api.post.mockRejectedValueOnce({response:{status:503}});
  await click("saved-png");
  expect(api.post).toHaveBeenLastCalledWith(path+"/history/child/export/png?sheet_style=presentation",
    {lang:"fr",confirmed:true},{responseType:"blob"});
});
