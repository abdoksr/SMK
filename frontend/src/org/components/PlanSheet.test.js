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

let host, root, client;
const path = "/projects/project/design/guide/sheet/";
const find = id=>host.querySelector('[data-testid="'+id+'"]');
const click = id=>act(async()=>find(id).click());
const file = new File(["%PDF-1.7"],"source.pdf",{type:"application/pdf"});
const pdf = new Blob(["%PDF-1.7"],{type:"application/pdf"});
const report = {ready:true,scale:100,scale_source:"dimensions",dimensions:4,
  issues:[{severity:"warning",message:"Ouvrants à relire."}],
  views:[{kind:"plan",label:"RDC",width_m:8,depth_m:10,dimensions:4,walls:6,doors:1,windows:0}]};
async function mount(lang="fr") {
  localStorage.setItem("smk_lang",lang);
  await act(async()=>root.render(
    <QueryClientProvider client={client}><LangProvider><DesignStudy id="project"/></LangProvider></QueryClientProvider>
  ));
  await click("design-mode-sheet");
}
const upload = next=>act(async()=>{
  const input = find("sheet-file");
  Object.defineProperty(input,"files",{value:[next],configurable:true});
  input.dispatchEvent(new Event("change",{bubbles:true}));
});
const scale = value=>act(async()=>{
  const input = find("sheet-scale");
  input.value=value;
  input.dispatchEvent(new Event("change",{bubbles:true}));
});
beforeEach(()=>{
  jest.resetAllMocks();
  api.get.mockResolvedValue({data:{items:[]}});
  client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});
afterEach(async()=>{
  await act(async()=>root.unmount());
  client.clear();host.remove();localStorage.clear();
});

test("dimensioning uses the same source file and reviewed scale only after confirmation",async()=>{
  await mount();
  expect(find("design-mode-sheet").textContent).toBe("Coter un plan PDF");
  expect(find("sheet-review").disabled).toBe(true);
  await upload(file);
  expect(api.post).not.toHaveBeenCalled();
  api.post.mockResolvedValueOnce({data:{...report,dimensions:5,views:[...report.views,
    {kind:"facade",label:"Façade",width_m:8,depth_m:9,dimensions:1,walls:0,doors:0,windows:0}]}})
    .mockResolvedValueOnce({data:pdf});
  await click("sheet-review");
  expect(api.post).toHaveBeenCalledWith(path+"review",file,expect.objectContaining({
    headers:{"Content-Type":"application/pdf"},params:{scale:"auto"},responseType:"json"}));
  for (const text of ["1/100","cotes imprimées","RDC","8,00 × 10,00 m","Fenêtres 0","Ouvrants à relire."]) {
    expect(find("sheet-report").textContent).toContain(text);
  }
  const labels = Array.from(find("sheet-report").querySelectorAll("p"),node=>node.textContent);
  expect(labels).toEqual(expect.arrayContaining(["1 cote","4 cotes"]));
  expect(find("sheet-report").textContent).toContain("deux distances connues par vue");
  expect(find("sheet-pdf").disabled).toBe(true);
  await click("sheet-pdf");
  expect(api.post).toHaveBeenCalledTimes(1);
  await click("sheet-confirm");
  await click("sheet-pdf");
  expect(api.post).toHaveBeenLastCalledWith(path+"pdf",file,expect.objectContaining({
    params:{scale:100,confirmed:true},responseType:"blob"}));
  expect(api.post.mock.calls[1][1]).toBe(file);
  expect(downloadLocal).toHaveBeenCalledWith(pdf,"SMK-Planche-cotee.pdf");
});

