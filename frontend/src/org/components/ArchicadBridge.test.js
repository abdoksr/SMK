import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useAuth } from "@/org/context/AuthContext";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import ArchicadBridge, { validReport } from "./ArchicadBridge";
import ArchicadTest from "./ArchicadTest";
import { compareCounts } from "./ArchicadQuantities";
import { checkDrawing, inspectDrawing, measuredMm, scaleCheck } from "./ArchicadDxf";

jest.mock("@/org/context/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn() },
}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const report = {
  format: "smk.archicad.1", created_at: "2026-12-24T10:57:01Z", version: 28, build: 3000,
  counts: { Wall: 4, Slab: 1, Roof: 1, Beam: 2, Door: 1, Window: 3, Column: 0, Zone: 2 },
  area_m2: 0, measured_zones: 1,
};
let root, qc, host;
const find = name => host.querySelector('[data-testid="archicad-' + name + '"]');
const tick = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 18)); });

async function mount(role, plan) {
  useAuth.mockReturnValue({ user: { role } });
  await act(async () => root.render(
    <QueryClientProvider client={qc}><LangProvider><ArchicadBridge id="p" plan={plan} /></LangProvider></QueryClientProvider>
  ));
}

async function choose(data) {
  await act(async () => {
    const file = { name: "private.json", size: 300, text: async () => JSON.stringify(data) };
    Object.defineProperty(find("file"), "files", { value: [file], configurable: true });
    find("file").dispatchEvent(new Event("change", { bubbles: true }));
  });
}

beforeEach(() => {
  jest.resetAllMocks();
  api.get.mockResolvedValue({ data: { items: [] } });
  api.post.mockResolvedValue({ data: { created: true } });
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
});

test("partial, unavailable and invalid area values are distinct", () => {
  expect(validReport(report)).toBe(true);
  expect(validReport({ ...report, measured_zones: 0, area_m2: null })).toBe(true);
  for (const err of [null, "text", {}, { ...report, created_at: "2026-02-31T01:00:00Z" },
    { ...report, measured_zones: 0 }, { ...report, area_m2: Infinity },
    { ...report, counts: { ...report.counts, Zone: false } }, { ...report, measured_zones: 3 }]) {
    expect(validReport(err)).toBe(false);
  }
});

test("a collaborator cannot fetch or see the project inventory", async () => {
  await mount("collaborator");
  expect(find("open")).toBeNull();
  expect(api.get).not.toHaveBeenCalled();
});

test("invalid file stays local, valid report requires confirmation, failed import can retry", async () => {
  await mount("direction");
  await act(async () => find("open").click());
  for (let i = 0; i < 30 && !find("file"); i++) await tick();
  await choose({ ...report, client: "sensitive" });
  expect(find("error")).toBeTruthy();
  expect(find("preview")).toBeNull();
  await choose(report);
  expect(find("preview").textContent).toContain("1/2");
  expect(api.post).not.toHaveBeenCalled();
  api.post.mockRejectedValueOnce(new Error("temporary"));
  await act(async () => find("attach").click());
  expect(find("error")).toBeTruthy();
  expect(find("preview")).toBeTruthy();
  await act(async () => find("attach").click());
  expect(api.post).toHaveBeenLastCalledWith("/projects/p/archicad", report);
  expect(find("preview")).toBeNull();
  expect(find("status")).toBeTruthy();
});

const wall = [[0,0],[7000,0],[7000,200],[0,200]];
const partition = [[2500,200],[2600,200],[2600,4800],[2500,4800]];
const surface = [[200,200],[2500,200],[2500,4800],[200,4800]];
const drawn = {
  kind:"architecture", width:7, depth:5, geometry:{ walls:[wall], partitions:[partition] },
  id:"1245", cells:[{polygon:surface}],
};
const entity = (layer,pts) => [0,"LWPOLYLINE",8,layer,70,1,90,pts.length,...pts.flatMap(([x,y]) => [10,x,20,y])];
const sample = [0,"SECTION",2,"HEADER",9,"$INSUNITS",70,4,0,"ENDSEC",0,"SECTION",2,"ENTITIES",
  ...entity("SMK-MURS",wall),...entity("SMK-CLOISONS",partition),...entity("SMK-SURFACES",surface),
  0,"ENDSEC",0,"EOF"].join("\n");

