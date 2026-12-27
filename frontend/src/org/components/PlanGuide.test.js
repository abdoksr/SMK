import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import DesignStudy from "./DesignStudy";
import { downloadLocal } from "./studyFiles";

jest.mock("@/org/context/AuthContext",()=>({useAuth:()=>({user:{role:"direction"}})}));
jest.mock("@/org/lib/api",()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn()}}));
jest.mock("./studyFiles",()=>({...jest.requireActual("./studyFiles"),downloadLocal:jest.fn()}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const url = "/projects/p/design/guide/";
const text = "Fais un plan d'un logement R+2 avec cour dans le coin gauche au fonds 3/4. Dimension terrain :8*10 M";
const question = {key:"court",prompt:"Quelle cour ?",hint:"Largeur × profondeur",options:[{label:"3 × 4 m",value:"3x4"}]};
const start = {summary:["R+2","Terrain de 8 × 10 m"],question,ready:false};
const floors = ["RDC","R+1","R+2"].map(label=>({label,rooms:[{name:"Chambre",area:12}]}));
const choice = [{...floors[0],rooms:[{name:"Séjour",area:20}]},...floors.slice(1)];
const ready = {ready:true,token:"signature",floors,alternatives:2,choices:[
  {label:"A",floors},{label:"B",floors:choice},
]};
const preview = list=>({floors:list.map(f=>({...f,svg:'<svg xmlns="http://www.w3.org/2000/svg"><text>'+f.label+'</text></svg>'}))});
const pdf = new File(["%PDF-1.5"],"synthetic.PDF",{type:"application/pdf"});
const documentData = {document:{signed:"document-memory-only"},lots:10,pages:2,warnings:["Check setbacks"]};
const rules = [{label:"Height",value:"9 m",page:2,source:"<em>9 m</em>",status:"review"}];

let host, root, client;
const find = id=>host.querySelector('[data-testid="'+id+'"]');
const click = id=>act(async()=>find(id).click());
const response = data=>api.post.mockResolvedValueOnce({data});
const latest = ()=>api.post.mock.calls.at(-1);
const field = (id,value)=>act(async()=>{
  const el = find(id);
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
  el.dispatchEvent(new Event(el.tagName==="SELECT"?"change":"input",{bubbles:true}));
});
const attach = file=>act(async()=>{
  const el = find("guide-file");
  Object.defineProperty(el,"files",{value:[file],configurable:true});
  el.dispatchEvent(new Event("change",{bubbles:true}));
});
const mount = async(lang="fr")=>{
  localStorage.setItem("smk_lang",lang);
  await act(async()=>root.render(
    <QueryClientProvider client={client}><LangProvider><DesignStudy id="p"/></LangProvider></QueryClientProvider>
  ));
};
beforeEach(()=>{
  jest.resetAllMocks();
  api.get.mockResolvedValue({data:{items:[]}});
  client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  URL.createObjectURL = jest.fn(()=>"blob:local-test");
  URL.revokeObjectURL = jest.fn();
});
afterEach(async()=>{
  await act(async()=>root.unmount());
  client.clear();host.remove();localStorage.clear();
  delete URL.createObjectURL; delete URL.revokeObjectURL;
});

test("one sentence leads to one question. Options, variants, explicit review and exports stay linked",async()=>{
  await mount();
  await field("design-text",text);
  response(start); await click("guide-start");
  const base = {text,lang:"fr",balanced:true,document:null,answers:[]};
  expect(latest()).toEqual([url+"review",base,{timeout:180000}]);
  expect(find("guide-question").textContent).toBe(question.prompt);
  expect(find("guide-draw")).toBeNull();
  response(ready); await click("guide-option-0");
  const answered = {...base,answers:[{key:"court",value:"3x4"}]};
  expect(latest()[1]).toEqual(answered);
  expect(find("guide-question")).toBeNull();
  await click("guide-draw");
  expect(api.post).toHaveBeenCalledTimes(2);
  await click("guide-confirm");
  await click("guide-choice-1");
  expect(find("guide-floors").textContent).toContain("Séjour");
  expect(find("guide-confirm").checked).toBe(false);
  await click("guide-confirm");
  response(preview(choice)); await click("guide-draw");
  const approved = {...answered,token:ready.token,confirmed:true,index:1};
  expect(latest()).toEqual([url+"preview",approved,{timeout:180000}]);
  expect(find("guide-preview").querySelector("svg text")).toBeNull();
  expect(find("guide-preview").querySelector("img").src).toBe("blob:local-test");
  await click("guide-zoom");
  expect(find("guide-zoom").getAttribute("aria-pressed")).toBe("true");
  await field("guide-floor","2");
  expect(find("guide-zoom").getAttribute("aria-pressed")).toBe("false");
  for (const ext of ["dxf","pdf"]) {
    const blob = new Blob(["example"]);
    response(blob); await click("guide-"+ext);
    expect(latest()).toEqual([url+"export/"+ext,{...approved,floor:2},{timeout:180000,responseType:"blob"}]);
    expect(downloadLocal).toHaveBeenLastCalledWith(blob,"SMK-V2-R+2."+ext);
  }
  response(ready); await field("guide-mode","standard");
  expect(latest()[1]).toEqual({...answered,balanced:false});
  expect(find("guide-confirm").checked).toBe(false);
  expect(find("guide-preview")).toBeNull();
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:local-test");
});

test("document-first flow reads PDF once, retains failed free text and never persists a signed document",async()=>{
  await mount("en");
  expect(find("guide-start").disabled).toBe(true);
  await attach(new File(["bad"],"not-a-pdf.txt"));
  expect(find("guide-error").textContent).toContain("8 MiB");
  await attach(pdf);
  await field("guide-mode","standard");
  expect(api.post).not.toHaveBeenCalled();
  response(documentData); response({...start,rules}); await click("guide-start");
  expect(api.post.mock.calls[0]).toEqual([url+"document",pdf,{timeout:180000,headers:{"Content-Type":"application/pdf"}}]);
  const base = {text:"",lang:"en",balanced:false,answers:[],document:documentData.document};
  expect(latest()[1]).toEqual(base);
  expect(find("guide-sources").textContent).toContain("p. 2");
  expect(find("guide-sources").querySelector("em")).toBeNull();
  expect(find("guide-document").textContent).toContain("10 lots");
  expect(find("guide-warnings").textContent).toContain("Check setbacks");
  await field("guide-reply","3 m by 4 m");
  api.post.mockRejectedValueOnce({response:{data:{detail:"Please retry."}}});
  await click("guide-send");
  expect(find("guide-error").textContent).toBe("Please retry.");
  expect(find("guide-reply").value).toBe("3 m by 4 m");
  response(ready); await click("guide-send");
  expect(latest()[1]).toEqual({...base,answers:[{key:question.key,value:"3 m by 4 m"}]});
  expect(find("guide-confirm").parentElement.textContent).toContain("provisional");
  response(start); await click("guide-back");
  expect(latest()[1]).toEqual(base);
  expect(find("guide-reply").value).toBe("3 m by 4 m");
  expect(api.post.mock.calls.filter(([p])=>p===url+"document")).toHaveLength(1);
  expect(JSON.stringify([localStorage,sessionStorage])).not.toContain("document-memory-only");
  await click("guide-edit");
  await click("guide-remove");
  expect(find("guide-start").disabled).toBe(true);
});

test.each([{token:null},{ready:false},{rules:[{...rules[0],status:"blocked"}]},{question}])(
  "unapproved or contradictory report cannot enable an export, manual mode preserves text %p",async patch=>{
    await mount();
    await field("design-text",text);
    response({...ready,...patch}); await click("guide-start");
    expect(find("guide-confirm")).toBeNull();
    expect(find("guide-pdf")).toBeNull();
    await click("guide-manual");
    expect(find("design-text").value).toBe(text);
    expect(find("design-analyse").disabled).toBe(false);
    expect(api.post).toHaveBeenCalledTimes(1);
  }
);

test("a different preview is rejected before display and export",async()=>{
  await mount();
  await field("design-text",text);
  response(ready); await click("guide-start");
  await click("guide-confirm");
  response(preview(choice)); await click("guide-draw");
  expect(find("guide-error").textContent).toContain("diffère");
  expect(find("guide-preview")).toBeNull();
  expect(find("guide-confirm").checked).toBe(false);
});

test("a repeated lot can be inspected in a PNG from the chosen file before answering",async()=>{
  await mount();
  const box = [.1,.22,.9,.3];
  await attach(pdf);
  response(documentData); response({...start,question:{...question,key:"line"},
    excerpts:[{label:"Lot 12",page:2,box},{label:"Lot 12",page:3,box}]});
  await click("guide-start");
  expect(api.post).toHaveBeenCalledTimes(2);
  response(new Blob(["example"],{type:"image/png"})); await click("guide-excerpt-1");
  expect(latest()).toEqual([url+"excerpt",pdf,{params:{page:3,box:box.join(",")},
    timeout:180000,responseType:"blob",headers:{"Content-Type":"application/pdf"}}]);
  expect(find("guide-excerpt-image").src).toBe("blob:local-test");
  response(start); await click("guide-option-0");
  expect(find("guide-excerpt-image")).toBeNull();
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:local-test");
});

test("expired consent discards the preview and allows re-reading the selected document",async()=>{
  await mount();
  await attach(pdf);
  response(documentData); response(ready); await click("guide-start");
  await click("guide-confirm");
  response(preview(floors)); await click("guide-draw");
  api.post.mockRejectedValueOnce({response:{status:409,data:{detail:"Expiré"}}});
  await click("guide-pdf");
  expect(find("guide-preview")).toBeNull();
  expect(find("guide-error").textContent).toBe("Expiré");
  response(documentData); response(ready); await click("guide-start");
  expect(api.post.mock.calls.filter(([p])=>p===url+"document")).toHaveLength(2);
  expect(find("guide-confirm").checked).toBe(false);
});

test("plan d’impact upload is separate from the brief, shows evidence and requires review",async()=>{
  await mount(); await field("design-text",text);
  const img = new File(["synthetic"],"impact.jpg",{type:"image/jpeg"});
  await act(async()=>{
    const el=find("guide-impact-file");
    Object.defineProperty(el,"files",{value:[img],configurable:true});
    el.dispatchEvent(new Event("change",{bubbles:true}));
  });
  expect(api.post).not.toHaveBeenCalled();
  const impact = {impact:{receipt:"private-impact"},pages:1,fields:{court:[3,4],side:"left"},
    evidence:[{field:"court",value:[3,4],page:1,source:"ocr",excerpt:"Cour : 3 × 4 m"}]};
  response(impact);
  response({...start,question:{key:"impact_source",prompt:"Source relue ?",options:[{value:"yes",label:"Oui"}]},
    impact_comparison:{status:"match",conflicts:[],missing:[]}});
  await click("guide-start");
  expect(api.post.mock.calls[0]).toEqual([url+"impact",img,{timeout:180000,headers:{"Content-Type":"image/jpeg"}}]);
  expect(latest()[1].impact).toEqual(impact.impact);
  expect(find("guide-impact-facts").textContent).toContain("OCR");
  expect(find("guide-impact-facts").textContent).toContain("3 × 4 m");
  expect(find("guide-draw")).toBeNull();
  expect(JSON.stringify([localStorage,sessionStorage])).not.toContain("private-impact");
});

test("guided correction requires fresh approval and preserves previous review on server error",async()=>{
  await mount();
  await field("design-text",text);
  response(ready); await click("guide-start");
  await click("guide-confirm");
  response(preview(floors)); await click("guide-draw");
  expect(find("guide-preview")).not.toBeNull();
  await field("guide-change","2 chambres et cour au fond à droite");
  api.post.mockRejectedValueOnce({response:{data:{detail:"Unsupported"}}});
  await click("guide-revise");
  expect(find("guide-change").value).toContain("2 chambres");
  expect(find("guide-preview")).toBeNull();
  expect(find("guide-confirm").checked).toBe(false);
  response({report:{...start,question:{key:"section",prompt:"Confirmer ?"}},answers:[],
    adjustments:{rooms:"2",side:"right"}});
  await click("guide-revise");
  expect(latest()).toEqual([url+"revise",{text,lang:"fr",balanced:true,document:null,answers:[],
    change:"2 chambres et cour au fond à droite"},{timeout:180000}]);
  expect(find("guide-confirm")).toBeNull();
  response(ready); await field("guide-reply","yes"); await click("guide-send");
  expect(latest()[1].adjustments).toEqual({rooms:"2",side:"right"});
  expect(find("guide-confirm").checked).toBe(false);
});

test("real model measurements are compared without inventing a quality rating",async()=>{
  await mount();
  await field("design-text",text);
  const quality = {circulation_m2:8,storage_m2:3,court_window_rooms:["Chambre"]};
  const section = {base_mm:0,top_mm:2800,risers:16,rise_mm:175};
  const enriched = floors.map(f=>({...f,quality,section}));
  response({...ready,floors:enriched,choices:[{label:"A",floors:enriched},{label:"B",floors:enriched}]});
  await click("guide-start");
  expect(find("guide-comparison").textContent).toContain("24,00 m²");
  expect(find("guide-floors").textContent).toContain("contremarches");
  expect(find("guide-floors").textContent).toContain("Fenêtres sur cour");
  await click("guide-confirm");
  response({...preview(enriched),section_svg:'<svg xmlns="http://www.w3.org/2000/svg"></svg>'});
  await click("guide-draw");
  expect(find("guide-section").textContent).toContain("Coupe altimétrique indicative");
  expect(find("guide-section").querySelector("img").src).toBe("blob:local-test");
});

test("the Moroccan sample is editable before sending and profile replies follow the selected drawing",async()=>{
  await mount();
  await click("guide-moroccan-example");
  const sample = find("design-text").value;
  expect(sample).toContain("Maison marocaine R+2");
  expect(api.post).not.toHaveBeenCalled();
  const text = sample.replace("3 chambres","2 chambres");
  await field("design-text",text);
  expect(find("guide-moroccan-example")).toBeNull();
  const questions = [
    ["reception","both","Salon marocain et salon familial"],
    ["kitchen","courtyard","Cuisine fermée avec porte sur cour"],
    ["privacy","yes","Préserver l’intimité"],
  ];
  const answers = [];
  for (const [key,value,label] of questions) {
    response({...start,question:{key,prompt:key,options:[{label,value}]}});
    await click(answers.length ? "guide-option-0" : "guide-start");
    expect(latest()[1]).toMatchObject({text,answers:[...answers]});
    expect(find("guide-option-0").textContent).toBe(label);
    expect(find("guide-residential")).toBeNull();
    answers.push({key,value});
  }
  const details = {sedari_length_mm:4850,kitchen_closed:true,kitchen_court_door:true,
    family_room:true,entrance_screened:true,shop_independent_entry:false};
  response({...ready,choices:ready.choices.map((c,i)=>({...c,residential:i ? {...details,sedari_length_mm:4420} : details}))});
  await click("guide-option-0");
  expect(latest()[1]).toMatchObject({text,answers});
  const facts = ()=>find("guide-residential").textContent;
  expect(facts()).toContain("4,85 m");
  expect(facts()).toContain("Cuisine fermée avec porte sur cour");
  expect(facts()).toContain("Salon familial séparé");
  expect(facts()).toContain("dans l’axe");
  expect(facts()).not.toContain("commerce");
  await click("guide-confirm");
  await click("guide-choice-1");
  expect(facts()).toContain("4,42 m");
  expect(facts()).not.toContain("4,85 m");
  expect(find("guide-confirm").checked).toBe(false);
});

test("a refinement does not answer a pending question or erase its draft, and focuses the next step",async()=>{
  const change = "Je veux deux chambres et une cour de 3 × 4 m au fond à droite.";
  const adjustments = {rooms:"2",court:"3 × 4 m",side:"right"};
  const pending = {...start,question:{key:"street",prompt:"Quelle façade donne sur la rue ?"}};
  await mount();
  await field("design-text",text);
  response(pending); await click("guide-start");
  await field("guide-reply","8");
  await field("guide-change",change);
  const target = find("guide-question").closest('[aria-live="polite"]');
  target.scrollIntoView = jest.fn();
  find("guide-change").focus();
  response({report:{...pending},answers:[],adjustments});
  await act(async()=>find("guide-change").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true})));
  expect(latest()[0]).toBe(url+"revise");
  expect(latest()[1]).toMatchObject({change,answers:[]});
  expect(find("guide-awaiting-reply").textContent).toContain("Répondez");
  expect(find("guide-reply").value).toBe("8");
  expect(find("guide-change").value).toBe("");
  expect(document.activeElement).toBe(target);
  expect(target.scrollIntoView).toHaveBeenCalledWith({block:"start"});
  response(start); await click("guide-send");
  expect(latest()[1]).toMatchObject({adjustments,answers:[{key:"street",value:"8"}]});
  expect(find("guide-awaiting-reply")).toBeNull();
  expect(find("guide-question").textContent).toBe(question.prompt);
});

