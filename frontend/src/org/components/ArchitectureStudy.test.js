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
const form = {...envelope, layout:"horizontal",grouped:true,rooms,text,lang:"fr",engine:"2.8",balanced:true};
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

// HTTP fixtures only. No layout or drawing is generated in these interaction tests.
const offer = {
  feasible:false, token:null, variants:[], living_consent:"ab".repeat(32),
  issues:[{severity:"critical",message:"No verified direct access."}],
};

const partitionExcess = trials => ({...offer, issues:[{id:"PARTITION_EXCESS",severity:"critical",
  message:"4,50 m²",suggestion:"Deux bandes",trials}]});

test.each([["fr","partition",.16],["en","depth",7.8]])(
  "partition trials change only the selected %s field and require a new check (%s)", async (lang,key,value) => {
    await analyse(lang);
    await setField("design-width","13");
    await setField("design-depth","8");
    const initial = {...form,lang,width:13,depth:8};
    await check(partitionExcess([{partition:.16},{depth:7.8}]));
    expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",initial);
    expect(find("design-issues").textContent).toContain("4,50 m²");
    expect(find("design-issues").textContent).toContain("Deux bandes");
    expect(find("design-partition-trials").textContent).toContain(lang==="fr"?"Relancez":"Check feasibility");
    expect(find("design-try-partition").textContent).toContain("16 cm");
    expect(find("design-try-depth").textContent).toContain(lang==="fr"?"7,8 m":"7.8 m");
    expect(find("design-allow-living")).toBeNull();
    expect(find("design-confirm")).toBeNull();
    expect(find("design-partition").value).toBe("0.1");
    expect(find("design-depth").value).toBe("8");
    await click("design-try-"+key);
    const changed = {...initial,[key]:value};
    expect(find("design-depth").value).toBe(String(changed.depth));
    expect(find("design-partition").value).toBe(String(changed.partition));
    expect(find("design-text").value).toBe(text);
    expect(find("design-partition-trials")).toBeNull();
    expect(find("design-draw").disabled).toBe(true);
    expect(api.post).toHaveBeenCalledTimes(2);
    await check();
    expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",changed);
    expect(find("design-confirm").checked).toBe(false);
    expect(find("design-draw").disabled).toBe(true);
  }
);

test("partition offers ignore malformed, unchanged, out-of-range and compound trials", async () => {
  await analyse();
  for (const trials of [undefined,[],{partition:.16}, [null, {width:4},{partition:.1},{depth:5},
    {partition:"0.16"},{partition:.059},{partition:.251},{depth:2.999},{depth:30.001},
    {partition:.1601},{depth:7.8999},{depth:6,partition:.16},{depth:4,living_consent:offer.living_consent}]]) {
    await check(partitionExcess(trials));
    expect(find("design-partition-trials")).toBeNull();
    expect(find("design-allow-living")).toBeNull();
  }
  await check(partitionExcess([{partition:.165}]));
  expect(find("design-try-depth")).toBeNull();
  expect(find("design-try-partition").textContent).toContain("16,5 cm");
  await setField("design-width","9");
  expect(find("design-try-partition")).toBeNull();
});

test.each(["fr","en"])("living room access requires a separate choice before review and approval (%s)",async lang=>{
  await analyse(lang);
  const direct = {...form,lang};
  const exception = {...direct,living_consent:offer.living_consent};
  await check(offer);
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",direct);
  expect(find("design-allow-living").textContent).toContain(lang==="fr"?"séjour":"living room");
  expect(find("design-variants")).toBeNull();
  expect(find("design-confirm")).toBeNull();
  await click("design-draw");
  expect(api.post).toHaveBeenCalledTimes(2);
  api.post.mockResolvedValueOnce({data:{...report,via_living:true}});
  await click("design-allow-living");
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",exception);
  expect(find("design-living-exception").textContent).toContain(lang==="fr"?"traverser":"cross");
  expect(find("design-allow-living")).toBeNull();
  expect(find("design-confirm").checked).toBe(false);
  expect(find("design-draw").disabled).toBe(true);
  await click("design-variant-1");
  await click("design-confirm");
  const consented = {...approved,...exception};
  api.post.mockResolvedValueOnce({data:{...plan,via_living:true}});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",consented);
  api.post.mockResolvedValueOnce({data:{id:"saved"}});
  await click("design-save");
  expect(api.post).toHaveBeenLastCalledWith(base+"/save",consented);
  for (const fmt of ["pdf","dxf","png","ifc"]) {
    api.post.mockRejectedValueOnce({response:{status:503}});
    await click("design-"+fmt);
    expect(api.post).toHaveBeenLastCalledWith(base+"/export/"+fmt,consented,{responseType:"blob"});
  }
  await check(offer);
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",direct);
  expect(find("design-plan")).toBeNull();
});