test("local DXF reader requires millimetres, closure and exact model contours", () => {
  expect(checkDrawing(sample,drawn)).toBe("ok");
  expect(checkDrawing(sample.replace(/\n/g,"\r\n"),drawn)).toBe("ok");
  expect(checkDrawing(sample.replace("70\n4","70\n6"),drawn)).toBe("units");
  expect(checkDrawing(sample.replace("LWPOLYLINE","LINE"),drawn)).toBe("invalid");
  expect(checkDrawing(sample.replace("70\n1","70\n0"),drawn)).toBe("invalid");
  expect(checkDrawing(sample.replace("7000","7001"),drawn)).toBe("mismatch");
  expect(checkDrawing(sample.replace("ENTITIES","BLOCKS"),drawn)).toBe("mismatch");
  expect(checkDrawing(sample.replace("EOF",""),drawn)).toBe("invalid");
  expect(checkDrawing(sample.replace("7000","NaN"),drawn)).toBe("invalid");
  expect(checkDrawing(sample,{ ...drawn,cells:[{polygon:partition}] })).toBe("mismatch");
});

test("millimetres are never implicitly multiplied, swapped or rounded", () => {
  expect(scaleCheck([7000,5000],["7 000,0","5 000"])).toBe("ok");
  expect(scaleCheck([7000,5000],["7","5"])).toBe("mismatch");
  expect(scaleCheck([7000,5000],["5000","7000"])).toBe("mismatch");
  expect(scaleCheck([7000,5000],["7000.1","5000"])).toBe("mismatch");
  expect(scaleCheck([7000,5000],["","5000"])).toBe("pending");
  for (const v of ["7mm","0","-3","00 2","5e3","x","7.000,0"]) expect(measuredMm(v)).toBeNull();
});

async function input(which,value) {
  await act(async () => {
    const el = find(which);
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el,value);
    el.dispatchEvent(new Event("input",{bubbles:true}));
  });
}

async function selectDrawing(text) {
  await act(async () => {
    Object.defineProperty(find("dxf"), "files", { configurable:true, value:[
      {name:"local.dxf",size:text.length,text:async () => text},
    ] });
    find("dxf").dispatchEvent(new Event("change",{bubbles:true}));
  });
}

test("workstation check stays local and cannot follow a different sketch", async () => {
  await mount("direction",drawn);
  await act(async () => find("open").click());
  for (let i=0;i<30&&!find("test");i++) await tick();
  await act(async () => find("test").click());
  await selectDrawing(sample.replace("7000","4000"));
  expect(find("dxf-result").dataset.state).toBe("mismatch");
  expect(find("width")).toBeNull();
  await selectDrawing(sample);
  expect(find("dxf-result").dataset.state).toBe("ok");
  await input("width","7");
  await input("depth","5000");
  expect(find("scale").dataset.state).toBe("mismatch");
  expect(find("receipt")).toBeNull();
  await input("width","7000");
  expect(find("scale").dataset.state).toBe("ok");
  for (const name of ["layers","annotations","openings"]) await act(async () => find("review-"+name).click());
  expect(find("receipt").disabled).toBe(true);
  await input("version","28");
  expect(find("receipt").disabled).toBe(false);
  await input("depth","4000");
  expect(find("receipt")).toBeNull();
  await input("depth","5000");
  expect(find("receipt").disabled).toBe(true);
  await mount("direction",{...drawn,id:"2456"});
  expect(find("dxf-result").dataset.state).toBe("pending");
  expect(find("receipt")).toBeNull();
  await mount("direction",{...drawn,issues:[{severity:"critical"}]});
  expect(find("test")).toBeNull();
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(api.post).not.toHaveBeenCalled();
});

