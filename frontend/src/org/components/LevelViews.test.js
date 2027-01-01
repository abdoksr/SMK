import { act } from "react";
import { createRoot } from "react-dom/client";
import LevelViews, { elevationBook } from "./LevelViews";
import { displayBoxes, projection, volumeModel } from "./levelVolume";
import { blindArcades } from "./roseArch";
import { paintModel } from "./levelViewport";

globalThis.IS_REACT_ACT_ENVIRONMENT=true;
const points=(x,y,u,v)=>[[x,y],[u,y],[u,v],[x,v]];
const floors=[0,1,2].map(index=>({
  id:"f"+index, width:10.6,depth:8.8,envelope:{width:10.6,depth:8.8,wall:.2},
  level:{index,label:index?"R+"+index:"RDC",elevation_mm:index*3000,
    stairs:{floor_height_mm:3000,box:[200,5260,2300,8600],flight_width_mm:1000}},
  objects:[{kind:"bed",polygon:points(200,1500,1650,3400)}]
}));
const piece=(kind,x,y,u,v,z=0,height=2800,index=0)=>({kind,polygon:points(x,y,u,v),z,height,index});
const scene={quantities:{storeys:3},elements:[
  ...floors.flatMap((f,i)=>[piece("slab",0,0,10600,8800,i*3000-200,200,i),
    piece("wall",0,0,200,8800,i*3000,2800,i)]),
  piece("door",2500,8675,3500,8725,0,2100),
  piece("window",2100,75,4100,125,900,1200),
  piece("window",10475,3700,10525,5400,900,1200),
  piece("door",75,400,125,1350,0,2100),
  piece("door",3500,4800,4450,4850,0,2100),
  piece("stair",200,5300,1200,5580,0,167),
]};
const model=volumeModel(floors,scene);

test("four exterior orientations exclude internal openings and preserve panel extents",()=>{
  for(const [side,horizon,start,span] of [["south",10600,2100,2000],["north",10600,7100,1000],
    ["west",8800,7450,950],["east",8800,3700,1700]]) {
    const view=projection(model,side);
    expect(view.horizon).toBe(horizon);
    expect(view.lines).toHaveLength(1);
    expect(view.lines[0]).toMatchObject({start,span,cut:false});
  }
  expect(model.top).toBe(8800);
});

test("incomplete or non-rectangular geometry cannot silently become an elevation",()=>{
  expect(volumeModel(floors,null)).toBeNull();
  expect(volumeModel(floors.slice().reverse(),scene)).toBeNull();
  const invalid={...scene.elements[0],polygon:[[0,0],[9000,0],[8000,8000],[0,8000]]};
  expect(volumeModel(floors,{...scene,elements:[invalid,...scene.elements.slice(1)]})).toBeNull();
});

test("sections and 3D retain the same half-spaces, down to a single millimetre",()=>{
  const snapshot=JSON.stringify(model);
  for(const [axis,limit] of [["x",1200],["y",5580]]) {
    for(const offset of [limit-1,limit]){
      const {lines}=projection(model,"section",axis,offset);
      const boxes=displayBoxes(model,{mode:"slice",axis,offset,storey:-1});
      expect(lines.some(p=>p.kind==="stair"&&p.cut)).toBe(offset<limit);
      expect(boxes.some(p=>p.kind==="stair"&&p.edge===axis)).toBe(offset<limit);
      expect(boxes.every(p=>p[axis]>=offset)).toBe(true);
    }
  }
  const plan=displayBoxes(model,{mode:"plan",storey:1,furnished:true});
  expect(plan.every(p=>p.z>=2800&&p.w<=4250)).toBe(true);
  expect(plan.some(p=>p.kind==="linen")).toBe(true);
  expect(JSON.stringify(model)).toBe(snapshot);
});

test("camera, floor isolation, furnishings and depth occlusion produce distinct images",()=>{
  const draw=(mode,storey,az,furnished=true)=>{
    const data=new Uint8ClampedArray(128*112*4);
    const ctx={canvas:{width:128,height:112},createImageData:()=>({data}),putImageData:jest.fn()};
    paintModel(ctx,displayBoxes(model,{mode,storey,furnished,axis:"x",offset:700}),
      {az,tilt:36,zoom:1,px:0,py:0});
    expect(ctx.putImageData).toHaveBeenCalledTimes(1);
    expect(new Set(data).size).toBeGreaterThan(8);
    return data.join(",");
  };
  const full=draw("all",-1,36);
  expect(draw("slice",-1,36)).not.toBe(full);
  expect(draw("all",-1,156)).not.toBe(full);
  expect(draw("explode",-1,36)).not.toBe(full);
  expect(draw("plan",0,0)).not.toBe(draw("plan",0,0,false));
});

