import { act } from "react";
import { createRoot } from "react-dom/client";
import PermitReview from "./PermitReview";
import { parseClauses } from "./PermitClauses";
import { blankReview, readDraft, reviewKey, reviewOf, saveDraft, updateRule, updateSite } from "./permitModel";
import { permitHtml } from "./permitReport";
import { downloadLocal } from "./studyFiles";

jest.mock("./studyFiles",()=>({downloadLocal:jest.fn()}));
globalThis.IS_REACT_ACT_ENVIRONMENT=true;

const floors=[0,1,2].map(index=>({
  id:"sketch-"+index,width:10.6,depth:8.8,usable_area:[75.86,75.09,75.48][index],
  level:{index,label:index?"R+"+index:"RDC",elevation_mm:index*3000,
    stairs:{floor_height_mm:3000,risers:18,going_mm:280,flight_width_mm:1000}},
  geometry:{walls:[[[0,0],[10600,0],[10600,200],[0,200]]]},openings:[{kind:"door",box:[200,0,1100,200]}],
}));
const scope="/projects/fictional/design";
const key=reviewKey(floors,scope);
const site={city:"Marrakech",lot:"L-123",zone:"Z0",plot:"200",datum:"0",roof:"0,42"};
const source={kind:"local",document:"Exercice de studio, v1",page:"p. 7",checked:true};
function ready() {
  const values=blankReview();
  Object.assign(values.site,site);
  Object.entries({height:"9,42",levels:"3",coverage:"46.64",density:"1,399",rise:"166,666",going:"280",flight:"1001"})
    .forEach(([id,value])=>Object.assign(values.rules[id],source,{value}));
  return values;
}
function status(values,model=floors) {
  return Object.fromEntries(reviewOf(model,values).rows.map(r=>[r.id,r.status]));
}

test("outer surfaces exclude no stair area and thresholds use unrounded dimensions",()=>{
  const values=ready();
  const result=reviewOf(floors,values);
  expect(result.metrics).toMatchObject({footprint:93.28,gross:279.84,stack:9});
  expect(status(values)).toEqual({levels:"match",height:"match",coverage:"match",density:"exceeded",
    rise:"exceeded",going:"match",flight:"exceeded"});
  expect(result.pending).toBe(0);
  expect(result.blocked).toBe(3);
  const height=result.rows.find(r=>r.id==="height");
  expect(height.actual).toBe(9.42);
  values.site.datum="0,001";
  expect(status(values).height).toBe("exceeded");
  values.site.datum="-0.10";
  expect(status(values).height).toBe("match");
});

test("incomplete or inconsistent measurements cannot create a favorable result",()=>{
  const values=ready();
  values.site.datum="";
  values.site.plot="89";
  values.rules.levels.value="2.5";
  values.rules.flight.value="1e3";
  values.rules.going.value="280 mm";
  expect(status(values)).toMatchObject({height:"unmeasured",levels:"invalid",coverage:"invalid",
    density:"invalid",flight:"invalid",going:"invalid"});
  expect(reviewOf(floors,values).metrics.plotTooSmall).toBe(true);
  values.site.plot="";values.site.roof="999,1234";
  expect(status(values)).toMatchObject({height:"invalid",coverage:"unmeasured",density:"unmeasured"});
  const bad=floors.map(f=>({...f,level:{...f.level,elevation_mm:0}}));
  bad[1].width=10.4;
  expect(status(ready(),bad)).toMatchObject({height:"unmeasured",coverage:"unmeasured",density:"unmeasured",rise:"unmeasured"});
});

test("confirmed rules require applicability, unit and source confirmation for the current site",()=>{
  const values=ready();
  const changed=updateRule(values,"height",{page:"p. 5"});
  expect(status(changed).height).toBe("unchecked");
  expect(status(values).height).toBe("match");
  expect(status(updateSite(values,"lot","L-456")).height).toBe("unchecked");
  expect(status(updateSite(values,"city"," ")).height).toBe("context");
  values.rules.height.document=" ";
  expect(status(values).height).toBe("evidence");
  values.rules.height.value="";
  expect(status(values).height).toBe("missing");
});

test("document list changes with the case and evidence is needed for review and exclusion",()=>{
  const values=ready();
  values.files.ownership.status="seen";values.files.location.status="exempt";
  expect(reviewOf(floors,values).done).toBe(0);
  values.files.ownership.note="A-1";values.files.location.note="Raison d’essai";
  expect(reviewOf(floors,values).done).toBe(2);
  const other=updateSite(updateSite(values,"operation","1"),"registration","1");
  const first=reviewOf(floors,other);
  expect(first.done).toBe(0);
  expect(first.items.some(item=>item.id==="existing")).toBe(false);
  expect(first.items.find(item=>item.id==="boundary").label[0]).toMatch(/ANCFCC/);
  const renewed=reviewOf(floors,updateSite(updateSite(other,"operation","2"),"registration","2"));
  expect(renewed.items.length).toBe(first.items.length+1);
  expect(renewed.items.find(item=>item.id==="boundary").label[0]).toMatch(/topographique/);
});

