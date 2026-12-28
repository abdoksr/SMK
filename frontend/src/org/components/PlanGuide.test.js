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
  expect(latest()).toEqual([url+"preview",{...approved,sheet_style:"presentation"},{timeout:180000}]);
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

test("P15 keeps parcel evidence tied to each review, revision and export, then revokes approval on edit",async()=>{
  await mount();
  await field("design-text",text);
  const location = {city:"Marrakech",zone:"E2",usage:"R+2",phase:"3",lot:"122",reference:"Plan 1, p. 2"};
  expect(find("reg-confirm").disabled).toBe(true);
  for (const [key,value] of Object.entries(location)) await field("reg-"+key,value);
  await field("reg-max_height","10,5001");
  expect(find("guide-start").disabled).toBe(true);
  await field("reg-max_height","10,5"); await click("reg-confirm");
  const territory = {...location,confirmed:true,measurements:{max_height:10.5}};
  const reviewed = {...ready,regulation:{checks:[
    {code:"scope",label:"Commune",source:"Règlement local",status:"review",detail:"À préciser"},
    {code:"height",label:"Hauteur A",variant:0,status:"warning",detail:"Valeur dépassée",source:"Plan 1"},
    {code:"height",label:"Hauteur B",variant:1,status:"checked",detail:"Comparaison",source:"Plan 1"}]}};
  response(start); await click("guide-start");
  expect(latest()[1].territory).toEqual(territory);
  response(reviewed); await click("guide-option-0");
  expect(find("reg-checks").textContent).toContain("Hauteur A");
  expect(find("reg-checks").textContent).not.toContain("Hauteur B");
  expect(find("reg-checks").textContent).toContain("Règlement local");
  await field("guide-change","2 chambres");
  response({report:reviewed,adjustments:{rooms:"2"},answers:[{key:"court",value:"3x4"}]});
  await click("guide-revise");
  expect(latest()[1].territory).toEqual(territory);
  await click("guide-choice-1");
  expect(find("reg-checks").textContent).toContain("Hauteur B");
  expect(find("reg-checks").textContent).not.toContain("Hauteur A");
  await click("guide-confirm");
  response(preview(choice)); await click("guide-draw");
  expect(latest()[1].territory).toEqual(territory);
  response(new Blob(["drawing"])); await click("guide-pdf");
  expect(latest()[1].territory).toEqual(territory);
  await field("reg-lot","123");
  expect(find("reg-confirm").checked).toBe(false);
  for (const id of ["guide-preview","guide-pdf","guide-confirm","reg-checks"]) expect(find(id)).toBeNull();
  await field("guide-mode","standard");
  response(reviewed); await click("reg-apply");
  expect(latest()[1]).toMatchObject({balanced:false,territory:{lot:"123"},answers:[{key:"court",value:"3x4"}],adjustments:{rooms:"2"}});
  expect(latest()[1].territory.confirmed).toBeFalsy();
  expect(find("guide-confirm").checked).toBe(false);
  await click("guide-manual");
  expect(find("reg-city").value).toBe("");
});

