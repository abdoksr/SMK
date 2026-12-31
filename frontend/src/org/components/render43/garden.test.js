import {Group} from "three";
import {buildGarden,gardenEntrance} from "./garden";

const reference={
  W:10600,D:8800,T:200,top:8800,parts:[
    {index:0,kind:"door",x:1850,u:2750,y:3600,v:3650},
    {index:0,kind:"door",x:2500,u:3500,y:8675,v:8725}
  ]
};
test("landscape uses the outside door centre and respects the entrance side",()=>{
  expect(gardenEntrance(reference)).toEqual({x:3,z:-8.8,sign:-1});
  const south={...reference,parts:[{...reference.parts[1],x:6000,u:7100,y:65,v:115}]};
  expect(gardenEntrance(south)).toEqual({x:6.55,z:0,sign:1});
});
test("neutral ground omits every decorative feature",()=>{
  const group=new Group();
  buildGarden(group,reference,{garden:"none",night:true});
  expect(group.children.map(m=>m.name)).toEqual(["Parvis"]);
  expect(group.children[0].receiveShadow).toBe(true);
});
test("bounded draw count, finite vertices and repeatable planting per site",()=>{
  const sample=(garden,night,detail)=>{
    const g=new Group();
    buildGarden(g,reference,{garden,night,detail});
    expect(g.children.length).toBeLessThanOrEqual(8);
    expect(!!g.getObjectByName("Halos de nuit")).toBe(night);
    const count=g.children.reduce((sum,m)=>sum+m.geometry.index.count/3,0);
    const xyz=g.getObjectByName("Jardin").geometry.attributes.position.array;
    expect(xyz.every(Number.isFinite)).toBe(true);
    return {count,first:xyz.slice(0,120),last:xyz.slice(-120)};
  };
  const morning=sample("riad",false,false),night=sample("riad",true,false);
  const sparse=sample("dry",false,false),rich=sample("riad",false,true);
  expect(morning.first).toEqual(night.first);
  expect(morning.last).toEqual(night.last);
  expect(sparse.count).toBeLessThan(morning.count);
  expect(morning.count).toBeLessThan(rich.count);
  expect(rich.count).toBeLessThan(70000);
});
