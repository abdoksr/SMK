import { act } from "react";
import { createRoot } from "react-dom/client";
import LevelViews, { elevationBook } from "./LevelViews";
import { displayBoxes, projection, volumeModel } from "./levelVolume";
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