test("local draft is bound to the project and opening positions and never replays signed states",()=>{
  const values=ready();
  values.files.ownership={status:"seen",note:"ref 4"};
  const raw=saveDraft(key,values);
  expect(raw).not.toContain(scope);
  expect(raw).not.toContain("openings");
  expect(reviewKey(floors.map(f=>({...f,workspace:{sheets:{presentation:"ignored"}}})),scope)).toBe(key);
  expect(()=>readDraft(raw,reviewKey(floors,"different"))).toThrow("stale");
  const changed=floors.map(f=>({...f,openings:[{kind:"door",box:[210,0,1110,200]}]}));
  expect(()=>readDraft(raw,reviewKey(changed,scope))).toThrow("stale");
  const reopened=readDraft(raw,key);
  expect(status(reopened).height).toBe("unchecked");
  expect(reopened.files.ownership).toEqual({status:"review",note:"ref 4"});
  for(const test of [
    d=>{d.site.extra="unexpected";}, d=>{d.rules.height.checked="true";},
    d=>{d.files.ownership.status="exempt";}, d=>{d.site.plot="1".repeat(90);},
    d=>{d.site.city="a\u202Eb";}, d=>{d.files.plans.status="automatic";},
  ]) {
    const input=ready();test(input);
    expect(()=>readDraft(saveDraft(key,input),key)).toThrow("format");
  }
});

test("offline report escapes all manual content and carries outstanding items and sources",()=>{
  const values=ready();
  const attack='</td><img onerror=alert(1) src="https://invalid"><script>1</script>';
  values.rules.height.document=attack;
  values.site.city=attack;
  values.files.plans={status:"missing",note:attack};
  const text=permitHtml(floors,values,key,true);
  expect(text).toContain("default-src 'none'");
  expect(text).toContain("&lt;script&gt;");
  expect(text).not.toContain("<img");
  expect(text).not.toContain("<script");
  expect(text).toContain("Manquant");
  expect(text).toContain("93,28 m²");
  expect(text).toContain("https://rokhas.ma/");
  expect(text).toContain("Guide 2025");
  expect(text).not.toContain(scope);
  expect(permitHtml(floors,values,key,false)).toContain("Numerical mismatch");
});

let host,root;
const find=id=>host.querySelector('[data-testid="permit-'+id+'"]');
const press=id=>act(async()=>find(id).click());
async function mount(options={}) {
  await act(async()=>root.render(<PermitReview {...{floors,scope,fr:true,canExport:true,...options}}/>));
}
async function field(id,text) {
  await act(async()=>{
    const el=find(id);
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,text);
    el.dispatchEvent(new Event(el.tagName==="SELECT"?"change":"input",{bubbles:true}));
  });
}
beforeEach(()=>{
  jest.resetAllMocks();host=document.createElement("div");document.body.append(host);root=createRoot(host);
});
afterEach(async()=>{await act(async()=>root.unmount());host.remove();});

test("review panel confirms measurements on explicit action and gates exports on study approval",async()=>{
  await mount({canExport:false});
  await press("toggle");
  expect(find("report").disabled).toBe(true);
  expect(find("save").disabled).toBe(true);
  await press("save");
  expect(downloadLocal).not.toHaveBeenCalled();
  await mount();
  for(const [id,value] of Object.entries(site)) await field(id,value);
  await field("threshold-height","9.419");
  expect(find("check-height").disabled).toBe(true);
  for(const k of ["kind","document","page"]) await field(k+"-height",source[k]);
  expect(find("check-height").disabled).toBe(false);
  await press("check-height");
  expect(find("state-height").textContent).toContain("0,001 m");
  await field("page-height","p. 6");
  expect(find("check-height").checked).toBe(false);
  await press("tab-file");
  await field("item-ownership","seen");
  expect(find("toggle").textContent).toContain("0/17");
  await field("note-ownership","Ref. 4");
  expect(find("toggle").textContent).toContain("1/17");
  await press("report");await press("save");
  expect(downloadLocal).toHaveBeenNthCalledWith(1,expect.any(Blob),"SMK-Revue-permis.html");
  expect(downloadLocal).toHaveBeenNthCalledWith(2,expect.any(Blob),"SMK-Brouillon-permis.json");
  await mount({scope:"/project/other",fr:false});
  expect(find("city").value).toBe("");
  expect(find("toggle").textContent).toContain("Building permit");
});

test("unrelated inputs and partial geometry cannot open the review",async()=>{
  await mount({floors:null});expect(find("toggle")).toBeNull();
  await mount({floors:floors.slice(1)});expect(find("toggle")).toBeNull();
});

test("only complete French measurement lines are transcribed, with exact unit conversions",()=>{
  expect(parseClauses("Hauteur maximale : 932 cm\nGiron minimal : 0,28 m\nLargeur minimale de volée : 100 cm\nTaux maximal d’emprise au sol : 45 %"))
    .toEqual({height:"9.32",going:"280",flight:"1000",coverage:"45"});
  for(const text of ["Hauteur maximale : 9","Hauteur maximale : 9 m sauf dérogation","Hauteur maximale : 9 m\nHors secteur 2",
    "Hauteur maximale : 9 m\nHauteur maximale : 9 m","Largeur minimale de volée : 9 %","Hauteur maximale : 9999,5 mm",
    "COS = 4","Nombre maximal de niveaux : R+2","Giron minimal : 0.0001 m","Hauteur maximale : 9 mètres"]) {
    expect(parseClauses(text)).toBeNull();
  }
});

test("clause transfer requires citations, and neither confirms nor transmits the user's excerpt",async()=>{
  await mount();
  await press("toggle");await press("extract");
  for(const [id,value] of Object.entries(site)) await field(id,value);
  await field("lines","Hauteur maximale : 900 cm\nGiron minimal : 28 cm");
  expect(find("transfer").disabled).toBe(true);
  for(const k of ["kind","document","page"]) await field("source-"+k,source[k]);
  await press("transfer");
  expect(find("threshold-height").value).toBe("9");
  expect(find("threshold-going").value).toBe("280");
  expect(find("document-height").value).toBe(source.document);
  expect(find("check-height").checked).toBe(false);
  expect(find("lines").value).toBe("");
  expect(downloadLocal).not.toHaveBeenCalled();
});