test("P15 regulation reading uses a separate PDF, requires explicit upload and shows original pages as text",async()=>{
  await mount("en"); await attach(pdf);
  const regulation = new File(["%PDF-1.7"],"law.pdf",{type:"application/pdf"});
  const pick = file=>act(async()=>{
    const el = find("reg-file");
    Object.defineProperty(el,"files",{value:[file],configurable:true});
    el.dispatchEvent(new Event("change",{bubbles:true}));
  });
  await pick({name:"large.pdf",size:16*1024*1024+1});
  expect(host.textContent).toContain("16 MiB");
  expect(find("reg-read")).toBeNull();
  await pick(regulation);
  await field("reg-page","63");
  expect(api.post).not.toHaveBeenCalled();
  response({pages:[{page:63,source:"ocr",text:"<em>قانون</em>",signals:[{reference:"Loi",excerpt:"Extrait"}]}],
    total:80,next:64,partial:true,matches:[{id:"02",title:"Urbanisme"}]});
  await click("reg-read");
  expect(latest()).toEqual([url+"regulations/read",regulation,expect.objectContaining({params:{start:63,count:3,ocr_lang:"fra+ara"}})]);
  expect(find("reg-reading").querySelector("em")).toBeNull();
  for (const word of ["قانون","63 / 80","Urbanisme","Partial","Extrait"]) expect(find("reg-reading").textContent).toContain(word);
  response({pages:[{page:64,source:"text",text:"Text"}],total:80});
  await click("reg-next"); expect(latest()[2].params.start).toBe(64);
  expect(find("reg-reading").textContent).not.toContain("قانون");
  await field("reg-ocr","ara");
  expect(find("reg-reading")).toBeNull();
  response({pages:[{page:64,source:"ocr",text:"التعمير"}],total:80});
  await click("reg-read");
  expect(latest()[2].params).toEqual({start:64,count:3,ocr_lang:"ara"});
  response(documentData); response(start); await click("guide-start");
  expect(api.post.mock.calls.at(-2)[1]).toBe(pdf);
  expect(latest()[1]).not.toHaveProperty("territory");
  expect(latest()[1].document).toEqual(documentData.document);
});

test("P15 catalogue filtering and user choice keep the municipal source explicit",async()=>{
  await mount();
  api.get.mockResolvedValue({data:{items:[
    {id:"01",title:"Profession",url:"https://example.org/regulation"},
    {id:"21",title:"Arrêté",scope:"Casablanca",url:"javascript:alert(0)"},
  ]}});
  await act(async()=>{
    const library = find("reg-library").parentElement;
    library.open=true;
    library.dispatchEvent(new Event("toggle"));
  });
  expect(api.get).toHaveBeenCalledWith(url+"regulations",expect.anything());
  expect(find("reg-list").querySelectorAll("a")).toHaveLength(1);
  await field("reg-search","arrete");
  expect(find("reg-source-01")).toBeNull();
  await click("reg-source-21"); await field("reg-city","Marrakech");
  await field("design-text",text); response(start); await click("guide-start");
  expect(latest()[1].territory).toEqual({source_ids:["21"],city:"Marrakech"});
});

test("P15 shows every blocking variant in full, outside disclosures, with no drawing or export",async()=>{
  await mount();
  await field("design-text",text);
  const checks = [0,1,2].map(variant=>({code:"court",status:"warning",blocking:true,variant,
    label:"Cour",detail:"Écart mesuré pour le dessin "+variant,source:"Source "+variant}));
  response({ready:false,choices:[],regulation:{checks}});
  await click("guide-start");
  const blockers = find("reg-blockers");
  expect(blockers.closest("details")).toBeNull();
  expect(blockers.querySelectorAll("li")).toHaveLength(3);
  for (const c of checks) {
    expect(blockers.textContent).toContain("Variante "+String.fromCharCode(c.variant+65));
    expect(blockers.textContent).toContain(c.detail);
    expect(blockers.textContent).toContain(c.source);
  }
  expect(find("guide-confirm")).toBeNull();
  expect(find("guide-draw")).toBeNull();
  expect(find("guide-pdf")).toBeNull();
});

test("guided edit uses the selected variant, shows real delta and restores without prior consent", async()=>{
  await mount();
  await field("design-text",text);
  const cards=(size)=>({...ready,choices:ready.choices.map((c,i)=>({...c,measures:{
    salon_m2:size+i,rooms:3,side:"left",stair:"1,2,3,4",preferred:i===0,circulation_m2:14.1,
  }}))});
  response(cards(24)); await click("guide-start");
  await click("guide-choice-1");
  await click("guide-confirm");
  await field("guide-change","Agrandis le salon de 4 m² et garde les chambres");
  response({report:cards(29),answers:[],adjustments:{salon_m2:"29",lock_rooms:"3"}});
  await click("guide-revise");
  expect(latest()[1].index).toBe(1);
  expect(find("guide-delta").textContent).toContain("25,00 m² → 29,00 m²");
  expect(find("guide-confirm").checked).toBe(false);
  await click("guide-undo");
  expect(find("guide-delta")).toBeNull();
  expect(find("guide-confirm").checked).toBe(false);
  expect(find("guide-choice-1").getAttribute("aria-pressed")).toBe("true");
});