test("a malformed invitation, unrequested exception or inconsistent preview fails closed", async()=>{
  await analyse();
  for (const patch of [{living_consent:"invalid"},{variants:[variant]},{token:"unexpected"}]) {
    await check({...offer,...patch});
    expect(find("design-allow-living")).toBeNull();
  }
  await check({...report,via_living:true});
  expect(find("design-confirm")).toBeNull();
  expect(host.querySelector('[role="alert"]').textContent).toContain("accord");
  await check();
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:{...plan,via_living:true}});
  await click("design-draw");
  expect(find("design-plan")).toBeNull();
  expect(find("design-confirm")).toBeNull();
});

test("changing study mode or editing the brief revokes permission to use the living room",async()=>{
  await analyse();
  await check(offer);
  api.post.mockResolvedValueOnce({data:{...report,via_living:true}});
  await click("design-allow-living");
  await click("design-confirm");
  await click("design-mode-levels");
  await click("design-mode-study");
  expect(find("design-confirm")).toBeNull();
  await check(offer);
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",form);
  api.post.mockResolvedValueOnce({data:{...report,via_living:true}});
  await click("design-allow-living");
  await setField("design-depth","6");
  expect(find("design-living-exception")).toBeNull();
  expect(find("design-confirm")).toBeNull();
  await check(offer);
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",{...form,depth:6});
  await setField("room-area-0","4");
  expect(find("design-allow-living")).toBeNull();
});

