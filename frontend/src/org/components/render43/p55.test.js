import {volumeModel} from "../levelVolume";
import {reliefLimits} from "../roseArch";
import {Group,Raycaster,Vector3} from "three";
import {initialStyle,viewpoints} from "./engine";
import {buildShell} from "./shell";
import {specification} from "./cycles";
import {compareEdges,sameCamera} from "./review";
import {restore} from "./memory";
import {portfolio} from "./portfolio";

test("Rose relief shares its bay with the elevation and has finite vertices in all directions",()=>{
  const parts=[{kind:"roof",x:0,y:0,z:2800,u:7000,v:6000,w:3000,index:0}];
  for(const [x,y,u,v] of [[1000,75,2180,125],[1000,5875,2180,5925],[75,2050,125,4070],[6875,2050,6925,4070]]){
    parts.push({x,y,u,v,z:900,w:2100,kind:"window",index:0});
  }
  const g=new Group();
  buildShell(g,{W:7000,D:6000,T:200,H:3000,top:2800,floors:[{}],parts},initialStyle);
  const a=g.children.filter(m=>m.name.includes("Arc"));
  expect(a).toHaveLength(4);
  for(const o of a){
    expect(o.geometry.attributes.position.array.every(Number.isFinite)).toBe(true);
    o.geometry.computeBoundingBox();
    expect(o.geometry.boundingBox.min.y).toBeCloseTo(2.1);
    expect(o.geometry.boundingBox.max.y).toBeCloseTo(2.78);
  }
  const ray=new Raycaster(new Vector3(1.59,1.53,1),new Vector3(0,0,-1));
  expect(ray.intersectObjects(g.children)[0].object.name).toMatch(/glazing/);
});

test("Party walls and tight lots cannot receive projecting arcades",()=>{
  expect(reliefLimits({party:["west"],width:11000,depth:9000},10600,8800)).toEqual({west:0,east:400,north:100,south:100});
  expect(reliefLimits({east:0},10600,8800).east).toBe(0);
  const g=new Group();
  buildShell(g,{allowance:{west:0,east:0,north:0,south:0},W:10600,D:8800,T:200,H:3000,top:8800,crown:9450,floors:[{},{},{}],
    parts:[{kind:"roof",x:0,y:0,z:8800,u:10600,v:8800,w:9000,index:2}]},initialStyle);
  expect(g.children.some(m=>m.name.includes("Arc"))).toBe(false);
});

test("Bath views share original fixture geometry. P44 camera files remain readable",()=>{
  const box=(x,y,r,t)=>[[x,y],[r,y],[r,t],[x,t]];
  const f={cells:[{number:5,role:"bath",name:"Bain",polygon:box(8326,5360,10400,8600)}],objects:[
    {cell:5,kind:"basin",polygon:box(8326,7050,8756,7600)},
    {cell:5,kind:"shower",polygon:box(9550,7750,10400,8600)}]};
  const m={W:10600,D:8800,T:200,H:3000,top:2800,floors:[f],parts:[]};
  const v=viewpoints(m).filter(r=>r.eye);
  expect(v).toHaveLength(2);
  const [a,b]=v.map(r=>specification(m,r,{...initialStyle,view:r.id}));
  expect(a.rooms).toEqual(b.rooms);expect(a.eye).not.toEqual(b.eye);
  const old={...a.style};delete old.bath;
  expect(restore(JSON.stringify({format:"SMK-CAMERA-43",style:old}),v).bath).toBe("jade");
});

test("Reject a moved silhouette or blank image and require an unedited paired page",()=>{
  function fixture(x){
    const data=new Uint8ClampedArray(320*200*4);
    for(let i=20;i<190;i++)for(let j=x;j<x+72;j++)data.fill(138,(i*320+j)*4,(i*320+j+1)*4);
    return data;
  }
  expect(compareEdges(fixture(30),fixture(31)).pass).toBe(true);
  expect(compareEdges(fixture(30),fixture(80)).pass).toBe(false);
  expect(compareEdges(fixture(30),fixture(30).fill(0)).pass).toBe(false);
  expect(sameCamera(initialStyle,{...initialStyle,turn:5})).toBe(false);
  const source={label:"Bain",style:initialStyle,url:"data:image/jpeg;base64,QQ=="};
  const edit={...source,ai:true,source,review:{pass:true,added:1,missing:2}};
  expect(()=>portfolio([edit],"",true)).toThrow();
  expect(portfolio([source,edit],"",true)).toContain("Finition IA · original p. 1");
});

test("Only a complete meal layout is projected from the A3 study into the WebGL and Cycles rooms",()=>{
  const shape=(x,y,w,d)=>[[x,y],[x+w,y],[x+w,y+d],[x,y+d]];
  const floors=[0,1].map(index=>({
    level:{index,elevation_mm:3000*index,stairs:{box:[200,5260,2300,8600],flight_width_mm:1000,floor_height_mm:3000}},
    envelope:{width:10.6,depth:8.8,wall:.2},
    cells:[{number:2,role:"living",name:"Séjour",polygon:shape(200,200,7093,3930)}],
    objects:[{cell:2,kind:"sofa",polygon:shape(5193,450,1800,800)}]
  }));
  const scene={quantities:{storeys:2},elements:floors.flatMap((f,index)=>[
    {index,kind:"slab",polygon:shape(0,0,10600,8800),z:index*3000-200,height:200},
    {index,kind:"wall",polygon:shape(0,0,200,8800),z:index*3000,height:2800}
  ])};
  const meal=[{cell:2,kind:"dining_table",polygon:shape(1000,1275,1800,750)},
    ...[1085,1685,2285].flatMap(x=>[800,2070].map(y=>({cell:2,kind:"dining_chair",polygon:shape(x,y,430,430)})))];
  const m=volumeModel(floors,{...scene,meal}),v=viewpoints(m).find(o=>o.id==="room-0-2-meal");
  const spec=specification(m,v,{...initialStyle,view:v.id});
  expect(spec.rooms[0].items).toContainEqual(["dining_table",1,1.275,2.8,2.025]);
  expect(spec.rooms[0].items.filter(o=>o[0]==="dining_chair")).toHaveLength(6);
  expect(floors[0].objects).toHaveLength(1);
  expect(m.floors[1]).toBe(floors[1]);
  expect(viewpoints(volumeModel(floors,{...scene,meal:meal.slice(1)})).some(o=>o.id.endsWith("-meal"))).toBe(false);
});