test("P17 separates variant sightlines, minimum window ratio and provisional assessment", async()=>{
  await mount();
  await field("design-text",text);
  response({...ready,choices:ready.choices.map((c,i)=>({...c,measures:{
    preferred:i===1,circulation_m2:15,quality:{
      light_min_cm_m2:5.1+i,light_weakest:"Étage",circulation_pct:23,
      best_light:i===1,views:i ? [] : [{level:"RDC",room:"WC",from_room:"Salon",angle_deg:13}],blind:[]
    }
  }}))});
  await click("guide-start");
  expect(find("guide-quality").textContent).toContain("Salon → WC");
  await click("guide-choice-1");
  expect(find("guide-quality").textContent).not.toContain("Salon → WC");
  expect(find("guide-quality").textContent).toContain("6,1 cm/m²");
  expect(find("guide-quality").textContent).toContain("lux");
  expect(find("guide-confirm").checked).toBe(false);
});

const stairStudy = {
  token:"a".repeat(64),
  plan_view:[11,44,177,171],
  options:["u","l","winder","spiral"].map(kind=>({
    kind,ok:true,svg:'<svg xmlns="http://www.w3.org/2000/svg"/>',scale:25,
    width:3150,depth:3150,risers:18,going:275,rise:166.67,pitch:31.2,
    clearance:2600,blondel:608.34,walk_length:5300,opening:[0,0,3150,3150],
    notes:["Contrôler la trémie."],
  })).concat({kind:"straight",ok:false,reasons:["Profondeur insuffisante."]}),
};

test("stairs compare five shapes, render the selected sheet as an image and bind each consent to one shape",async()=>{
  await mount();
  await click("design-mode-stairs");
  expect(api.post).not.toHaveBeenCalled();
  response(stairStudy); await click("stairs-review");
  const body={width:4200,depth:4200,height:3000,flight:1000,going:280,gap:100,slab:180,
    guard:1000,clearance:2100,elevation:0,risers:null,landing:null,opening_width:null,
    opening_depth:null,lang:"fr",mode:"balanced",turn:"right"};
  expect(latest()).toEqual([url+"stairs/review",body,{timeout:90000}]);
  expect(find("stairs-count").textContent).toContain("4 / 5");
  expect(find("stairs-skipped").textContent).toContain("Profondeur insuffisante.");
  expect(find("stairs-option-l").getAttribute("aria-pressed")).toBe("true");
  expect(find("stairs-option-l").querySelector("svg").getAttribute("viewBox")).toBe("11 44 177 171");
  expect(find("stairs-option-l").querySelector("image").getAttribute("href")).toBe("blob:local-test");
  expect(find("stairs-notes").textContent).toContain("Contrôler la trémie.");
  expect(find("stairs-panel").querySelector("img").src).toBe("blob:local-test");
  expect(find("stairs-pdf").disabled).toBe(true);
  await click("stairs-zoom");
  await click("stairs-confirm");
  await click("stairs-option-u");
  expect(find("stairs-zoom").getAttribute("aria-pressed")).toBe("false");
  expect(find("stairs-confirm").checked).toBe(false);
  expect(find("stairs-dxf").disabled).toBe(true);
  await click("stairs-confirm");
  for (const fmt of ["pdf","dxf"]) {
    const sheet = new Blob(["sheet"]);
    response(sheet); await click("stairs-"+fmt);
    expect(latest()).toEqual([url+"stairs/export/"+fmt,{...body,token:stairStudy.token,confirmed:true,kind:"u"},
      {responseType:"blob",timeout:90000}]);
    expect(downloadLocal).toHaveBeenLastCalledWith(sheet,"SMK-ESCALIER-U."+fmt);
  }
  await field("stairs-height","3100");
  expect(find("stairs-confirm")).toBeNull();
  expect(find("stairs-panel").querySelector("img")).toBeNull();
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:local-test");
});