test("English residential details display only reported measurements and no implied approval",async()=>{
  await mount("en");
  await click("guide-moroccan-example");
  expect(find("design-text").value).toContain("Moroccan R+2");
  response({...ready,choices:[{...ready.choices[0],residential:{sedari_length_mm:0,shop_independent_entry:true,
    kitchen_closed:false,entrance_screened:false}},ready.choices[1]]});
  await click("guide-start");
  const facts = find("guide-residential").textContent;
  expect(facts).toContain("Separate shop entrance");
  expect(facts).toContain("Open kitchen");
  expect(facts).toContain("Check privacy");
  expect(facts).not.toContain("sedari");
  expect(find("guide-confirm").checked).toBe(false);
  await click("guide-choice-1");
  expect(find("guide-residential")).toBeNull();
});

test("the opening width and street windows describe only the selected variant",async()=>{
  await mount();
  await click("guide-moroccan-example");
  const streetFloor = {...floors[0],section:{base_mm:0,top_mm:3000},
    quality:{frontage:"west",street_window_rooms:["Chambre"]}};
  response({...ready,choices:[{label:"A",floors:[streetFloor,...floors.slice(1)],
    residential:{kitchen:"semi",kitchen_closed:false,kitchen_opening_mm:1250}},ready.choices[1]]});
  await click("guide-start");
  expect(find("guide-residential").textContent).toContain("Cuisine semi-ouverte · ouverture de 1,25 m");
  expect(find("guide-residential").textContent).not.toContain("Cuisine ouverte");
  expect(find("guide-floors").textContent).toContain("Fenêtres sur rue (ouest) · Chambre · étudier l’ombrage");
  await click("guide-choice-1");
  expect(find("guide-floors").textContent).not.toContain("Fenêtres sur rue");
  expect(find("guide-residential")).toBeNull();
});