test("print booklet contains four elevations and both independent cuts at the same A3 scale",()=>{
  let html;
  act(()=>{html=elevationBook(model,true,{x:700,y:4567});});
  const doc=new DOMParser().parseFromString(html,"text/html");
  const pages=Array.from(doc.querySelectorAll("svg"));
  expect(pages).toHaveLength(6);
  expect(doc.querySelector("script,iframe,image")).toBeNull();
  for(const page of pages){
    expect(page.getAttribute("width")).toBe("420mm");
    expect(page.getAttribute("height")).toBe("297mm");
    expect(page.textContent).toContain("1/50");
    expect(page.textContent).toContain("REPÈRE DU RDC");
  }
  expect(pages[4].textContent).toContain("0,70 m");
  expect(pages[5].textContent).toContain("4,567 m");
});

test("saved studies allow preview while keeping exports gated",async()=>{
  const el=document.createElement("section");
  const root=createRoot(el);
  await act(async()=>root.render(<LevelViews {...{floors,scene}} fr/>));
  const panel=el.querySelector("details");
  await act(async()=>{panel.open=true;panel.dispatchEvent(new Event("toggle"));});
  const key=id=>el.querySelector('[data-testid="levels-views-'+id+'"]');
  expect(key("drawing")).toBeTruthy();
  expect(key("svg").disabled).toBe(true);
  expect(key("book").disabled).toBe(true);
  await act(async()=>root.render(<LevelViews {...{floors,scene}} fr canExport/>));
  expect(key("svg").disabled).toBe(false);
  await act(async()=>key("section").click());
  expect(key("drawing").getAttribute("aria-label")).toBe("Coupe A–A");
  await act(async()=>root.unmount());
});

test("the roof comes from actual solids and the optional arch preserves the IFC bay",()=>{
  const shell=scene.elements.map(p=>p.kind==="door"?{...p,tag:"N0-P01"}:p);
  const elements=[...shell,piece("roof",0,0,10600,8800,8800,200,2),
    piece("parapet",0,0,10600,150,9000,450,2)];
  const current=volumeModel(floors,{...scene,elements});
  expect(current.top).toBe(8800);
  expect(current.crown).toBe(9450);
  expect(model.crown).toBe(8800);
  expect(volumeModel(floors,{...scene,elements:elements.filter(p=>p.kind!=="roof")})).toBeNull();
  const original=JSON.stringify(current);
  for (const rose of [true,false]){
    let html;
    act(()=>{html=elevationBook(current,true,{x:700,y:4400},rose);});
    const pages=new DOMParser().parseFromString(html,"text/html").querySelectorAll("svg");
    expect(pages).toHaveLength(6);
    expect(pages[0].querySelectorAll('[data-smk="rose"]')).toHaveLength(rose?1:0);
    expect(pages[0].textContent).toContain("N0-P01");
    expect(pages[0].querySelectorAll('[data-smk="blind"]').length>0).toBe(rose);
    expect(pages[0].textContent.includes("Arcades pleines · sans baie")).toBe(rose);
    for(const i of [1,4,5])expect(pages[i].querySelector('[data-smk="blind"]')).toBeNull();
    for(const page of pages)expect(page.textContent).toContain("Acrotère +9,45 m");
    expect(pages[5].textContent).toContain("1,5 %");
  }
  expect(JSON.stringify(current)).toBe(original);
});

test("blind arcades fit only uninterrupted piers and stay below the roof outlets",()=>{
  const north=[
    {kind:"door",start:7100,span:1000},
    {kind:"window",start:3738,span:1450},
    {kind:"window",start:5386,span:1450},
    {kind:"window",start:5386,span:1450},
  ];
  for (const [windows,width,n] of [[north,10600,2],[[],8800,3]]) {
    const arcs=blindArcades(windows,width,9450);
    expect(arcs).toHaveLength(n);
    let cursor=0;
    for(const a of arcs) {
      const left=a.start-a.pad, right=a.start+a.pad+a.span;
      expect(left).toBeGreaterThanOrEqual(cursor);
      expect(right).toBeLessThanOrEqual(width);
      expect(a.cap).toBeLessThanOrEqual(9450-650);
      expect(a.spring+a.rise).toBeLessThan(a.cap);
      expect(a.spring).toBeGreaterThan(a.base);
      expect(a.base).toBeGreaterThan(0);
      expect(windows.every(o=>o.start>=right+220||o.start+o.span+220<=left)).toBe(true);
      cursor=right;
    }
  }
  expect(blindArcades([{start:500,span:2000}],3800,9450)).toEqual([]);
  expect(blindArcades([{start:NaN,span:2000}],10600,9450)).toEqual([]);
});