test("the L example fills a fresh draft, preserving mode but clearing confirmation and previous selection",async()=>{
  await mount();
  await click("design-mode-stairs");
  await field("stairs-mode","standard");
  await field("stairs-turn","left");
  await field("stairs-guard","950");
  await field("stairs-slab","220");
  await field("stairs-opening_width","4100");
  await field("stairs-opening_depth","3950");
  response(stairStudy); await click("stairs-review");
  await click("stairs-option-u"); await click("stairs-confirm");
  await click("stairs-example");
  expect(find("stairs-confirm")).toBeNull();
  expect(find("stairs-parameters").open).toBe(true);
  expect(api.post).toHaveBeenCalledTimes(1);
  response(stairStudy); await click("stairs-review");
  expect(latest()[1]).toEqual({mode:"standard",turn:"right",lang:"fr",width:3960,depth:3960,
    height:3150,flight:1500,going:250,risers:18,landing:null,guard:1000,slab:180,
    gap:100,elevation:0,clearance:2100,opening_width:null,opening_depth:null});
  expect(find("stairs-option-l").getAttribute("aria-pressed")).toBe("true");
  expect(find("stairs-confirm").checked).toBe(false);
});

test("stairs reject unpaired openings and decimals, then update dimensions, turn and mode on recomputation",async()=>{
  await mount("en");
  await click("design-mode-stairs");
  await field("stairs-width","850.3");
  await click("stairs-review");
  expect(find("stairs-error").textContent).toContain("Available width");
  await field("stairs-width","3850");
  await field("stairs-opening_width","3000");
  await click("stairs-review");
  expect(find("stairs-parameters").open).toBe(true);
  expect(find("stairs-error").textContent).toContain("both opening dimensions");
  expect(api.post).not.toHaveBeenCalled();
  await field("stairs-opening_depth","3450");
  await field("stairs-risers","19");
  await field("stairs-elevation","-2800");
  await field("stairs-turn","left");
  await field("stairs-mode","standard");
  response(stairStudy); await click("stairs-review");
  expect(latest()[1]).toMatchObject({width:3850,opening_width:3000,opening_depth:3450,risers:19,
    elevation:-2800,mode:"standard",lang:"en",turn:"left"});
  await click("stairs-confirm");
  await field("stairs-mode","balanced");
  expect(find("stairs-pdf")).toBeNull();
  response(stairStudy); await click("stairs-review");
  expect(find("stairs-confirm").checked).toBe(false);
});

test("stairs show rejected shapes without a fake sheet and refuse incomplete or duplicate comparisons",async()=>{
  await mount();
  await click("design-mode-stairs");
  response({options:stairStudy.options.map(({kind})=>({kind,ok:false,reasons:["Agrandir la cage."]}))});
  await click("stairs-review");
  expect(find("stairs-count").textContent).toContain("0 / 5");
  expect(find("stairs-skipped").open).toBe(true);
  expect(find("stairs-confirm")).toBeNull();
  for(const reply of [
    {...stairStudy,token:null},
    {...stairStudy,options:[stairStudy.options[1],...stairStudy.options.slice(1)]},
    {...stairStudy,options:stairStudy.options.slice(1)},
  ]) {
    response(reply);await click("stairs-review");
    expect(find("stairs-error").textContent).toContain("incomplète");
    expect(find("stairs-zoom")).toBeNull();
  }
});

test("stairs never download an error payload and clear the study when the signature is stale",async()=>{
  await mount();
  await click("design-mode-stairs");
  response(stairStudy); await click("stairs-review");
  await click("stairs-confirm");
  response(new Blob(["{}"],{type:"application/json"})); await click("stairs-pdf");
  expect(find("stairs-error").textContent).toContain("indisponible");
  api.post.mockRejectedValueOnce({response:{status:409,data:{detail:"Étude périmée."}}});
  await click("stairs-dxf");
  expect(find("stairs-error").textContent).toBe("Étude périmée.");
  expect(find("stairs-confirm")).toBeNull();
  expect(downloadLocal).not.toHaveBeenCalled();
});

