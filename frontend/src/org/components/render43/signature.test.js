import {Group} from "three";
import {buildInterior} from "./interior";
import {interiorMaterials} from "./interiorMaterials";
import {readingChair} from "./signature";

const rect=(x,y,u,v)=>[[x,y],[u,y],[u,v],[x,v]];
function salon() {
  return {
    W:6800,D:4600,T:200,H:3000,
    floors:[{cells:[{number:1,name:"Salon",role:"living",polygon:rect(200,200,6600,4400)}],
      objects:[{cell:1,kind:"sofa",polygon:rect(2250,445,4150,1255)},
        {cell:1,kind:"table",polygon:rect(2650,1760,3750,2320)}]}],
    parts:[{index:0,kind:"wall",x:1850,u:4450,y:0,v:200,z:0,w:2800},
      {index:0,kind:"window",x:4500,u:6000,y:75,v:125,z:900,w:2100},
      {index:0,kind:"slab",x:0,u:6800,y:0,v:4600,z:-200,w:0}]
  };
}
function render(model,extra={}) {
  const group=new Group();
  buildInterior(group,model,{furnished:true,interior:true,room:"room-0-1",wood:"walnut",
    textile:"ivoire",detail:true,...extra});
  return key=>group.getObjectByName("SMK / interior / "+key);
}
test("Burgundy niche sits within the clear wall, between the shell and the sofa",()=>{
  const model=salon(),before=JSON.stringify(model),find=render(model);
  const niche=find("oxblood").geometry;
  niche.computeBoundingBox();
  const {min,max}=niche.boundingBox;
  expect(min.x).toBeGreaterThan(1.85);
  expect(max.x).toBeLessThan(4.45);
  expect(max.z).toBeLessThan(-.2);
  expect(min.z).toBeGreaterThan(-.445);
  expect(max.y).toBeLessThan(2.8);
  expect(find("voile")).toBeDefined();
  expect(find("travertine")).toBeDefined();
  for(const node of find("cloth").parent.children.filter(c=>c.isMesh)){
    for(const attr of Object.values(node.geometry.attributes)){
      expect(attr.array.every(Number.isFinite)).toBe(true);
    }
  }
  expect(JSON.stringify(model)).toEqual(before);
});
test("A revised wall, small sofa gap or unfurnished room omits the alcove",()=>{
  const model=salon();
  expect(render(model,{furnished:false})("oxblood")).toBeUndefined();
  const wall=model.parts[0];
  wall.u=3700;
  expect(render(model)("oxblood")).toBeUndefined();
  wall.u=4450;
  wall.w=900;
  expect(render(model)("oxblood")).toBeUndefined();
  wall.w=2800;
  model.floors[0].objects[0].polygon=rect(2250,218,4150,1028);
  expect(render(model)("oxblood")).toBeUndefined();
});
test("Auxiliary chair respects approaches, furniture and room edges",()=>{
  const g={face:jest.fn(),floor:jest.fn(),cone:jest.fn(),turn:jest.fn(),surface:jest.fn(),
    soft:jest.fn(),quilt:jest.fn()};
  const room={index:0,l:0,r:5,f:-4,b:0,subject:{x:2,z:-.7,angle:Math.PI,kind:"sofa"},
    items:[{kind:"table",l:1.6,r:2.4,f:-2.29,b:-1.6}]};
  readingChair(g,{parts:[]},room);
  expect(g.face).toHaveBeenCalledTimes(1);
  const door={kind:"door",index:0,x:1880,u:2660,y:3975,v:4025};
  readingChair(g,{parts:[door]},room);
  readingChair(g,{parts:[]},{...room,f:-3.32});
  readingChair(g,{parts:[]},{...room,items:[{...room.items[0],f:-2.65}]});
  expect(g.face).toHaveBeenCalledTimes(1);
});
test("Interior texture cache creates independently disposable textures",()=>{
  const first=interiorMaterials({detail:true}),second=interiorMaterials({detail:true});
  const a=first("oxblood"),b=second("oxblood");
  expect(a.map).not.toBe(b.map);
  expect(a.map.image.data).toBe(b.map.image.data);
  expect(a.bumpMap).toBe(a.map);
  expect(interiorMaterials({detail:false})("oxblood").bumpMap).toBeNull();
});
