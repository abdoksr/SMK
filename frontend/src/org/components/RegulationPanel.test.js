import {act, useState} from "react";
import {createRoot} from "react-dom/client";
import api from "@/org/lib/api";
import RegulationPanel, {territoryPayload} from "./RegulationPanel";

jest.mock("@/org/lib/api",()=>({__esModule:true,default:{get:jest.fn(),post:jest.fn()}}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let host,root;
const find = key=>host.querySelector('[data-testid="reg-'+key+'"]');
const click = key=>act(async()=>find(key).click());
const field = (key,value)=>act(async()=>{
  const el=find(key);
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
  el.dispatchEvent(new Event(el.tagName==="SELECT" ? "change" : "input",{bubbles:true}));
});

function Panel() {
  const [draft,set] = useState({});
  return <RegulationPanel endpoint="/project/" tr={fr=>fr} draft={draft} change={set}
    dirty={false} apply={()=>{}} valid={!!territoryPayload(draft)}/>;
}

function result(page,source="text",fingerprint="a".repeat(64)) {
  return {data:{pages:[{page,source,text:"Article "+page+" · "+(page===2 ? "التعمير" : "Un extrait"),
    rows:[{line:2,kind:"row",cells:["B","43 %"],excerpt:"B | 43 %",offset:8}]}],
    next:page+1,total:15,fingerprint}};
}
beforeEach(async()=>{
  jest.resetAllMocks();
  host=document.createElement("div");
  document.body.append(host);
  root=createRoot(host);
  await act(async()=>root.render(<Panel/>));
  await act(async()=>{
    const node=find("file");
    Object.defineProperty(node,"files",{value:[new File(["%PDF-"],"local.pdf")],configurable:true});
    node.dispatchEvent(new Event("change",{bubbles:true}));
  });
});
afterEach(async()=>{await act(async()=>root.unmount());host.remove();});

test("bounded automatic range retains offsets, language, search and original page numbers",async()=>{
  await field("end","13");expect(find("read").disabled).toBe(true);
  await field("end","3");await field("ocr","ara");
  for(const i of [1,2,3]) api.post.mockResolvedValueOnce(result(i,"ocr"));
  await click("read");
  expect(api.post.mock.calls.map(x=>x[2].params)).toEqual([1,2,3].map(i=>({start:i,count:4-i,ocr_lang:"ara"})));
  expect(find("rows-1")).toBeTruthy();expect(find("rows-3")).toBeTruthy();
  await field("query","التعمير");
  expect(find("rows-1")).toBeNull();
  expect(find("rows-2")).toBeTruthy();
  await act(async()=>find("rows-2").querySelector("button").click());
  expect(find("reference").value).toBe("PDF aaaaaaaaaaaaaaaa · p. 2 · l. 2");
  expect(find("coverage").value).toBe("");
  expect(find("confirm").checked).toBe(false);
});

test("partial failure retains earlier pages, allows resume and rejects mixed document identities",async()=>{
  await field("end","3");
  api.post.mockResolvedValueOnce(result(1)).mockRejectedValueOnce(new Error("Interrupted"));
  await click("read");
  expect(find("rows-1")).toBeTruthy();
  expect(host.querySelector('[role="alert"]').textContent).toContain("page 2");
  api.post.mockResolvedValueOnce(result(2,"text","b".repeat(64)));
  await click("next");
  expect(find("rows-1")).toBeTruthy();expect(find("rows-2")).toBeNull();
  api.post.mockResolvedValueOnce(result(2)).mockResolvedValueOnce(result(3));
  await click("next");
  expect(host.querySelector('[role="alert"]')).toBeNull();
  expect(find("rows-1")).toBeTruthy();expect(find("rows-3")).toBeTruthy();
  expect(api.post.mock.calls.map(c=>c[2].params.start)).toEqual([1,2,2,2,3]);
});

test("cancel halts the queue even with an outstanding late response",async()=>{
  await field("end","3");
  let resolve;
  api.post.mockResolvedValueOnce(result(1)).mockImplementationOnce(()=>new Promise(r=>{resolve=r;}));
  await click("read");await click("stop");
  expect(api.post.mock.calls[1][2].signal.aborted).toBe(true);
  await act(async()=>resolve(result(2)));
  expect(api.post).toHaveBeenCalledTimes(2);
  expect(find("rows-1")).toBeTruthy();expect(find("rows-2")).toBeNull();
  expect(find("next")).toBeTruthy();
});

test("positive metric and percentage constraints require explicit reconfirmation",async()=>{
  for(const k of ["city","zone","phase","lot","reference"]) await field(k,"Exemple");
  await field("usage","R+3");
  await field("coverage","100,1");
  expect(find("confirm").disabled).toBe(true);
  await field("coverage","85,50");
  await click("confirm");
  expect(find("confirm").checked).toBe(true);
  await field("front_setback","1,25");
  expect(find("confirm").checked).toBe(false);
  expect(territoryPayload({measurements:{front_setback:"1,25"}, max_coverage_pct:"85,50"}))
    .toEqual({territory:{measurements:{front_setback:1.25},max_coverage_pct:85.5}});
  expect(territoryPayload({max_coverage_pct:"0"})).toBeNull();
});

test("a long read stops after 12 pages, resumes, reloads an older page without moving the cursor",async()=>{
  await click("long");
  api.post.mockImplementation(async(_,file,{params:{start}})=>{
    const {data}=result(start,start===2 ? "unreadable" : "ocr");
    if(start===15) data.next=null;
    return {data};
  });
  await click("read");
  expect(api.post).toHaveBeenCalledTimes(12);
  expect(find("index").options.length).toBe(12);
  expect(find("next").textContent).toContain("13");
  await field("index","2");
  expect(api.post).toHaveBeenCalledTimes(12);
  expect(find("retry")).toBeTruthy();
  api.post.mockResolvedValueOnce(result(2));
  await click("retry");
  expect(find("retry")).toBeNull();
  expect(find("index").options.length).toBe(12);
  expect(find("next").textContent).toContain("13");
  await click("next");
  expect(find("index").options.length).toBe(15);
  expect(find("next")).toBeNull();
  expect(find("rows-15")).toBeTruthy();
  await field("index","1");
  expect(api.post.mock.calls.at(-1)[2].params).toEqual({start:1,count:1,ocr_lang:"fra+ara"});
  expect(find("rows-1")).toBeTruthy();
  expect(find("index").options.length).toBe(15);
  expect(find("next")).toBeNull();
});

test("long reading respects the transfer ceiling and a changed file cannot replace earlier results",async()=>{
  await act(async()=>{
    const el=find("file");
    Object.defineProperty(el,"files",{value:[{name:"large.pdf",size:16*1024*1024}],configurable:true});
    el.dispatchEvent(new Event("change",{bubbles:true}));
  });
  await click("long");
  api.post.mockResolvedValueOnce(result(1)).mockResolvedValueOnce(result(2))
    .mockResolvedValueOnce(result(3,"text","b".repeat(64)));
  await click("read");
  expect(api.post).toHaveBeenCalledTimes(2);
  await click("next");
  expect(host.querySelector('[role="alert"]').textContent).toContain("page 3");
  expect(find("rows-2")).toBeTruthy();
  expect(find("index").options.length).toBe(2);
  expect(find("next").textContent).toContain("3");
});

test("numeric clues and uncertain Arabic headers stay literal and require human confirmation",async()=>{
  const response=result(1);
  response.data.pages[0].prescriptions=[{
    line:3,field:"coverage",header:"المنطقة | نسبة التغطية",excerpt:"<b>س</b> | ٥٥",
    warnings:["HEADER_UNIT","TABLE","OCR"],value:"٥٥",unit:"٪",nearby_article:"المادة ٤",
  }];
  api.post.mockResolvedValueOnce(response);
  await click("read");
  const clues=find("clues-1");
  for(const s of ["المادة ٤","<b>س</b>","Vérifier les colonnes","Vérifier le scan","Aucun seuil appliqué"]) {
    expect(clues.textContent).toContain(s);
  }
  expect(clues.querySelector("b")).toBeNull();
  await act(async()=>clues.querySelector("button").click());
  expect(find("reference").value).toBe("PDF aaaaaaaaaaaaaaaa · p. 1 · l. 3");
  expect(find("coverage").value).toBe("");
  expect(find("confirm").checked).toBe(false);
});

test("only a reviewed source is linked, editing the lot suspends use",async()=>{
  const plot={city:"Marrakech",usage:"R+2",zone:"X",phase:"B",lot:"17",reference:"Dessin",note:"Note"};
  for(const [key,value] of Object.entries(plot)) await field(key,value);
  const doc=result(1);
  const row={field:"court",unit:"m²",page:1,line:2,nearby_article:"Article 1",value:"12",
    excerpt:"Cour minimale de 12 m².",local:{targets:["court_area"],proof:"excerpt",unit:"m²"}};
  doc.data.pages[0].prescriptions=[row];
  api.post.mockResolvedValueOnce(doc);
  await click("read");
  expect(find("link").disabled).toBe(true);
  await field("edition","Test 2026");
  await field("readback","12,0");
  await click("checked");
  expect(find("link").disabled).toBe(false);
  const link={...row,plot,edition:"Test 2026",target:"court_area",article:"Article 1",
    fingerprint:doc.data.fingerprint,receipt:"bound"};
  api.post.mockResolvedValueOnce({data:link});
  await click("link");
  expect(api.post.mock.calls[1].slice(0,2)).toEqual(["/project/regulations/link",
    {plot,edition:"Test 2026",target:"court_area",readback:"12,0",checked:true,proof:"excerpt"}]);
  expect(find("linked").textContent).toContain(row.excerpt);
  expect(territoryPayload({...plot,links:[link]}).territory.local_rules).toEqual(["bound"]);
  await field("lot","18");
  expect(territoryPayload({...plot,lot:"18",links:[link]})).toBeNull();
  expect(host.textContent).toContain("La parcelle ou la source a changé");
  await act(async()=>find("linked").querySelector("button").click());
  expect(find("linked")).toBeNull();
});

test("a zone grid requires an independent note check and only offers the matching row",async()=>{
  const plot={city:"Marrakech",usage:"R+2",zone:"B2",phase:"B",lot:"42",reference:"Dessin",note:"Note"};
  for(const [key,value] of Object.entries(plot)) await field(key,value);
  const doc=result(1);
  const row={target:"coverage",zone:"B2",column:2,unit:"%",line:5,header_line:3,header:"Zone | Emprise maximale (%)",
    nearby_article:"Article 12",value:"85",warnings:[],excerpt:"B2 | 85",local:{targets:["coverage"],proof:"cell",unit:"%"}};
  doc.data.pages[0].zone_rows=[{...row,zone:"B1",excerpt:"B1 | 20",value:"20"},row];
  api.post.mockResolvedValueOnce(doc);
  await click("read");
  expect(find("grid").textContent).not.toContain("B1 | 20");
  expect(find("grid").textContent).toContain("B2 | 85");
  expect(find("link")).toBeNull();
  const {parentElement}=find("zone-review");
  const plan={plan:"77",label:"Ouest",act:"2.26.155",city:"Marrakech",approved_on:"2026-03-24",url:"https://aum.docurbainonline.com/consultation.php?document=77"};
  api.get.mockResolvedValueOnce({data:{plans:[plan]}});
  await act(async()=>{parentElement.open=true;parentElement.dispatchEvent(new Event("toggle"));});
  await field("z-plan","77");
  expect(find("z-source").textContent).toContain(plan.act);
  const zoning={plan:"77",act:"2.26.155",approved_on:"2026-03-24",note_lot:"42",note_zone:"B1",note_date:"2026-06-10",checked_on:"2026-12-20"};
  for (const [key,value] of Object.entries(zoning)) await field("z-"+key,value);
  expect(find("z-confirm").disabled).toBe(true);
  await field("z-note_zone","B2");
  await click("z-confirm");
  await field("edition","Décret 2026");
  await field("readback","85");
  await click("checked");
  const z={...zoning,note_zone:"B2",confirmed:true};
  const linked={...row,plot,edition:"Décret 2026",article:"Article 12",fingerprint:doc.data.fingerprint,receipt:"signed",zoning:z,page:1};
  api.post.mockResolvedValueOnce({data:linked});
  await click("link");
  expect(api.post.mock.calls[1][1]).toMatchObject({zoning:z,proof:"cell",readback:"85",target:"coverage"});
  expect(find("linked").textContent).toContain("B2 | 85");
  expect(territoryPayload({...plot,links:[linked],zoning:z}).territory.zoning).toEqual(z);
  await field("z-note_date","2026-06-11");
  expect(host.textContent).toContain("La parcelle ou la source a changé");
  expect(territoryPayload({...plot,links:[linked]})).toBeNull();
});

test("a page with a cross-reference displays the caveat without allowing automatic linking",async()=>{
  const doc=result(1);
  doc.data.pages[0].link_cautions=["Renvoi vers un autre article."];
  api.post.mockResolvedValueOnce(doc);
  await click("read");
  expect(find("caution").textContent).toContain("autre article");
  expect(find("link")).toBeNull();
});

test("finished-floor offset in mm preserves the difference between unknown and measured zero",()=>{
  expect(territoryPayload({groundRise:""})).toEqual({});
  for (const v of ["0","90","5000"])
    expect(territoryPayload({groundRise:v})).toEqual({territory:{ground_rise_mm:Number(v)}});
  for (const v of ["-1","80.2","5001","38 mm"]) expect(territoryPayload({groundRise:v})).toBeNull();
});

test("Clear height is optional, zero finish is explicit and invalid units do not pass",()=>{
  expect(territoryPayload({slab_mm:"200",finish_mm:"0",min_clear_mm:"2350"}))
    .toEqual({territory:{slab_mm:200,finish_mm:0,min_clear_mm:2350}});
  for (const d of [{slab_mm:"179"},{min_clear_mm:"2.40"},{finish_mm:"-2"}]) {
    expect(territoryPayload(d)).toBeNull();
  }
});