test("guided stair study copies floor, mode and turn without forwarding the source token or changing the drawing",async()=>{
  await mount();
  await field("design-text",text);
  await field("guide-mode","standard");
  response(ready); await click("guide-start");
  await click("guide-confirm");
  const drawing=preview(floors);
  const s={up:true,box:[100,200,2200,4200],floor_height_mm:3300,risers:20,flight_width_mm:1000,
    turn:"left",rail_mm:100,going_mm:280,landing_mm:1380,run_mm:2520};
  drawing.floors[1].stairs=s;
  drawing.floors[1].cad={level:{elevation_mm:3200}};
  drawing.floors[2].stairs={...s,up:false,down:true};
  response(drawing);await click("guide-draw");
  await field("guide-floor","2");
  expect(find("stairs-arrival").textContent).toContain("niveau inférieur");
  expect(find("stairs-from-plan")).toBeNull();
  await field("guide-floor","1");
  await click("stairs-from-plan");
  expect(find("stairs-example")).toBeNull();
  expect(find("stairs-panel").textContent).toContain("bande d’approche de 100 mm");
  expect(api.post).toHaveBeenCalledTimes(2);
  response(stairStudy); await click("stairs-review");
  expect(latest()[1]).toMatchObject({mode:"standard",width:2100,depth:4000,height:3300,elevation:3200,
    risers:20,landing:1380,gap:100,turn:"left",going:280});
  expect(latest()[1].token).toBeUndefined();
  expect(find("stairs-option-u").getAttribute("aria-pressed")).toBe("true");
  await click("stairs-back");
  expect(find("design-mode-study").getAttribute("aria-pressed")).toBe("true");
  expect(find("guide-floor").value).toBe("1");
  expect(find("guide-preview")).toBeTruthy();
  expect(api.post).toHaveBeenCalledTimes(3);
});

const levelsU=["RDC","R+1","R+2","Terrasse"].map((label,i)=>({label,
  rooms:[{name:"Escalier",area:8.4}],
  section:{base_mm:3000*i,top_mm:3000*(i+1),court_open:true,risers:i===3 ? 0 : 18,rise_mm:166.7},
}));
const levelsL=levelsU.map(f=>({...f,rooms:[{name:"Escalier",area:5.8}]}));
const coordination={kind:"l", width_mm:3240,depth_mm:3240,flights:6,flight_width_mm:1000,
  landing_mm:1000,going_mm:280,slab_mm:180,clearance_mm:2200,beams_checked:false,warning:"Vérifier les appuis."};
const offerL={ready:true,token:"signed-L",alternatives:1,choices:[{label:"A",floors:levelsL,coordination}]};
const previewL=()=>({floors:preview(levelsL).floors.map(f=>({...f,stairs:{kind:"l"}}))});
async function originalU(lang="fr") {
  await mount(lang);
  await field("design-text",text);
  response({ready:true,token:"signed-U",alternatives:1,choices:[{label:"A",floors:levelsU}]});
  await click("guide-start");
  await click("guide-confirm");
  const u=preview(levelsU);
  u.floors.forEach((f,i)=>{f.stairs={up:i<3,box:[100,200,2200,4200],floor_height_mm:3000,
    flight_width_mm:1000,rail_mm:100,going_mm:280,landing_mm:1660,risers:18,run_mm:2240};});
  response(u); await click("guide-draw");
}
async function proposeL(offer=offerL) {
  response(offer); await click("guide-study-l");
  await click("guide-confirm");
  response(previewL()); await click("guide-draw");
}

test("a blocked stair proposal and a stale review both leave the U and its exports in place",async()=>{
  await originalU();
  await field("guide-floor","2");
  response({ready:false,choices:[],warnings:["Trémie trop étroite."]});
  await click("guide-study-l");
  expect(find("guide-error").textContent).toContain("Trémie trop étroite");
  expect(find("guide-floor").value).toEqual("2");
  api.post.mockRejectedValueOnce({response:{status:409,data:{detail:"Demande à revoir."}}});
  await click("guide-study-l");
  expect(find("guide-error").textContent).toContain("Demande à revoir");
  expect(find("guide-floor").value).toEqual("2");
  response(pdf);await click("guide-pdf");
  expect(latest()[1]).toMatchObject({token:"signed-U",floor:2});
  expect(latest()[1].stair_kind).toBeUndefined();
});

