import {Group,PerspectiveCamera,Raycaster,Vector3} from "three";
import {buildShell} from "./shell";
import {volumeModel} from "../levelVolume";
import {initialStyle,viewpoints,pose} from "./engine";
import {buildInterior} from "./interior";
import {specification} from "./cycles";
import {wcDisplay} from "./wet";

function bathroom(reversed=false){
  const poly=(x,y,r,t)=>[[x,y],[r,y],[r,t],[x,t]].map(([u,v])=>[u,reversed?3640-v:v]);
  const floors=[0,1].map(index=>({
    level:{index,elevation_mm:3000*index,stairs:{box:[200,3800,2300,7100],flight_width_mm:1000,floor_height_mm:3000}},
    envelope:{width:8,depth:8,wall:.2},
    cells:[{number:5,role:"bath",name:"Bain",polygon:poly(200,200,2274,3440)}],
    openings:[{kind:"door",a:5,b:6,box:reversed?[340,3440,1240,3540]:[340,100,1240,200],clear:800}],
    objects:[
      {cell:5,kind:"basin",polygon:poly(200,1050,630,1600)},
      {cell:5,kind:"toilet",polygon:poly(1604,1330,2274,1740)},
      {cell:5,kind:"shower",polygon:poly(200,2540,2274,3440)}
    ]
  }));
  const scene={quantities:{storeys:2},elements:floors.flatMap((f,index)=>[
    {index,kind:"slab",polygon:poly(0,0,8000,3640),z:index*3000-200,height:200},
    {index,kind:"wall",polygon:poly(2274,0,2474,3640),z:index*3000,height:2800}
  ])};
  return volumeModel(floors,scene);
}

test.each([false,true])("Cutaway keeps the inside wall plane and all fixture margins, mirrored %s",flip=>{
  const model=bathroom(flip),views=viewpoints(model);
  const a=views.find(t=>t.id==="room-1-5-threshold");
  const b=views.find(t=>t.id==="room-1-5-cutaway");
  const first=specification(model,a,{...initialStyle,view:a.id});
  const second=specification(model,b,{...initialStyle,view:b.id});
  expect(second.parts).toEqual(first.parts);
  expect(second.rooms).toEqual(first.rooms);
  expect(second.fov).toBe(first.fov);
  expect(second.eye[1]+second.cutNear*second.ray[1]).toBeCloseTo(flip?3.438:.202,5);
  expect(second.ray[2]).toBeCloseTo(0);
  const cam=new PerspectiveCamera();
  pose(cam,model,b,initialStyle);
  cam.updateMatrixWorld();
  for(const [x,y,z] of [[.2,.649,1.88],[.2,.961,2.085],[2.274,1.33,0],[1.604,1.33,0],
                         [.2,1.05,.225],[.2,2.54,2.08],[2.274,2.54,2.08]]){
    const p=new Vector3(x,z+3,flip?y-3.64:-y).project(cam);
    expect(Math.max(Math.abs(p.x),Math.abs(p.y))).toBeLessThan(.941);
    expect(Math.abs(p.z)).toBeLessThan(1);
  }
  // Pan and tilt must leave the clipping plane normal unchanged.
  const pan={...initialStyle,view:b.id,turn:27,tilt:-6};
  pose(cam,model,b,pan);
  const spec=specification(model,b,pan);
  expect(spec.ray).toEqual(second.ray);
  expect(spec.pan).toBeCloseTo(cam.projectionMatrix.elements[8]);
  expect(spec.shift).toBeCloseTo(cam.projectionMatrix.elements[9]);
  pose(cam,model,a,initialStyle);
  expect(cam.near).toBeCloseTo(.045);
  expect(cam.projectionMatrix.elements[8]).toBe(0);
  expect(first).not.toHaveProperty("cutNear");
});

test("The cutaway follows an authored entrance and shower, with no view invented when missing",()=>{
  const model=bathroom();
  model.floors[0].openings=[];
  model.floors[1].objects=model.floors[1].objects.filter(o=>o.kind!=="shower");
  expect(viewpoints(model).some(t=>t.id.endsWith("-cutaway"))).toBe(false);
});

test.each([false,true])("Jade return is aligned and doesn't add a woven pendant, detail %s",detail=>{
  const model=bathroom(),group=new Group();
  buildInterior(group,model,{...initialStyle,room:"room-0-5",interior:true,detail});
  const tiles=group.children.filter(c=>c.name.includes("glaze"));
  expect(tiles.length).toBe(5);
  let onReturn=0,vertices=0;
  for(const tile of tiles){
    const p=tile.geometry.attributes.position;
    vertices+=p.count;
    for(let i=0;i<p.count;i++){
      if(p.getX(i)>2.24&&p.getZ(i)>-1)onReturn++;
    }
  }
  expect(onReturn).toBeGreaterThan(0);
  expect(vertices).toBeLessThan(detail?8500:4000);
  expect(group.getObjectByName("SMK / interior / cane")).toBeUndefined();
});

test("No arched display above a cistern without solid backing or across a window",()=>{
  const model=bathroom();
  const g={face:jest.fn(),box:jest.fn(),surface:jest.fn()};
  const fixture={x:1.939,z:-1.535,W:.41,D:.67,angle:-Math.PI/2};
  const room={index:0,alt:0};
  wcDisplay(g,fixture,room,{parts:[]},false);
  expect(g.face).not.toHaveBeenCalled();
  wcDisplay(g,fixture,room,model,false);
  expect(g.face).toHaveBeenCalledTimes(1);
  expect(g.box.mock.calls[0][2]).toBeCloseTo(1.223);
  model.parts.push({index:0,kind:"window",x:2274,u:2474,y:1475,v:1600,z:1000,w:2100});
  wcDisplay(g,fixture,room,model,false);
  expect(g.face).toHaveBeenCalledTimes(1);
});

test("Only the selected cut door loses its projecting lever, preserving the actual leaf",()=>{
  const model=bathroom(),view=viewpoints(model).find(t=>t.id==="room-0-5-cutaway");
  const shell=new Group();
  model.parts.push(...[0,1].map(index=>({kind:"door",index,x:340,y:125,u:1240,v:175,z:index*3000,w:index*3000+2100})));
  // Place opening well clear of the façade classification band for this unit model.
  model.T=100;
  buildShell(shell,model,{interior:true,cutDoor:view.cutDoor});
  shell.updateMatrixWorld(true);
  const hits=(x,y)=>new Raycaster(new Vector3(x,y,-.6),new Vector3(0,0,1)).intersectObjects(shell.children);
  expect(hits(.46,.941)[0].object.name).toMatch(/wood/);
  expect(hits(.46,3.941)[0].object.name).toMatch(/brass/);
});