test("a saved exception stays labelled and its permission never transfers to a new search",async()=>{
  api.get.mockResolvedValueOnce({data:{items:[{id:"saved",created:"2026-12-24",area:29.95,count:4}]}});
  await mount();
  for (let i=0;i<20&&!find("design-history");i++)
    await act(async () => { await new Promise(r=>setTimeout(r,10)); });
  api.get.mockResolvedValueOnce({data:{study:{...approved,living_consent:offer.living_consent},plan:{...plan,via_living:true}}});
  await setField("design-history","saved");
  expect(find("design-living-exception")).toBeTruthy();
  expect(find("design-confirm")).toBeNull();
  await check(offer);
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",form);
  expect(find("design-living-exception")).toBeNull();
  expect(find("design-allow-living")).toBeTruthy();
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
  for (const patch of [{width:12}, {engine_version:"2.9",id:"stale"}, {engine_version:"2.9"},
    {issues:[{severity:"critical",message:"Collision"}]}]) {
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

const dialogue = {mode:"local",scope:"Un niveau",corrections:["séjor → séjour"],
  questions:[{id:"width",message:"Quelle largeur ?",hint:"Largeur 7 m"}],
  levels:[{label:"RDC", rooms:["Cuisine"]},{label:"R+1",rooms:["Chambre"]}]};

async function interactive(lang="fr") {
  await mount(lang);
  await setField("design-text",text);
  api.post.mockResolvedValueOnce({data:{...analysis,dialogue,envelope:{...envelope,width:null}}});
  await click("design-analyse");
}

test("clarifications preserve the original brief, manual room changes, incomplete values and earlier replies",async()=>{
  await interactive();
  expect(find("dialogue-questions").textContent).toContain("Quelle largeur");
  expect(find("dialogue-corrections").textContent).toContain("séjor → séjour");
  expect(find("dialogue-levels").textContent).toContain("R+1");
  expect(find("design-envelope").textContent).not.toContain("0 ×");
  await setField("room-area-0","2.75");
  await setField("room-area-3","");
  await setField("design-wall","25 cm");
  await setField("dialogue-answer","Largeur 7 m");
  const rows = rooms.map((r,i)=>i===0?{...r,area:2.75}:i===3?{...r,area:null}:r);
  const env = {...envelope,wall:.25};
  const first = text+"\n\n↳ Largeur 7 m";
  api.post.mockResolvedValueOnce({data:{...analysis,text:first,rooms:rows,envelope:env,dialogue:{questions:[]}}});
  await click("dialogue-send");
  expect(api.post).toHaveBeenLastCalledWith(base+"/dialogue",{text,lang:"fr",reply:"Largeur 7 m",
    rooms:rows,envelope:{...env,width:null}});
  expect(find("dialogue-answer").value).toBe("");
  expect(find("design-text").value).toBe(first);
  expect(find("room-area-0").value).toBe("2.75");
  expect(find("dialogue-questions")).toBeNull();
  expect(find("design-feasibility").disabled).toBe(true);
  const second = "Salle d’eau 4 m²";
  await setField("dialogue-answer",second);
  const complete = first+"\n\n↳ "+second;
  const filled = rows.map((r,i)=>i===3?{...r,area:4}:r);
  api.post.mockResolvedValueOnce({data:{...analysis,text:complete,rooms:filled,envelope:env,dialogue:{questions:[]}}});
  await click("dialogue-send");
  expect(api.post).toHaveBeenLastCalledWith(base+"/dialogue",{text:first,lang:"fr",reply:second,rooms:rows,envelope:env});
  expect(find("dialogue-history").textContent).toContain(second);
  expect(find("dialogue-history").textContent).toContain("Largeur 7 m");
  await check();
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",{...form,...env,rooms:filled,text:complete});
  await click("design-confirm");
  await setField("dialogue-answer","Cloisons 12 cm");
  api.post.mockResolvedValueOnce({data:{...analysis,envelope:{...env,partition:.12},text:complete+"\n\n↳ Cloisons 12 cm",dialogue:{}}});
  await click("dialogue-send");
  expect(find("design-confirm")).toBeNull();
  expect(find("design-draw").disabled).toBe(true);
});

test("unrecognized and stale replies leave both brief and reply available in English",async()=>{
  await interactive("en");
  await setField("dialogue-answer","Make it bigger");
  api.post.mockRejectedValueOnce({response:{status:422,data:{detail:"Please name the room."}}});
  await click("dialogue-send");
  expect(find("dialogue-error").textContent).toContain("Please name the room");
  expect(find("dialogue-answer").value).toBe("Make it bigger");
  expect(find("design-text").value).toBe(text);
  api.post.mockResolvedValueOnce({data:{...analysis,dialogue,text:"Different study"}});
  await click("dialogue-send");
  expect(find("design-text").value).toBe(text);
  expect(find("dialogue-error").textContent).toContain("brief has been kept");
  await setField("design-depth","two");
  expect(find("dialogue-send").disabled).toBe(true);
  await setField("design-depth","7");
  await setField("room-area-1","-5");
  expect(find("dialogue-send").disabled).toBe(true);
  await setField("room-area-1","15");
  expect(find("dialogue-send").disabled).toBe(false);
});

test("compares five design indicators, distinguishes patio and interior, and revokes consent between options",async()=>{
  await analyse();
  const metrics = {privacy:76,daylight:88,circulation:83,area:95,storage:0};
  const courtyard = {...variant,metrics,indoor_area:25.95,outdoor:4,courtyard:4,score:81};
  await check({...report,variants:[courtyard,{...courtyard,id:"other",score:80}]});
  expect(find("design-metrics").textContent).toContain("Rangements");
  expect(find("design-metrics").textContent).toContain("Lumière naturelle");
  expect(find("design-metrics").textContent).toContain("81");
  expect(find("design-comparison").textContent).toContain("Programme avec patio");
  await click("design-confirm");
  await click("design-variant-1");
  expect(find("design-confirm").checked).toBe(false);
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  expect(find("design-plan")).toBeNull();
  await check({...report,variants:[courtyard]});
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:{...plan,...courtyard}});
  await click("design-draw");
  expect(find("design-plan").textContent).toContain("Intérieur · 25,95 m²");
  expect(find("design-plan").textContent).not.toContain("29,95 m² utiles");
});

test("the room table also answers clarification questions and the latest orientation replaces stale wording",async()=>{
  await interactive();
  await setField("design-width","7000 mm");
  expect(find("dialogue-questions")).toBeNull();
  expect(find("design-envelope").textContent).toContain("7 × 5");
  await setField("design-width","");
  expect(find("dialogue-questions")).not.toBeNull();
  const reply = "Entrée au sud";
  await setField("dialogue-answer",reply);
  api.post.mockResolvedValueOnce({data:{...analysis,text:text+"\n\n↳ "+reply,notes:["Entrée au nord"],
    program:{...analysis.program,requirements:[{source:reply},{source:reply}]},dialogue:{}}});
  await click("dialogue-send");
  expect(find("design-constraints").querySelectorAll("li")).toHaveLength(1);
  expect(find("design-constraints").textContent).toContain(reply);
  expect(host.textContent).not.toContain("Entrée au nord");
});

test.each(["fr","en"])("all examples are editable %s briefs, selecting them never automatically starts a study", async lang=>{
  await mount(lang);
  const confirm = jest.spyOn(window,"confirm").mockReturnValue(true);
  try {
    const selector = find("design-example-more");
    for (const option of [...selector.options].slice(1)) {
      await setField("design-example-more",option.value);
      const value = find("design-text").value;
      expect(value).toContain("m²");
      if (option.value==="dialogue") expect(value).not.toMatch(/Cloisons|Partitions/);
      if (option.value==="levels") expect(value).toContain(lang==="fr" ? "R+1" : "Floor 1");
      if (["L","U"].includes(option.value)) expect(value).toContain(lang==="fr"?"Retrait":"Notch");
      expect(selector.value).toBe("");
    }
    expect(find("design-text").readOnly).toBe(false);
    expect(api.post).not.toHaveBeenCalled();
    confirm.mockReturnValue(false);
    const last = find("design-text").value;
    await setField("design-example-more","dialogue");
    expect(find("design-text").value).toBe(last);
  } finally { confirm.mockRestore(); }
});

test("a reopened sketch keeps replies for the next turn and never reuses a previous approval",async()=>{
  const original = text+"\n\n↳ Largeur 7 m", reply="Cloisons 12 cm";
  const next=original+"\n\n↳ "+reply;
  api.get.mockResolvedValueOnce({data:{items:[{id:"saved",created:"2026-12-24",area:29.95,count:4}]}});
  await mount();
  for (let i=0;i<20&&!find("design-history");i++)
    await act(async () => { await new Promise(r=>setTimeout(r,10)); });
  api.get.mockResolvedValueOnce({data:{study:{...approved,text:original},plan}});
  await setField("design-history","saved");
  expect(find("dialogue-history").textContent).toContain("Largeur 7 m");
  await setField("room-area-0","2.9");
  await setField("dialogue-answer",reply);
  const rows = rooms.map((r,i)=>i===0?{...r,area:2.9}:r);
  api.post.mockResolvedValueOnce({data:{...analysis,envelope:{...envelope,partition:.12},text:next,rooms:rows,dialogue:{}}});
  await click("dialogue-send");
  expect(api.post).toHaveBeenLastCalledWith(base+"/dialogue",{text:original,lang:"fr",reply,rooms:rows,envelope});
  expect(find("design-draw").disabled).toBe(true);
  expect(find("design-text").value).toBe(next);
  await check();
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility",{...form,text:next,rooms:rows,partition:.12});
  expect(find("design-confirm").checked).toBe(false);
});

const ticket = {
  issue_id:"SMK-C001", category:"door_collision", severity:"CRITICAL", owner:"openings_agent",
  location:"WC", conflict_with:"WC_USAGE_ZONE", description:"Débattement dans la zone d’usage",
  proposed_action:"Étudier une porte pliante", attempt:2, status:"RESOLVED", resolution:"Porte pliante installée",
};
const fixes = {
  version:1, outcome:"REPAIRED", checked:true, attempts:2, rollbacks:1, tickets:[ticket],
  events:[
    {action:"ROLLBACK",attempt:1,reason:"REGRESSION",detail:"Premier essai annulé."},
    {action:"ADMISSIBLE",attempt:2,detail:"Porte pliante."},
    {action:"COMMIT",attempt:2,accepted_attempt:2,detail:"Porte pliante."},
  ],
};

test("coordination follows the selected option, distinguishes search findings and clears on edit", async()=>{
  await analyse();
  const review = {...ticket, issue_id:"SMK-C002", status:"HUMAN_REVIEW_REQUIRED", severity:"MEDIUM",
    description:"Intimité à vérifier", proposed_action:"Revoir la vue sur la douche"};
  const note = {...review, issue_id:"SMK-C003", severity:"INFORMATION", description:"Orientation conservée"};
  const discarded = {...ticket, issue_id:"SMK-C004", status:"RECHECK_FAILED", description:"Essai écarté"};
  await check({...report, coordination:{tickets:[discarded], summary:"Accès rejeté."}, variants:[
    {...variant, coordination:fixes},
    {...variant, id:"second", coordination:{...fixes, outcome:"REVIEW_REQUIRED", tickets:[review,note], events:[]}},
  ]});
  const panel = find("design-coordination");
  expect(panel.open).toBe(false);
  await click("design-coordination-open");
  expect(panel.open).toBe(true);
  expect(find("design-coordination-summary").textContent).toContain("Corrigés · 1");
  expect(find("design-coordination-summary").textContent).not.toContain("Informations");
  expect(find("design-coordination-outcome").textContent).toContain("revérifiée");
  expect(find("design-coordination-ticket").textContent).toContain("Porte pliante installée");
  expect(find("design-coordination-ticket").textContent).toContain("Ouvertures");
  expect(find("design-coordination-ticket").textContent).not.toContain("Étudier une porte");
  expect(find("design-search-ticket").textContent).toContain("Essai écarté");
  expect(panel.textContent).toContain("Retours en arrière · 1");
  expect(panel.textContent).toContain("Premier essai annulé");
  expect(panel.textContent).toContain("Essai 1 · Retour en arrière · Nouveau conflit");
  expect(panel.textContent).toContain("Essai 2 · Solution admissible");
  expect(panel.textContent).toContain("Essai 2 · Solution retenue");
  await click("design-confirm");
  expect(find("design-draw").disabled).toBe(false);
  await click("design-variant-1");
  expect(find("design-confirm").checked).toBe(false);
  expect(find("design-coordination-open").textContent).toContain("Variante 2");
  expect(find("design-coordination-summary").textContent).toContain("Conflits détectés · 1");
  expect(find("design-coordination-summary").textContent).toContain("Corrigés · 0");
  expect(find("design-coordination-summary").textContent).toContain("À examiner · 1");
  expect(find("design-coordination-summary").textContent).toContain("Informations · 1");
  expect(panel.textContent).toContain("Revoir la vue sur la douche");
  expect(panel.textContent).not.toContain("Porte pliante installée");
  expect(panel.textContent).not.toContain("Premier essai annulé");
  await setField("design-depth","5,1");
  expect(find("design-coordination")).toBeNull();
  expect(api.post).toHaveBeenCalledTimes(2);
});

test("the decision log identifies the selected option even when later attempts failed", async()=>{
  await analyse("en");
  const info = {...ticket, issue_id:"SMK-C002", severity:"INFORMATION", status:"HUMAN_REVIEW_REQUIRED"};
  const coordination = {...fixes, tickets:[{...ticket,attempt:1},info], events:[
    {action:"ADMISSIBLE",attempt:1,detail:"Folding door."},
    {action:"ROLLBACK",attempt:2,reason:"DEAD_END",detail:"Sliding door."},
    {action:"COMMIT",attempt:2,accepted_attempt:1,detail:"Folding door."},
  ]};
  await check({...report,variants:[{...variant,coordination}]});
  expect(find("design-coordination-summary").textContent).toContain("Information · 1");
  expect(find("design-coordination-summary").textContent).toContain("To review · 0");
  const log = find("design-coordination").textContent;
  expect(log).toContain("Attempt 1 · Feasible option");
  expect(log).toContain("Attempt 2 · Rollback · No continuation found");
  expect(log).toContain("Attempt 1 · Selected option");
  expect(log).not.toContain("Attempt 2 · Selected option");
});

test("unresolved critical tickets block their own option and cannot slip through a preview", async()=>{
  await analyse();
  const pending = {...fixes, checked:false, tickets:[{...ticket,status:"HOLD"}]};
  await check({...report,variants:[{...variant,coordination:pending},{...variant,id:"other",coordination:fixes}]});
  expect(find("design-confirm")).toBeNull();
  expect(find("design-draw").disabled).toBe(true);
  expect(find("design-coordination").textContent).toContain("Conflit critique non résolu");
  expect(find("design-coordination-outcome")).toBeNull();
  await click("design-variant-1");
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:{...plan,coordination:pending}});
  await click("design-draw");
  expect(find("design-plan")).toBeNull();
  expect(find("design-confirm")).toBeNull();
  expect(find("design-draw").disabled).toBe(true);
});