test("workshop returns to the signed guide without applying arbitrary dimensions and old links expire",async()=>{
  await originalU();
  await click("stairs-from-plan");
  await field("stairs-width","4500");
  response(offerL);await click("stairs-integrated");
  expect(latest()).toEqual([url+"review",{text,lang:"fr",balanced:true,answers:[],document:null,stair_kind:"l"},{timeout:180000}]);
  expect(find("guide-stair-comparison").textContent).toContain("Vérifier les appuis.");
  expect(find("guide-confirm").checked).toBe(false);
  expect(find("guide-preview")).toBeNull();
  await click("guide-restore-u");
  await click("design-mode-stairs");
  const count=api.post.mock.calls.length;
  await click("stairs-integrated");
  expect(api.post).toHaveBeenCalledTimes(count);
  expect(find("guide-error").textContent).toContain("La demande a changé");
});

test("no substituted U floor may appear in an L preview and cancel restores the original active floor",async()=>{
  await originalU("en");
  await field("guide-floor","1");
  response(offerL);await click("guide-study-l");
  expect(find("guide-stair-comparison").textContent).toContain("Beam positions");
  expect(find("guide-edit")).toBeNull();
  expect(find("guide-revise")).toBeNull();
  await click("guide-confirm");
  const wrong=previewL();wrong.floors[2].stairs.kind="u";
  response(wrong);await click("guide-draw");
  expect(find("guide-preview")).toBeNull();
  expect(find("guide-error").textContent).toContain("differs");
  await click("guide-restore-u");
  expect(find("guide-floor").value).toEqual("1");
  expect(find("guide-confirm").checked).toBe(true);
});

test("L preview requires explicit retention before any floor or building export, then rolls back",async()=>{
  await originalU();
  await proposeL();
  expect(latest()[1]).toMatchObject({stair_kind:"l",token:"signed-L",index:0,confirmed:true});
  expect(find("guide-pdf")).toBeNull();
  expect(find("building-export")).toBeNull();
  await click("guide-retain-l");
  await field("guide-floor","3");
  response(pdf);await click("guide-pdf");
  expect(latest()[1]).toMatchObject({stair_kind:"l",token:"signed-L",floor:3});
  expect(downloadLocal).toHaveBeenCalledWith(pdf,"SMK-L-V1-Terrasse.pdf");
  const zip=new Blob(["PK"],{type:"application/zip"});
  response(zip);await click("building-export");
  expect(latest()[0]).toBe(url+"building/export");
  expect(latest()[1]).toMatchObject({stair_kind:"l",token:"signed-L",index:0,confirmed:true});
  expect(downloadLocal).toHaveBeenCalledWith(zip,"SMK-L-V1.zip");
  response(pdf);await click("building-export");
  expect(downloadLocal).toHaveBeenCalledTimes(2);
  await click("guide-cancel-l");
  expect(find("guide-floor").value).toBe("0");
  expect(find("building-export")).toBeNull();
  response(pdf);await click("guide-pdf");
  expect(latest()[1].token).toBe("signed-U");
});

test("DXF return is sent only on request and a missing floor cannot silently pass",async()=>{
  await originalU();
  await proposeL();await click("guide-retain-l");
  const put=file=>act(async()=>{
    const input=find("building-file");
    Object.defineProperty(input,"files",{value:[file],configurable:true});
    input.dispatchEvent(new Event("change",{bubbles:true}));
  });
  const count=api.post.mock.calls.length;
  await put(pdf);
  expect(find("building-check").disabled).toBe(true);
  await put(new File([new Uint8Array(4*1024*1024+1)],"big.zip"));
  expect(find("building-check").disabled).toBe(true);
  await put(new File(["PK"],"test.zip"));
  expect(api.post).toHaveBeenCalledTimes(count);
  response({ok:true,levels:[],issues:[]});await click("building-check");
  expect(latest()[0]).toBe(url+"building/check");
  expect(latest()[1].get("file").name).toBe("test.zip");
  expect(JSON.parse(latest()[1].get("choice"))).toMatchObject({token:"signed-L",stair_kind:"l",confirmed:true});
  expect(find("building-report")).toBeNull();
  response({ok:false,levels:[],issues:["R+1 manquant"]});await click("building-check");
  expect(find("building-report").textContent).toContain("R+1 manquant");
  response({ok:true,levels:levelsL.map(f=>({label:f.label,ok:true,issues:[]})),issues:[]});
  await click("building-check");
  expect(find("building-report").textContent).toContain("Tracés concordants");
  await put(pdf);
  expect(find("building-report")).toBeNull();
});

