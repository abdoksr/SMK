import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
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
const analysis = {studio:true,rooms,envelope,constraints:["Entrée au nord"],notes:[],instructions:[]};
const line = [[100,300],[200,400]];
const polygon = [[3000,3500],[5000,3500],[5000,5000],[3000,5000]];
const plan = {kind:"studio",width:7,depth:5,envelope,area:29.95,requested_area:30,
  entrance:900,door:800,south_window:2400,
  cells:rooms.map((r,i)=>({...r,number:i+1,requested:r.area,area:i===1?17.95:r.area,
    polygon,label:[1000+i*1500,3300]})),
  geometry:{walls:[polygon],partitions:[polygon],doors:[line],windows:[line],fixtures:[line],sanitary:[line],limits:[line]},
};
const form = {width:7,layout:"horizontal",grouped:true,rooms,text,lang:"fr",studio:true};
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
  delete URL.createObjectURL; delete URL.revokeObjectURL;
});

test("studio mode uses the extracted width, draws server geometry and requires consent before saving and exporting", async () => {
  await analyse();
  expect(find("design-studio").checked).toBe(true);
  expect(find("design-width")).toBeNull();
  expect(find("design-envelope").textContent).toContain("7 × 5 m");
  expect(find("design-envelope").textContent).toContain("800 mm");
  expect(find("design-total").textContent).toContain("4 pièces · 30 m²");
  expect(find("room-name-3").value).toBe("Salle d'eau avec WC");
  expect(find("studio-svg")).toBeNull();
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",form);
  const svg = find("studio-svg");
  expect(svg.querySelector("g").getAttribute("transform")).toContain("5000) scale(1 -1)");
  expect(svg.querySelector('[data-layer="walls"] polygon').getAttribute("points")).toBe("3000,3500 5000,3500 5000,5000 3000,5000");
  for (const layer of ["doors","windows","fixtures","sanitary","limits"])
    expect(svg.querySelector('[data-layer="'+layer+'"] polyline').getAttribute("points")).toBe("100,300 200,400");
  expect(svg.querySelectorAll("circle")).toHaveLength(4);
  expect(find("design-plan").querySelector("table").textContent).toContain("17,95");
  expect(find("studio-accept").checked).toBe(false);
  for (const id of ["design-pdf","design-dxf","design-save"]) await click(id);
  expect(api.post).toHaveBeenCalledTimes(2);
  await click("studio-accept");
  api.post.mockResolvedValueOnce({data:{id:"a"}});
  await click("design-save");
  const approved = {...form,accepted_area:29.95};
  expect(api.post).toHaveBeenLastCalledWith(base+"/save",approved);
  for (const fmt of ["pdf","dxf"]) {
    const response = new Blob();
    response.text = async () => JSON.stringify({detail:"Vérifiez la surface."});
    api.post.mockRejectedValueOnce({response:{status:422,data:response}});
    await click("design-"+fmt);
    expect(api.post).toHaveBeenLastCalledWith(base+"/export/"+fmt,approved,{responseType:"blob"});
    expect(host.querySelector('[role="alert"]').textContent).toBe("Vérifiez la surface.");
  }
  await setField("room-area-1","17.95");
  expect(find("design-plan")).toBeNull();
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  expect(find("studio-accept").checked).toBe(false);
  expect(api.post.mock.calls.at(-1)[1]).not.toHaveProperty("accepted_area");
  await setField("design-text","Nouveau studio");
  expect(find("design-draw").disabled).toBe(true);
  expect(find("design-envelope")).toBeNull();
});

test("English sketch with unchanged area requires no consent and sends no approval field",async () => {
  await analyse("en");
  api.post.mockResolvedValueOnce({data:{...plan,requested_area:29.95}});
  await click("design-draw");
  expect(find("studio-accept")).toBeNull();
  expect(find("design-plan").textContent).toContain("29.95 m² net");
  expect(find("design-plan").textContent).toContain("sliding bathroom door");
  api.post.mockResolvedValueOnce({data:{id:"a"}});
  await click("design-save");
  expect(api.post).toHaveBeenLastCalledWith(base+"/save",{...form,lang:"en"});
});

test("422 retains all inputs. No silent switch to a diagram when a studio was requested",async () => {
  await analyse();
  api.post.mockRejectedValueOnce({response:{status:422,data:{detail:"Épaisseur de cloison incompatible."}}});
  await click("design-draw");
  expect(host.querySelector('[role="alert"]').textContent).toBe("Épaisseur de cloison incompatible.");
  expect(find("room-area-1").value).toBe("18");
  api.post.mockResolvedValueOnce({data:diagram});
  await click("design-draw");
  expect(find("design-plan")).toBeNull();
  await click("design-studio");
  expect(find("design-width").value).toBe("7");
  expect(find("design-scope").textContent).toContain("ne sont pas appliquées");
  api.post.mockResolvedValueOnce({data:diagram});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",{...form,studio:false});
  expect(find("design-plan").textContent).toContain("Étude de surfaces");
  await setField("design-width","9");
  await click("design-studio");
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",form);
});

test("history strips old consent and can still display pre-studio diagrams",async () => {
  const items = ["studio","old"].map(id=>({id,created:"2026-12-24",count:4,area:29.95}));
  api.get.mockResolvedValueOnce({data:{items}});
  await mount();
  for (let i=0;i<20&&!find("design-history");i++)
    await act(async () => { await new Promise(r=>setTimeout(r,10)); });
  api.get.mockResolvedValueOnce({data:{study:{...form,accepted_area:29.95},plan}});
  await setField("design-history","studio");
  expect(find("design-envelope")).toBeTruthy();
  expect(find("studio-accept").checked).toBe(false);
  api.post.mockResolvedValueOnce({data:plan});
  await click("design-draw");
  expect(api.post).toHaveBeenLastCalledWith(base+"/preview",form);
  const old = {text:"Salon",rooms:[rooms[1]],width:7,layout:"horizontal",grouped:false,lang:"fr"};
  api.get.mockResolvedValueOnce({data:{study:old,plan:diagram}});
  await setField("design-history","old");
  expect(find("design-studio")).toBeNull();
  expect(find("design-width").value).toBe("7");
  expect(find("studio-accept")).toBeNull();
  expect(find("design-plan").textContent).toContain("Étude de surfaces");
});

test("a studio keeps area consent across style changes and only exposes PNG for detailed sheets",async()=>{
  URL.createObjectURL=jest.fn(()=>"blob:studio");
  URL.revokeObjectURL=jest.fn();
  await analyse();
  const sheets={presentation:"<svg><text>Studio</text></svg>",technique:"<svg><text>Cotes</text></svg>"};
  api.post.mockResolvedValueOnce({data:{...plan,workspace:{sheets}}});
  await click("design-draw");
  expect(find("design-sheet-preview").querySelector("img").alt).toBe("Présentation");
  await click("design-png");
  expect(api.post).toHaveBeenCalledTimes(2);
  await click("studio-accept");
  await click("design-sheet-technique");
  api.post.mockRejectedValueOnce({response:{status:503}});
  await click("design-png");
  expect(api.post).toHaveBeenLastCalledWith(base+"/export/png?sheet_style=technique",
    {...form,accepted_area:29.95},{responseType:"blob"});
  await click("design-sheet-classic");
  expect(find("design-png")).toBeNull();
  expect(find("studio-svg")).toBeTruthy();
  expect(find("studio-accept").checked).toBe(true);
});