test("AutoCAD workstation declarations never inherit Archicad measurements or certify an import", async () => {
  await mount("direction",drawn);
  await act(async()=>find("open").click());
  for(let i=0;i<30&&!find("test");i++) await tick();
  await act(async()=>find("test").click());
  await selectDrawing(sample);
  await input("width","7000");
  await input("depth","5000");
  await input("version","28");
  for (const name of ["layers","annotations","openings"]) await act(async()=>find("review-"+name).click());
  expect(find("receipt").disabled).toBe(false);
  const software = host.querySelector('[data-testid="cad-software"]');
  await act(async()=>{
    software.value="AutoCAD";
    software.dispatchEvent(new Event("change",{bubbles:true}));
  });
  expect(find("width").value).toBe("");
  expect(find("version").value).toBe("");
  expect(find("receipt")).toBeNull();
  expect(find("dxf-result").dataset.state).toBe("ok");
  await input("width","7000");
  await input("depth","5000");
  expect(find("review-layers").checked).toBe(false);
  await input("version","28");
  for(const k of ["layers","openings","annotations"]) await act(async()=>find("review-"+k).click());
  expect(find("receipt").disabled).toBe(true);
  await input("version","2026");
  expect(find("receipt").disabled).toBe(false);
  expect(api.post).not.toHaveBeenCalled();
});


test("a returned DXF may start at a different corner or reverse winding without losing the strict original test",()=>{
  const flipped=sample.replace(entity("SMK-MURS",wall).join("\n"),
    entity("SMK-MURS",[wall[1],wall[0],wall[3],wall[2]]).join("\n"));
  expect(checkDrawing(flipped,drawn)).toBe("mismatch");
  expect(checkDrawing(flipped,drawn,true)).toBe("ok");
  expect(checkDrawing(flipped.replace("7000","7001"),drawn,true)).toBe("mismatch");
  expect(checkDrawing(flipped.replace("70\n4","70\n6"),drawn,true)).toBe("units");
  expect(checkDrawing(flipped.replace("LWPOLYLINE","LWPOLYLINE\n38\n20"),drawn,true)).toBe("invalid");
});

const door=[[1000,200],[1000,1000],[1800,200]];
const windowLine=[[500,50],[2400,50]];
const enhanced={
  ...drawn, cells:[{name:"Séjour",polygon:surface}],
  geometry:{...drawn.geometry,doors:[door], windows:[windowLine], limits:[], court:[]},
};
function richDrawing(fn=([x,y])=>[x,y]) {
  const line=windowLine.map(fn);
  return [0,"SECTION",2,"HEADER",9,"$INSUNITS",70,4,0,"ENDSEC",0,"SECTION",2,"ENTITIES",
    ...entity("SMK-MURS",wall.map(fn)),...entity("SMK-CLOISONS",partition.map(fn)),...entity("SMK-SURFACES",surface.map(fn)),
    0,"LWPOLYLINE",8,"SMK-PORTES",70,0,90,door.length,...door.map(fn).flatMap(([x,y])=>[10,x,20,y]),
    0,"LINE",8,"SMK-FENETRES",10,line[0][0],20,line[0][1],11,line[1][0],21,line[1][1],
    0,"ENDSEC",0,"EOF"].join("\n");
}

test("opening geometry is checked even when the wall mask is unchanged",()=>{
  const raw=richDrawing();
  expect(inspectDrawing(raw,enhanced).status).toBe("ok");
  for (const [find,replace] of [["1800","1802"],["2400","2350"],["SMK-FENETRES","REMOVED"],
    ["SMK-PORTES","OTHER"],["SMK-PORTES\n70\n0","SMK-PORTES\n70\n1"]]) {
    const text=raw.replace(find,replace);
    expect(checkDrawing(text,enhanced)).not.toBe("ok");
    expect(checkDrawing(text,enhanced,true)).not.toBe("ok");
  }
  expect(checkDrawing(raw.replace("SMK-FENETRES","SMK-FENETRES\n31\n200"),enhanced,true)).toBe("invalid");
  expect(checkDrawing(raw.replace("SMK-PORTES","SMK-PORTES\n42\n1"),enhanced,true)).toBe("invalid");
});

test("recognise frame changes only when the same rigid transform explains every layer",()=>{
  for (const [fn,degrees] of [ [([x,y])=>[x+20,y+10],0], [([x,y])=>[-y+20,x+10],90],
    [([x,y])=>[-x+20,-y+10],180], [([x,y])=>[y+20,-x+10],270] ]) {
    const report=inspectDrawing(richDrawing(fn),enhanced,true);
    expect(report.motion).toEqual({degrees,dx:20,dy:10});
    expect(report.status).toBe("mismatch");
  }
  const mirror=inspectDrawing(richDrawing(([x,y])=>[7000-x,y]),enhanced,true);
  expect(mirror.motion).toBeNull();
  expect(mirror.status).toBe("mismatch");
  expect(inspectDrawing(richDrawing(([x,y])=>[x+20,y+10]).replace("2420","2421"),enhanced,true).motion).toBeNull();
});

