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
