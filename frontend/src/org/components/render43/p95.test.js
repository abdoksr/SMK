import {Group,PerspectiveCamera,Vector3} from "three";
import {volumeModel,displayBoxes} from "../levelVolume";
import {initialStyle,viewpoints,pose} from "./engine";
import {modelDoor,buildModel} from "./maquette";
import {buildInterior} from "./interior";
import {specification} from "./cycles";

const rect=(x,y,r,t)=>[[x,y],[r,y],[r,t],[x,t]];
function study(east=true,full=true) {
  const box=east?[460,100,1360,200]:[1240,100,2140,200];
  const floors=[0,1].map(index=>({
    level:{index,elevation_mm:3000*index,stairs:{box:[200,3800,2300,7100],flight_width_mm:1000,floor_height_mm:3000}},
    envelope:{width:8,depth:8,wall:.2},
    cells:[{number:5,role:"bath",name:"Bain",polygon:rect(200,200,2400,3440)}],
    openings:[{kind:"door",a:5,b:6,box,clear:800}],
    objects:[
      {cell:5,kind:"basin",polygon:east?rect(200,1060,630,1610):rect(1970,1060,2400,1610)},
      {cell:5,kind:"toilet",polygon:east?rect(1730,1320,2400,1730):rect(200,1320,870,1730)},
      {cell:5,kind:"shower",polygon:rect(full?200:1200,2540,2400,3440)}
    ]
  }));
  const scene={quantities:{storeys:2},elements:floors.flatMap((f,index)=>[
    {index,kind:"slab",polygon:rect(0,0,8000,8000),z:index*3000-200,height:200},
    {index,kind:"wall",polygon:rect(0,0,200,8000),z:index*3000,height:2800}
  ])};
  return volumeModel(floors,scene);
}
function get(m,key){
  const node=m.getObjectByName("SMK / interior / "+key);
  node.geometry.computeBoundingBox();
  return node.geometry.boundingBox;
}

test.each([true,false])("Doorway, seat and glass have a single plan origin, east side %s",east=>{
  const m=study(east),before=JSON.stringify(m);
  const view=viewpoints(m).find(t=>t.id==="room-1-5-threshold");
  const style={...initialStyle,view:view.id};
  const spec=specification(m,view,style),cam=new PerspectiveCamera();
  pose(cam,m,view,style);
  expect(spec.eye[0]).toBeCloseTo(east?.91:1.69);
  expect(spec.eye[1]).toBeCloseTo(.26);
  expect(spec.eye[2]).toBeCloseTo(1.29);
  expect(spec.ray[2]).toBeCloseTo(0);
  expect(spec.shift).toBeCloseTo(cam.projectionMatrix.elements[9]);
  const a=new Vector3(east?.2:2.4,4.613,-1.335).project(cam);
  expect(Math.max(Math.abs(a.x),Math.abs(a.y))).toBeLessThan(1);
  const interior=new Group();
  buildInterior(interior,m,{...style,room:view.room,interior:true});
  const pane=interior.getObjectByName("SMK / interior / screen");
  expect(pane.material.transparent).toBe(true);
  expect(pane.castShadow).toBe(false);
  const xs=Array.from(new Set(pane.geometry.attributes.position.array.filter((_,i)=>i%3===0))).sort((a,b)=>a-b);
  expect(xs.length).toBe(4);
  expect(xs[2]-xs[1]).toBeCloseTo(.9);
  expect(xs[3]-xs[0]).toBeCloseTo(2.2);
  const toilet=get(interior,"milk");
  expect(east?toilet.max.x:toilet.min.x).toBeCloseTo(east?2.4:.2);
  const cut=new Group();
  buildModel(cut,m,{index:1},style,true);
  expect(get(cut,"screen").max.y).toBeLessThanOrEqual(4.25);
  const boxes=displayBoxes(m,{mode:"plan",storey:1,furnished:true});
  const tank=boxes.find(p=>p.kind==="ceramic"&&p.w===3800);
  expect(tank.u-tank.x).toBe(170);
  expect(east?tank.u:tank.x).toBe(east?2400:200);
  expect(JSON.stringify(m)).toBe(before);
});

test("An incomplete span gets no invented screen, no doorway view without a door",()=>{
  const m=study(true,false),g=new Group();
  m.floors[0].openings=[];
  expect(viewpoints(m).some(v=>v.id==="room-0-5-threshold")).toBe(false);
  buildModel(g,m,{index:0},initialStyle,false);
  expect(g.getObjectByName("SMK / interior / screen")).toBeUndefined();
});

test.each([1,-1])("A mirrored sweep keeps the pivot and follows the original latch path, side %i",sign=>{
  const points=Array.from({length:31},(_,i)=>[1000+sign*800*Math.cos(i*Math.PI/60),2500+800*Math.sin(i*Math.PI/60)]);
  const g={box:jest.fn(),cone:jest.fn()},op={kind:"door",swing:[[1000,2500],...points]};
  modelDoor(g,op,3000);
  [1,4.201,-2.5].forEach((value,i)=>expect(g.cone.mock.calls[0][i+1]).toBeCloseTo(value));
  const arc=g.box.mock.calls.filter(([key])=>key==="swing");
  expect(arc.length).toBe(15);
  for(const [,x,y,z] of arc){
    expect((x-1)*sign).toBeGreaterThan(0);
    expect(y).toBeCloseTo(3.018);
    expect(Math.hypot(x-1,z+2.5)).toBeCloseTo(.8,3);
  }
  g.box.mockClear();
  modelDoor(g,{...op,sliding:true},0);
  expect(g.box).not.toHaveBeenCalled();
});

test("A separate WC return keeps the basin and tray without fabricating a full-width screen or camera",()=>{
  const m=study(),f=m.floors[0];
  f.cells.push({number:7,role:"bath",polygon:[[3000,3500],[3000,2300],[4300,2300],[4300,200],[5500,200],[5500,3500]]});
  f.objects.push({cell:7,kind:"shower",polygon:rect(4300,2600,5500,3500)},
    {cell:7,kind:"basin",polygon:rect(4300,1060,4600,1610)});
  const views=viewpoints(m);
  expect(views.some(v=>v.id.startsWith("room-0-7"))).toBe(false);
  const view=views.find(t=>t.id==="room-0-5-threshold");
  const spec=specification(m,view,{...initialStyle,view:view.id});
  expect(spec.rooms.map(r=>r.id)).toEqual([5]);
  const g=new Group();
  buildModel(g,m,{index:0},initialStyle,false);
  expect(get(g,"silver").max.x).toBeCloseTo(4.332);
  expect(get(g,"screen").max.x).toBeCloseTo(2.4);
});

test("The cut model retains a 55 cm wardrobe and a headboard against its west wall",()=>{
  const m=study(),f=m.floors[0];
  f.cells=[{number:5,role:"bedroom",name:"Chambre",polygon:rect(200,200,4400,3440)}];
  f.objects=[{cell:5,kind:"bed",polygon:rect(200,760,2150,2160)},
    {cell:5,kind:"wardrobe",polygon:rect(3850,1040,4400,2460)}];
  const boxes=displayBoxes(m,{mode:"plan",storey:0,furnished:true});
  expect(boxes).toContainEqual(expect.objectContaining({kind:"wood",x:200,u:265,w:880}));
  expect(boxes).toContainEqual(expect.objectContaining({kind:"wood",x:3850,u:4400,w:1250}));
});