test("room displacement still identifies the missing reference by name when areas agree",()=>{
  const moved=surface.map(([x,y])=>[x+2,y]);
  const report=inspectDrawing(richDrawing().replace(entity("SMK-SURFACES",surface).join("\n"),
    entity("SMK-SURFACES",moved).join("\n")),enhanced,true);
  const row=report.rows.find(r=>r.key==="surfaces");
  expect(row.area).toBeCloseTo(row.returnedArea);
  expect(row.ok).toBe(false);
  expect(row.missing).toEqual(["Séjour"]);
});

const floors=["RDC","R+1"].map((label,i)=>({label,cad:{...enhanced,id:"floor"+i,
  quantities:{Door:2,Window:1,Zone:1,area_m2:10.58}}}));
test("compare building quantities with measured native zones only when complete",()=>{
  const complete={...report,measured_zones:2,area_m2:21.16};
  expect(compareCounts(floors,complete).map(r=>r.delta)).toEqual([-3,1,0,0]);
  expect(compareCounts(floors,report)[3].delta).toBeNull();
  expect(compareCounts(floors,{...complete,counts:{...report.counts,Zone:3}})[3].delta).toBeNull();
  expect(compareCounts([{},...floors],complete)).toBeNull();
  expect(compareCounts(floors,{...complete,project:"private"})).toBeNull();
});

