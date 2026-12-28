import { act } from "react";
import { createRoot } from "react-dom/client";
import FieldReview, { mergeReviews, summary } from "./FieldReview";
import { downloadLocal } from "./studyFiles";

jest.mock("./studyFiles",()=>({downloadLocal:jest.fn()}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const row = {slot:"D01",mode:"balanced",variant:"B",manual:90,assisted:18,
  corrections:2,verdict:"edited",reasons:["rules","access"]};
const json = (rows,kind="simulation")=>JSON.stringify({format:"smk-review-v1",kind,rows});

test("one dossier per mode, distinct reporting for edited, blocked and unedited sketches",()=>{
  const records = mergeReviews([],json([
    row, {...row,reasons:["access","rules"]},
    {...row,slot:"D02",verdict:"kept",reasons:[],corrections:0},
    {...row,slot:"D03",verdict:"blocked",corrections:0,variant:null,assisted:300},
    {...row,mode:"standard",assisted:135},
  ]),"simulation");
  expect(records).toHaveLength(4);
  expect(summary(records,"balanced")).toEqual({count:3,kept:1,edited:1,corrections:2,manual:180,assisted:36,gain:80});
  expect(summary(records,"standard").gain).toBe(-50);
  expect(summary([],"standard").gain).toBeNull();
});

test("conflicting imports are atomic, including within a single file",()=>{
  const before = [row];
  const conflict = {...row,variant:"C"};
  expect(()=>mergeReviews(before,json([{...row,slot:"D02"},conflict]),"simulation")).toThrow("duplicate");
  expect(before).toEqual([row]);
  expect(()=>mergeReviews([],json([row,conflict]),"simulation")).toThrow("duplicate");
  expect(()=>mergeReviews([],json([row]),"field")).toThrow("kind");
  const different = {...row,mode:"standard",manual:110};
  expect(()=>mergeReviews([],json([row,different]),"simulation")).toThrow("baseline");
  expect(()=>mergeReviews(before,json([different]),"simulation")).toThrow("baseline");
});

test.each([
  {project:"not allowed"}, {slot:"D11"}, {slot:["D01"]}, {mode:"constructor"}, {variant:"D"},
  {manual:0}, {manual:1.1}, {assisted:10081}, {assisted:"18"}, {corrections:-1}, {corrections:0},
  {verdict:"kept"}, {verdict:"blocked",corrections:0}, {reasons:["unknown"]}, {reasons:["access","access"]},
  {reasons:[]}, {reasons:["__proto__"]}, {reasons:null},
])("rejects extra or inconsistent record fields %j",patch=>{
  expect(()=>mergeReviews([],json([{...row,...patch}]),"simulation")).toThrow("invalid");
});

test("strict file schema rejects arbitrary text, oversized batches and metadata",()=>{
  for (const invalid of ["wrong", "null", "{}", json([]), json(Array(21).fill(row)),
    json([row]).replace("v1","v2"), json([row]).replace('{"format"','{"name":"ignored?","format"')]) {
    expect(()=>mergeReviews([],invalid,"simulation")).toThrow("invalid");
  }
});

describe("field review in the guide",()=>{
  let root, host;
  const find = id=>host.querySelector('[data-testid="'+id+'"]');
  const click = id=>act(async()=>find(id).click());
  const write = (id,value)=>act(async()=>{
    const el=find(id);
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
    el.dispatchEvent(new Event(el.tagName==="SELECT"?"change":"input",{bubbles:true}));
  });
  const render = (props={})=>act(async()=>root.render(<FieldReview tr={fr=>fr} balanced index={1} drawn {...props}/>));
  const load = async raw=>{
    const file = new File([raw],"example.json",{type:"application/json"});
    const el = find("review-file");
    Object.defineProperty(el,"files",{value:[file],configurable:true});
    await act(async()=>{
      const spy = jest.spyOn(FileReader.prototype,"readAsText");
      el.dispatchEvent(new Event("change",{bubbles:true}));
      if (spy.mock.instances.length) await new Promise(resolve=>spy.mock.instances[0].addEventListener("loadend",resolve));
      spy.mockRestore();
    });
  };
  beforeEach(()=>{
    downloadLocal.mockClear();
    host=document.createElement("div");
    document.body.append(host);
    root=createRoot(host);
  });
  afterEach(async()=>{
    await act(async()=>root.unmount());
    host.remove();
  });

  test("starts closed, requires explicit field attestation and exports only anonymous metrics",async()=>{
    await render();
    expect(find("field-review").open).toBe(false);
    await act(async()=>find("field-review").querySelector("summary").click());
    expect(find("review-kind").value).toBe("simulation");
    expect(find("review-export").disabled).toBe(true);
    await write("review-kind","field");
    await write("review-slot","D01");
    await write("review-verdict","edited");
    await write("review-manual","90");
    await write("review-assisted","18");
    await write("review-edits","2");
    await click("review-rules");
    await click("review-access");
    expect(find("review-add").disabled).toBe(true);
    await click("review-confirm");
    await click("review-add");
    expect(find("review-summary").textContent).toContain("Gain 80 %");
    expect(find("review-slot").options[1].disabled).toBe(true);
    await click("review-export");
    const [blob,name] = downloadLocal.mock.calls[0];
    expect(name).toBe("smk-field.json");
    const reader = new FileReader();
    const text = await new Promise(resolve=>{reader.onload=()=>resolve(reader.result);reader.readAsText(blob);});
    expect(JSON.parse(text)).toEqual(JSON.parse(json([row],"field")));
    await write("review-kind","simulation");
    expect(find("review-summary").textContent).toContain("0/10 dossiers");
    expect(find("review-export").disabled).toBe(true);
  });

  test("ten paired slots and repeated imports never count as twenty cases",async()=>{
    await render({drawn:false});
    expect(find("review-add")).toBeNull();
    const records = Array.from({length:10},(_,i)=>({...row,slot:"D"+String(i+1).padStart(2,"0")}));
    const raw = json([...records,...records.map(r=>({...r,mode:"standard"}))]);
    await load(raw);
    expect(find("review-summary").textContent).toContain("10/10 dossiers · 10/10 dans les deux modes");
    await load(raw);
    expect(find("review-message").textContent).toContain("déjà présents");
    await load(json([{...row,variant:"C"}]));
    expect(find("review-message").textContent).toContain("contradictoires");
    await load("x".repeat(48*1024+1));
    expect(find("review-message").textContent).toContain("invalide");
    expect(find("review-summary").textContent).toContain("10/10 dossiers");
    await write("review-kind","field");
    await load(raw);
    expect(find("review-message").textContent).toContain("type de journal");
    expect(find("review-summary").textContent).toContain("0/10 dossiers");
  });

  test("a blocked attempt requires a reason, is never a time saving and survives mode changes",async()=>{
    await render({drawn:false,blocked:true});
    expect(find("review-verdict")).toBeNull();
    await write("review-slot","D01");
    await write("review-manual","60");
    await write("review-assisted","2");
    expect(find("review-add").disabled).toBe(true);
    await click("review-other");
    await click("review-add");
    expect(find("review-summary").textContent).toContain("À reprendre ou bloqués 1");
    expect(find("review-summary").textContent).not.toContain("Gain");
    await render({balanced:false,tr:(_fr,en)=>en});
    expect(find("review-summary").textContent).toContain("1/10 cases");
    expect(find("review-slot").options[1].disabled).toBe(false);
    await write("review-slot","D01");
    await write("review-verdict","kept");
    expect(find("review-manual").readOnly).toBe(true);
    expect(find("review-manual").value).toBe("60");
    await write("review-assisted","70");
    await click("review-add");
    expect(find("review-summary").textContent).toContain("1/10 cases · 1/10 in both modes");
    expect(find("review-summary").textContent).toContain("Saving -17 %");
    await click("review-remove-D01-balanced");
    expect(find("review-summary").textContent).toContain("1/10 in both modes");
    await click("review-confirm-removal");
    expect(find("review-summary").textContent).toContain("0/10 in both modes");
  });
});