test("a refusal distinguishes model limits and compute exhaustion from impossibility", async()=>{
  await analyse("en");
  for (const [outcome, phrase] of [
    ["MODEL_LIMIT","Layout model limitation"], ["BUDGET_EXHAUSTED","Computation limit reached"],
    ["SEARCH_EXHAUSTED","No solution among the layouts explored"], ["INFEASIBLE","Incompatible constraints"],
    ["UNSUPPORTED","Unsupported configuration"],
  ]) {
    await check({feasible:false, variants:[], issues:[], coordination:{outcome, checked:false,
      tickets:[{...ticket,status:"HOLD",description:"Layout unavailable."}],
      summary:"Review the partition allowance."}});
    expect(find("design-coordination-open").textContent).toContain("Analysis and automatic corrections");
    expect(find("design-coordination-outcome").textContent).toBe(phrase);
    expect(find("design-coordination").textContent).toContain("Review the partition allowance.");
    expect(find("design-coordination-search")).toBeNull();
    expect(find("design-confirm")).toBeNull();
    expect(find("design-draw").disabled).toBe(true);
  }
});

test("no fabricated checks on legacy plans or empty search reports", async()=>{
  await analyse();
  await check();
  expect(find("design-coordination")).toBeNull();
  await check({...report,coordination:{tickets:[],summary:""},variants:[{...variant,coordination:fixes}]});
  expect(find("design-coordination-search")).toBeNull();
  expect(find("design-coordination-summary").textContent).toContain("Corrigés · 1");
});