test("manual scale, replacement and leaving the tab invalidate prior checks",async()=>{
  await mount("en");
  await upload(file);
  api.post.mockResolvedValueOnce({data:report})
    .mockResolvedValueOnce({data:{...report,scale:200,scale_source:"manual"}});
  await click("sheet-review");
  await click("sheet-confirm");
  await scale("200");
  expect(find("sheet-report")).toBeNull();
  await click("sheet-review");
  expect(api.post.mock.calls[1][2].params).toEqual({scale:"200"});
  expect(find("sheet-report").textContent).toContain("1/200 · manual input");
  expect(find("sheet-confirm").checked).toBe(false);
  await upload(new File(["%PDF-1.7"],"other.pdf",{type:"application/pdf"}));
  expect(find("sheet-report")).toBeNull();
  expect(find("sheet-scale").value).toBe("auto");
  await click("design-mode-study");
  await click("design-mode-sheet");
  expect(find("sheet-review").disabled).toBe(true);
  expect(host.textContent).not.toContain("other.pdf");
});

test("a blocked report can only provide the review checklist",async()=>{
  await mount();
  await upload(file);
  api.post.mockResolvedValueOnce({data:{ready:false,scale:null,scale_source:"unknown",
    issues:[{severity:"error",message:"Source scannée."}],views:[],dimensions:0}}).mockResolvedValueOnce({data:pdf});
  await click("sheet-review");
  expect(find("sheet-report").textContent).toContain("Source scannée.");
  expect(find("sheet-confirm")).toBeNull();
  expect(find("sheet-pdf")).toBeNull();
  await click("sheet-checklist");
  expect(api.post).toHaveBeenLastCalledWith(path+"checklist",file,expect.objectContaining({
    params:{scale:"auto"},responseType:"blob"}));
  expect(downloadLocal).toHaveBeenCalledWith(pdf,"SMK-Fiche-controle.pdf");
});

test("a different scale or blocking issue stops the dimensioned export even if marked ready",async()=>{
  await mount();
  await upload(file);
  await scale("125");
  api.post.mockResolvedValueOnce({data:report}).mockResolvedValueOnce({data:{
    ...report,scale:125,issues:[{severity:"error",message:"Échelles mixtes."}]}});
  await click("sheet-review");
  expect(find("sheet-report").textContent).toContain("diffère de votre sélection");
  expect(find("sheet-confirm")).toBeNull();
  await click("sheet-review");
  expect(find("sheet-report").textContent).toContain("Échelles mixtes.");
  expect(find("sheet-pdf")).toBeNull();
  expect(downloadLocal).not.toHaveBeenCalled();
});

test("an empty, non-PDF, or oversized file stays local",async()=>{
  await mount();
  for (const next of [new File([],"empty.pdf"),new File(["text"],"file.pdf",{type:"text/plain"}),
    new File(["text"],"file.txt"),new File([new Uint8Array(8*1024*1024+1)],"large.pdf")]) {
    await upload(next);
    expect(find("sheet-review").disabled).toBe(true);
    expect(find("sheet-panel").textContent).toContain("8 Mio maximum.");
  }
  expect(api.post).not.toHaveBeenCalled();
});

test("server messages allow retry, incomplete reports and invalid downloads fail closed",async()=>{
  await mount();
  await upload(file);
  api.post.mockRejectedValueOnce({response:{data:{detail:"PDF protégé."}}})
    .mockResolvedValueOnce({data:{...report,scale:null}}).mockResolvedValueOnce({data:report})
    .mockResolvedValueOnce({data:new Blob(["error"],{type:"text/html"})});
  await click("sheet-review");
  expect(find("sheet-panel").textContent).toContain("PDF protégé.");
  await click("sheet-review");
  expect(find("sheet-panel").textContent).toContain("Analyse incomplète");
  expect(find("sheet-confirm")).toBeNull();
  await click("sheet-review");
  await click("sheet-confirm");
  await click("sheet-pdf");
  expect(find("sheet-panel").textContent).toContain("n’a pas pu être produit");
  expect(downloadLocal).not.toHaveBeenCalled();
  await click("sheet-remove");
  expect(find("sheet-report")).toBeNull();
  expect(find("sheet-review").disabled).toBe(true);
});