test("P14 reports only the selected home's access, parking, dwelling and climate data",async()=>{
  await mount();
  await click("guide-parking-example");
  expect(find("design-text").value).toContain("garage double");
  expect(api.post).not.toHaveBeenCalled();
  const a = {...ready.choices[0],ground:{count:1,connections:["Rue ↔ Entrée"],specific:[]},
    climate:{city:"Marrakech",lines:["Cour au R+1"]},
    residential:{garage_spaces:2,garage_clear_mm:5200,unit_count:2,
      dwellings:[{id:"A",levels:[1],bedrooms:1},{id:"B",levels:[2],bedrooms:1}]}};
  response({...ready,choices:[a,ready.choices[1]]});
  await click("guide-start");
  expect(find("guide-residential").textContent).toContain("5,2 m");
  expect(find("guide-residential").textContent).toContain("Logement B · R+2");
  expect(find("guide-links").textContent).toContain("Mêmes liaisons");
  expect(find("guide-climate").textContent).toContain("Cour au R+1");
  await click("guide-choice-1");
  for (const key of ["guide-links","guide-climate","guide-residential"]) expect(find(key)).toBeNull();
});

test("P14 mixed-use example is editable and does not submit automatically",async()=>{
  await mount();
  await click("guide-units-example");
  expect(find("design-text").value).toContain("un appartement indépendant par étage");
  expect(api.post).not.toHaveBeenCalled();
});