test("an archived plan can display its historical coordination without triggering a new run", async()=>{
  api.get.mockResolvedValueOnce({data:{items:[{id:"saved",created:"2026-12-24",area:29.95,count:4}]}});
  await mount();
  for (let i=0;i<20&&!find("design-history");i++)
    await act(async () => { await new Promise(r=>setTimeout(r,10)); });
  api.get.mockResolvedValueOnce({data:{study:approved,plan:{...plan,coordination:fixes}}});
  await setField("design-history","saved");
  expect(find("design-coordination-ticket").textContent).toContain("Porte pliante installée");
  expect(find("design-confirm")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});

test.each(["fr", "en"])("changing search mode requires a new review and consent (%s)", async lang => {
  await analyse(lang);
  expect(find("design-search-mode").value).toBe("balanced");
  await check();
  await click("design-confirm");
  expect(find("design-draw").disabled).toBe(false);
  await setField("design-search-mode", "standard");
  expect(find("design-confirm")).toBeNull();
  expect(find("design-draw").disabled).toBe(true);
  await check();
  expect(api.post).toHaveBeenLastCalledWith(base+"/feasibility", {...form, lang, balanced:false});
  expect(find("design-confirm").checked).toBe(false);
  await click("design-confirm");
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",
    {...approved, variant:"first", lang, balanced:false});
  await setField("design-search-mode","balanced");
  expect(find("design-plan")).toBeNull();
  expect(find("design-draw").disabled).toBe(true);
});
