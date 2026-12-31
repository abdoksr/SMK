import {Group} from "three";
import {buildInterior,interiorViews} from "./interior";
import {interiorMaterials} from "./interiorMaterials";

const rect=(x,y,u,v)=>[[x,y],[u,y],[u,v],[x,v]];
function reference(){
  const floor=(index,role,name,subject,box)=>({
    level:{index,elevation_mm:3000*index},
    cells:[{number:2,role,name,polygon:rect(200,200,5600,4000)}],
    objects:[{cell:2,kind:subject,polygon:box}]
  });
  const floors=[floor(0,"living","Séjour","sofa",rect(3200,330,5100,1140)),
    floor(1,"bedroom","Chambre","bed",rect(3400,2000,5350,3400))];
  const parts=[{kind:"slab",index:0,x:0,y:0,u:5800,v:4200,w:0},
    {kind:"slab",index:1,x:0,y:0,u:2800,v:4200,w:3000},
    {kind:"slab",index:1,x:2800,y:1200,u:5800,v:4200,w:3000}];
  return {floors,parts,W:5800,D:4200,T:200,H:3000};
}
test("Interior camera uses metre units, stays inside and avoids furniture",()=>{
  const model=reference(),views=interiorViews(model);
  expect(views.map(v=>v.id)).toEqual(["room-0-2","room-1-2"]);
  views.forEach(({eye:[x,y,z],target,fov},i)=>{
    expect(y).toBeCloseTo(1.4+3*i);
    expect(x>.2&&x<5.6&&z<-.2&&z> -4).toBe(true);
    const [[l,b],,[r,t]]=model.floors[i].objects[0].polygon;
    expect(x>l/1000&&x<r/1000&&-z>b/1000&&-z<t/1000).toBe(false);
    expect(fov>=46&&fov<=74).toBe(true);
    expect(target[1]).toBeLessThan(y);
  });
  model.floors[0].objects=[];
  expect(interiorViews(model).map(v=>v.id)).toEqual(["room-1-2"]);
});
test("Slab texture follows the actual stairwell, including unfurnished views",()=>{
  const model=reference(), group=new Group();
  buildInterior(group,model,{interior:true,furnished:false,floor:"oak"});
  const meshes=group.children.filter(c=>c.isMesh);
  expect(meshes).toHaveLength(1);
  const a=meshes[0].geometry.attributes.position;
  expect(a.count).toBe(12);
  for(let i=0;i<a.count;i++){
    expect(a.getY(i)>2.99&&a.getX(i)>2.801&&a.getZ(i)>-1.199).toBe(false);
  }
  expect(meshes[0].material.map.isDataTexture).toBe(true);
});
test("Furnishing the active floor batches geometry and never mutates the plan",()=>{
  const model=reference(), before=JSON.stringify(model), group=new Group();
  buildInterior(group,model,{interior:true,room:"room-1-2",night:true,textile:"olive",floor:"zellige",detail:true});
  expect(JSON.stringify(model)).toBe(before);
  expect(group.children.filter(c=>c.isPointLight)).toHaveLength(2);
  expect(group.children.length).toBeLessThan(30);
  const cloth=group.getObjectByName("SMK / interior / cloth").geometry;
  cloth.computeBoundingBox();
  expect(cloth.boundingBox.min.y).toBeGreaterThan(3);
  for(const node of group.children.filter(c=>c.isMesh)){
    expect(node.geometry.attributes.position.array.every(Number.isFinite)).toBe(true);
  }
});
test("The same selected finish is deterministic and distinct from other finishes",()=>{
  const a=interiorMaterials({}),b=interiorMaterials({});
  const sample=m=>Array.from(m.map.image.data.slice(0,512));
  expect(sample(a("marble"))).toEqual(sample(b("marble")));
  expect(sample(a("marble"))).not.toEqual(sample(a("oak")));
  expect(a("marble")).toBe(a("marble"));
});