test("unknown beams remain unknown, surveyed beams are checked and bound to every signed action",async()=>{
  await originalU();
  await click("beam-add");
  expect(find("guide-study-l").disabled).toBe(true);
  for (const [key,value] of Object.entries({level:"2",x:"0",right:"800",y:"4000",top:"5200",drop:"179"})) {
    await field("beam-0-"+key,value);
  }
  expect(find("guide-study-l").disabled).toBe(true);
  await field("beam-0-drop","200");
  await field("beam-0-right","0");
  expect(find("guide-study-l").disabled).toBe(true);
  await field("beam-0-right","800");
  const beams=[{level:2,x:0,right:800,y:4000,top:5200,drop:200}];
  response({ready:false,warnings:["Poutre en conflit au R+2"]});
  await click("guide-study-l");
  expect(latest()[1]).toMatchObject({stair_kind:"l",beams});
  expect(find("guide-error").textContent).toContain("Poutre en conflit");
  expect(find("beam-0-drop").value).toBe("200");
  await field("beam-0-drop","180");
  beams[0].drop=180;
  response(offerL);await click("guide-study-l");
  expect(find("guide-error").textContent).toContain("contrôle des poutres");
  expect(find("guide-preview")).not.toBeNull();
  await proposeL({...offerL,choices:[{...offerL.choices[0],coordination:{...coordination,beams_checked:true}}]});
  expect(find("guide-beam-checked").textContent).toContain("R+2");
  expect(latest()[1]).toMatchObject({stair_kind:"l",beams});
  await click("guide-retain-l");
  response(pdf);await click("guide-pdf");
  expect(latest()[1]).toMatchObject({stair_kind:"l",beams});
  await click("guide-restore-u");
  expect(find("beam-0-drop").value).toBe("180");
  await click("beam-0-remove");
  response(offerL);await click("guide-study-l");
  expect(latest()[1].beams).toBeUndefined();
});

test("an approved sheet changes view, keeps its selected level and exports only the displayed style",async()=>{
  await mount();
  await field("design-text",text);
  response(ready); await click("guide-start");
  await click("guide-confirm");
  response({...preview(floors),sheet_style:"presentation"}); await click("guide-draw");
  expect(find("guide-sheet-presentation").getAttribute("aria-pressed")).toBe("true");
  await field("guide-floor","1");
  response(pdf); await click("guide-pdf");
  expect(latest()[1]).toMatchObject({sheet_style:"presentation",floor:1});
  expect(downloadLocal).toHaveBeenLastCalledWith(pdf,"SMK-V1-R+1-presentation.pdf");
  response({...preview(floors),sheet_style:"technique"}); await click("guide-sheet-technique");
  expect(latest()[1]).toMatchObject({sheet_style:"technique",token:ready.token,index:0,confirmed:true});
  expect(find("guide-floor").value).toBe("1");
  expect(find("guide-sheet-technique").getAttribute("aria-pressed")).toBe("true");
  const dxf=new Blob(["DXF"]);
  response(dxf); await click("guide-dxf");
  expect(latest()[1]).toMatchObject({sheet_style:"technique",floor:1});
  expect(downloadLocal).toHaveBeenLastCalledWith(dxf,"SMK-V1-R+1-technique.dxf");
  response(preview(floors)); await click("guide-sheet-classic");
  expect(latest()[1].sheet_style).toBeUndefined();
  expect(find("guide-sheet-classic").getAttribute("aria-pressed")).toBe("true");
  response(pdf); await click("guide-pdf");
  expect(downloadLocal).toHaveBeenLastCalledWith(pdf,"SMK-V1-R+1.pdf");
  const n=api.post.mock.calls.length;
  await click("guide-sheet-classic");
  expect(api.post).toHaveBeenCalledTimes(n);
});