test("local BIM review needs explicit scope and resets after changing options",async()=>{
  const show=async (role,options)=>{
    useAuth.mockReturnValue({user:{role}});
    await act(async()=>root.render(<ArchicadTest plan={options[0].cad} floors={options} fr/>));
  };
  await show("collaborator",floors);
  expect(find("native")).toBeNull();
  await show("direction",floors);
  await act(async()=>{
    const picker=find("native-file");
    Object.defineProperty(picker,"files",{value:[{name:"local.json",size:620,text:async()=>JSON.stringify(report)}]});
    picker.dispatchEvent(new Event("change",{bubbles:true}));
  });
  expect(find("native-counts")).toBeNull();
  await act(async()=>find("native-scope").click());
  expect(find("native-counts")).toBeTruthy();
  expect(find("partial")).toBeTruthy();
  await show("direction",floors.slice(1));
  expect(find("native-counts")).toBeNull();
  expect(find("native-scope")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
  expect(api.get).not.toHaveBeenCalled();
});

test("a wrong return prevents a receipt and the recheck cannot inherit confirmations",async()=>{
  useAuth.mockReturnValue({user:{role:"direction"}});
  await act(async()=>root.render(<ArchicadTest plan={enhanced} fr/>));
  await selectDrawing(richDrawing());
  await input("width","7000"); await input("depth","5000"); await input("version","28");
  const review=async()=>{for (const k of ["layers","openings","annotations"]) await act(async()=>find("review-"+k).click());};
  const inspect=async text=>act(async()=>{
    const picker=find("return");
    Object.defineProperty(picker,"files",{configurable:true,value:[{name:"test.dxf",size:text.length,text:async()=>text}]});
    picker.dispatchEvent(new Event("change",{bubbles:true}));
  });
  await inspect(richDrawing().replace("1800","1802"));
  await review();
  expect(find("receipt").disabled).toBe(true);
  await inspect(richDrawing());
  expect(find("receipt").disabled).toBe(true);
  await review();
  expect(find("receipt").disabled).toBe(false);
});

const lineCodes=(a,b,layer="SMK-FENETRES")=>[0,"LINE",8,layer,10,a[0],20,a[1],11,b[0],21,b[1]].join("\n");
const replacedWindow=segments=>richDrawing().replace(lineCodes(...windowLine),
  segments.map(([a,b])=>lineCodes(a,b)).join("\n"));

test("return accepts exact splits only, and rejects missing, shifted or duplicated ink",()=>{
  const [a,b]=windowLine, c=[1680,50], d=[1679.999,50], off=[1680,50.001];
  const split=replacedWindow([[b,c],[a,c]]);
  expect(checkDrawing(split,enhanced)).toBe("mismatch");
  const result=inspectDrawing(split,enhanced,true);
  expect(result.status).toBe("ok");
  expect(result.rows.find(r=>r.key==="windows")).toMatchObject({split:true,expected:1,actual:2});
  for (const segments of [
    [[a,c],[d,b]], [[a,d],[c,b]], [[a,off],[off,b]], [[a,c],[c,b],[a,c]], [[a,c],[c,c],[c,b]],
  ]) expect(checkDrawing(replacedWindow(segments),enhanced,true)).not.toBe("ok");
  const cut=richDrawing().replace([0,"LWPOLYLINE",8,"SMK-PORTES",70,0,90,door.length,
    ...door.flatMap(([x,y])=>[10,x,20,y])].join("\n"),
    [lineCodes(door[1],door[0],"SMK-PORTES"),lineCodes(door[1],door[2],"SMK-PORTES")].join("\n"));
  expect(checkDrawing(cut,enhanced,true)).toBe("ok");
  expect(checkDrawing(cut.replace("1800","1801"),enhanced,true)).toBe("mismatch");
});

test("a split contour may keep collinear vertices but must remain a single closed polyline",()=>{
  const extra=entity("SMK-SURFACES",[surface[0],[1000,200],...surface.slice(1)]).join("\n");
  const split=sample.replace(entity("SMK-SURFACES",surface).join("\n"),extra);
  expect(checkDrawing(split,drawn)).toBe("mismatch");
  expect(checkDrawing(split,drawn,true)).toBe("ok");
  expect(checkDrawing(split.replace("1000\n20\n200","1000\n20\n200.001"),drawn,true)).toBe("mismatch");
  expect(checkDrawing(split.replace("SMK-SURFACES\n70\n1","SMK-SURFACES\n70\n0"),drawn,true)).toBe("invalid");
  const edges=surface.map((p,i)=>lineCodes(p,surface[(i+1)%4],"SMK-SURFACES")).join("\n");
  expect(checkDrawing(split.replace(extra,edges),drawn,true)).toBe("invalid");
});

const annotated=richDrawing().replace("0\nENDSEC\n0\nEOF",
  [0,"TEXT",8,"SMK-TEXTES",10,300,20,345,1,"Séjour",0,"ENDSEC",0,"EOF"].join("\n"));
test("compare DXF accents, text position, layer and multiplicity without losing the geometry diagnosis",()=>{
  const original=inspectDrawing(annotated,enhanced);
  expect(original.labels).toHaveLength(1);
  expect(inspectDrawing(annotated.normalize("NFD"),enhanced,true,original).labelCheck).toBe(true);
  for (const raw of [annotated.replace("Séjour","Sejour"),annotated.replace("345","346"),
    annotated.replace("SMK-TEXTES","OTHER"),richDrawing()]) {
    const result=inspectDrawing(raw,enhanced,true,original);
    expect(result.status).toBe("annotations");
    expect(result.rows.every(r=>r.ok)).toBe(true);
  }
  expect(inspectDrawing(annotated.replace("7000","7001").replace("Séjour","Room"),enhanced,true,original).status)
    .toBe("mismatch");
});

test("a duplicate, changed label, or unconfirmed translator cannot document a distinct return", async()=>{
  const descriptor=Object.getOwnPropertyDescriptor(globalThis,"crypto");
  // Use the Node implementation in this DOM-only test. In the browser the
  // fingerprint is computed by Web Crypto over the actual local file bytes.
  Object.defineProperty(globalThis,"crypto",{value:require("crypto").webcrypto,configurable:true});
  try {
    const load=async(picker,raw)=>act(async()=>{
      const pickerNode=find(picker);
      const file={name:picker+".dxf",size:raw.length,text:async()=>raw,arrayBuffer:async()=>Buffer.from(raw)};
      Object.defineProperty(pickerNode,"files",{configurable:true,value:[file]});
      pickerNode.dispatchEvent(new Event("change",{bubbles:true}));
    });
    const ready=async(picker)=>{
      for(let i=0;i<30 && find(picker).dataset.state==="reading";i++) await tick();
    };
    const review=async()=>{for (const k of ["layers","openings","annotations"]) await act(async()=>find("review-"+k).click());};
    useAuth.mockReturnValue({user:{role:"direction"}});
    await act(async()=>root.render(<ArchicadTest plan={{...enhanced,id:"0000000000000001"}} fr/>));
    await load("dxf",annotated); await ready("dxf-result");
    await input("width","7000"); await input("depth","5000"); await input("version","28");
    await load("return",annotated.replace(/\n/g,"\r\n")); await ready("return-result");
    expect(find("return-result").dataset.state).toBe("duplicate");
    await review();
    expect(find("record").dataset.state).toBe("manual");
    await load("return",annotated.replace("Séjour","Sejour")); await ready("return-result");
    expect(find("return-result").dataset.state).toBe("annotations");
    await review();
    expect(find("receipt").disabled).toBe(true);
    const [a,b]=windowLine, c=[1680,50];
    await load("return",annotated.replace(lineCodes(a,b),[lineCodes(a,c),lineCodes(c,b)].join("\n")));
    await ready("return-result"); await review();
    expect(find("record").dataset.state).toBe("manual");
    await input("translator","DXF local");
    await act(async()=>find("confirm-return").click());
    expect(find("record").dataset.state).toBe("compared");
    await input("translator","Nouveau traducteur");
    expect(find("record").dataset.state).toBe("manual");
    expect(find("confirm-return").checked).toBe(false);
    expect(api.post).not.toHaveBeenCalled();
    expect(api.get).not.toHaveBeenCalled();
  } finally {
    if (descriptor) Object.defineProperty(globalThis,"crypto",descriptor);
    else delete globalThis.crypto;
  }
});

test("a duplicate or inconsistent storey cannot contribute to the whole-building BIM comparison",()=>{
  const levels=floors.map((f,i)=>({...f,cad:{...f.cad,level:{label:f.label,elevation_mm:i*3100}}}));
  const first=levels[0], second=levels[1];
  const different=(id,label,elevation_mm)=>({...second,cad:{...second.cad,id,level:{label,elevation_mm}}});
  expect(compareCounts(levels,report)).toBeTruthy();
  for (const invalid of [first, different(first.cad.id,"R+1",3100), different("2","RDC",3100),
    different("2","R+1",0), different("2","R+1",-3100),floors[1]]) {
    expect(compareCounts([first,invalid],report)).toBeNull();
  }
});

test("the workstation comparison catches a missing riser, rail or direction marker",()=>{
  const marker=[[200,320],[300,450],[100,450]];
  const rail=[[400,200],[500,200],[500,1300],[400,1300]];
  const tread=[[200,600],[400,600]];
  const stair={...drawn,geometry:{...drawn.geometry,stair_treads:[tread],
    stair_route:[[...marker,marker[0]]],stair_rails:[[...rail,rail[0]]]}};
  const marks=[lineCodes(...tread,"SMK-MARCHES"),entity("SMK-GARDE-CORPS",rail).join("\n"),
    entity("SMK-SENS-ESCALIER",marker).join("\n")];
  const text=sample.replace("ENTITIES",["ENTITIES",...marks].join("\n"));
  for (const roundTrip of [false,true]) {
    expect(checkDrawing(text,stair,roundTrip)).toBe("ok");
    for (const item of marks) {
      expect(checkDrawing(text.replace(item+"\n",""),stair,roundTrip)).toBe("mismatch");
    }
  }
});

const cotesPlan={...enhanced,dimension_anchors:[[0,0,7000,100],[1,100,4900,600]]};
const cote=(x,y,u,v,angle)=>[0,"DIMENSION",8,"SMK-COTES",70,32,3,"SMK-A",1,"<>",
  13,x,23,y,14,u,24,v,50,angle].join("\n");
const horizontal=cote(0,100,7000,100,0);
const vertical=cote(600,100,600,4900,90);
const dimensioned=(items=[horizontal,vertical])=>annotated
  .replace("0\nSECTION\n2\nENTITIES","0\nSECTION\n2\nTABLES\n0\nDIMSTYLE\n2\nSMK-A\n144\n1\n0\nENDSEC\n0\nSECTION\n2\nENTITIES")
  .replace("0\nENDSEC\n0\nEOF",[...items,0,"ENDSEC",0,"EOF"].join("\n"));

test("native dimensions match the model across CAD rewrites of order, axes, text placement and witness direction",()=>{
  const source=inspectDrawing(dimensioned(),cotesPlan);
  expect(source.status).toBe("ok");
  expect(source.dimensionCheck).toMatchObject({expected:2,matched:2,actual:2,ok:true});
  const returned=dimensioned([cote(600,4900,600,100,-90),cote(7000,100,0,100,180)])
    .replace("70\n32","70\n160").replace("1\n<>\n","");
  expect(inspectDrawing(returned,cotesPlan,true,source).status).toBe("ok");
  // An old sketch can still compare to the selected original.
  const legacy=inspectDrawing(dimensioned(),enhanced);
  expect(legacy.dimensionCheck.expected).toBeNull();
  expect(inspectDrawing(dimensioned([horizontal]),enhanced,true,legacy).status).toBe("dimensions");
  expect(inspectDrawing(dimensioned(),{...enhanced,dimensions:[[0,0,7000,-1300,100],[1,100,4900,-950,600]]})
    .dimensionCheck.matched).toBe(2);
});

test("reject lost, copied, shifted, rescaled and overwritten dimensions despite unchanged walls and room areas",()=>{
  const source=inspectDrawing(dimensioned(),cotesPlan);
  for (const raw of [annotated,dimensioned([]),dimensioned([vertical]),dimensioned([horizontal,horizontal]),
    dimensioned([horizontal,vertical,vertical]),dimensioned([horizontal,cote(601,100,601,4900,90)]),
    dimensioned([horizontal,cote(600,100,600,4901,90)]),dimensioned([horizontal,cote(600,100,600,4900,0)]),
    dimensioned().replace("SMK-COTES","OTHER"),dimensioned().replace("144\n1","144\n0.01"),
    dimensioned([horizontal,vertical,lineCodes([0,100],[7000,100],"SMK-COTES")]),
    dimensioned().replace("1\n<>","1\n6000"),dimensioned().replace("1\n<>","1\n "),
    dimensioned().replace("1\n<>","1\n<>\n42\n6999"),dimensioned().replace("13\n0","33\n3\n13\n0"),
    dimensioned().replace("1\n<>","1\n<>\n1070\n144\n1040\n0.1")]) {
    const result=inspectDrawing(raw,cotesPlan,true,source);
    expect(result.status).toBe("dimensions");
    expect(result.rows.every(r=>r.ok)).toBe(true);
    expect(result.labelCheck).toBe(true);
    expect(result.dimensionCheck.ok).toBe(false);
    expect(checkDrawing(raw,cotesPlan)).toBe("dimensions");
  }
  expect(checkDrawing(dimensioned().replace("13\n0","13\n0\n13\n0"),cotesPlan)).toBe("invalid");
});

test("a wrong dimension blocks the local receipt and the panel identifies its axis and length offline",async()=>{
  useAuth.mockReturnValue({user:{role:"direction"}});
  await act(async()=>root.render(<ArchicadTest plan={cotesPlan} fr/>));
  await selectDrawing(dimensioned());
  await input("width","7000"); await input("depth","5000"); await input("version","28");
  await act(async()=>{
    const picker=find("return");
    const text=dimensioned().replace("1\n<>","1\n6900");
    Object.defineProperty(picker,"files",{configurable:true,value:[{name:"test.dxf",size:text.length,text:async()=>text}]});
    picker.dispatchEvent(new Event("change",{bubbles:true}));
  });
  for (const k of ["layers","openings","annotations"]) await act(async()=>find("review-"+k).click());
  expect(find("return-result").dataset.state).toBe("dimensions");
  expect(host.textContent).toContain("Valeur de cote remplacée");
  expect(host.textContent.replace(/\s/g,"")).toContain("↔7000mm·Y=100mm");
  expect(find("receipt").disabled).toBe(true);
  expect(api.post).not.toHaveBeenCalled();
  expect(api.get).not.toHaveBeenCalled();
});