test("a classic fallback is announced and never downloads a presentation file by mistake",async()=>{
  await mount("en"); await field("design-text",text);
  response(ready); await click("guide-start"); await click("guide-confirm");
  response({...preview(floors),sheet_style:"classic",sheet_warning:"Layout not supported here."});
  await click("guide-draw");
  expect(find("guide-sheet-detail").textContent).toBe("Layout not supported here.");
  expect(find("guide-sheet-classic").getAttribute("aria-pressed")).toBe("true");
  response(pdf);await click("guide-pdf");
  expect(latest()[1].sheet_style).toBeUndefined();
  expect(downloadLocal).toHaveBeenLastCalledWith(pdf,"SMK-V1-RDC.pdf");
  api.post.mockRejectedValueOnce({response:{status:422,data:{detail:"Sheet unavailable"}}});
  await click("guide-sheet-technique");
  expect(find("guide-error").textContent).toContain("Sheet unavailable");
  expect(find("guide-sheet-classic").getAttribute("aria-pressed")).toBe("true");
});

test("dual L folder includes both views, follows confirmation and compares the technical DXFs",async()=>{
  await originalU();
  response(offerL); await click("guide-study-l"); await click("guide-confirm");
  response({...previewL(),sheet_style:"presentation"}); await click("guide-draw");
  expect(find("building-export")).toBeNull();
  await click("guide-retain-l");
  response({...previewL(),sheet_style:"technique"}); await click("guide-sheet-technique");
  expect(find("building-dual").textContent).toContain("Deux planches");
  expect(find("building-return").textContent).toContain("Excluez le dossier Presentation");
  const archive=new File(["PK"],"return.zip",{type:"application/zip"});
  response(archive);await click("building-export");
  expect(latest()[1]).toMatchObject({sheet_style:"presentation",token:"signed-L",stair_kind:"l"});
  expect(downloadLocal).toHaveBeenCalledWith(archive,"SMK-L-V1-A3.zip");
  await act(async()=>{
    const el=find("building-file");
    Object.defineProperty(el,"files",{value:[archive],configurable:true});
    el.dispatchEvent(new Event("change",{bubbles:true}));
  });
  response({ok:false,levels:[],issues:["RDC manquant"]});await click("building-check");
  expect(JSON.parse(latest()[1].get("choice"))).toMatchObject({sheet_style:"presentation",token:"signed-L"});
  response(previewL());await click("guide-sheet-classic");
  expect(find("building-dual")).toBeNull();
  expect(find("building-report")).toBeNull();
  expect(find("building-check").disabled).toBe(true);
  await click("guide-cancel-l");
  expect(find("building-export")).toBeNull();
  expect(find("guide-sheet-classic").getAttribute("aria-pressed")).toBe("true");
});

test("changing the drawing style cannot substitute a different staircase",async()=>{
  await originalU();
  const wrong=preview(levelsU);
  wrong.floors[0].stairs={risers:16};
  response({...wrong,sheet_style:"technique"});await click("guide-sheet-technique");
  expect(find("guide-preview")).toBeNull();
  expect(find("guide-confirm").checked).toBe(false);
  expect(find("guide-error").textContent).toContain("diffère");
});

test("the selected variant shows its own ceiling, margin and datum warning",async()=>{
  await mount();
  await field("design-text",text);
  const heights = [
    {total_mm:10480,limit_mm:"10500",remaining_mm:"20",source:"Cahier p. 5",ground_rise_mm:null},
    {total_mm:11800,limit_mm:null,ground_rise_mm:100}
  ];
  response({...ready,choices:ready.choices.map((v,i)=>({...v,height_check:heights[i]}))});
  await click("guide-start");
  const value=()=>find("guide-height-check").textContent;
  for (const part of ["10,48 m","10,50 m","20 mm","Cahier p. 5","supposé"]) expect(value()).toContain(part);
  await click("guide-choice-1");
  expect(value()).toContain("Plafond non vérifié");
  expect(value()).not.toContain("20 mm");
  expect(value()).toContain("+100 mm");
});
