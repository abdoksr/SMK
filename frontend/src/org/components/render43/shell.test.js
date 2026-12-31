import { Box3, Group, Raycaster, Vector3 } from "three";
import { buildShell } from "./shell";
import { finishes } from "./materials";

const framed=(kind,x,y,u,v,z=900,w=2100,index=0)=>({kind,x,y,u,v,z,w,index});
const model={W:10600,D:8800,T:200,H:3000,top:5800,floors:[{},{}],parts:[
  framed("slab",0,0,10600,8800,-200,0),
  framed("wall",0,200,200,3400,0,2800),
  framed("partition",3200,3100,3400,4600,0,2800),
  framed("door",2500,8675,3500,8725,0),
  framed("window",4500,8675,5950,8725),
  framed("window",2100,75,4100,125,3900,5100,1),
  framed("window",10475,3700,10525,5400),
  framed("window",75,3400,125,4500),
  framed("door",3500,4800,4450,4850,0)
]};
function shell(options){
  const g=new Group();
  buildShell(g,model,options);
  g.updateMatrixWorld(true);
  return g;
}

test("all four orientations keep the original glazed openings clear, including the upper floor",()=>{
  const snapshot=JSON.stringify(model);
  const g=shell({detail:true});
  const ray=(origin,direction)=>new Raycaster(new Vector3(...origin),new Vector3(...direction))
    .intersectObjects(g.children)[0]?.object.name;
  expect(ray([5,1.5,-11],[0,0,1])).toMatch(/glazing/);
  expect(ray([2.4,4.5,2],[0,0,-1])).toMatch(/glazing/);
  expect(ray([12,1.5,-4],[-1,0,0])).toMatch(/glazing/);
  expect(ray([-1,1.5,-4],[1,0,0])).toMatch(/glazing/);
  expect(ray([3,1.5,-11],[0,0,1])).toMatch(/recess/);
  expect(ray([3.03,1.5,-11],[0,0,1])).toMatch(/wood/);
  expect(new Box3().setFromObject(g).max.y).toBeCloseTo(6.44);
  expect(JSON.stringify(model)).toBe(snapshot);
  expect(g.children.length).toBeLessThan(16);
  for(const item of g.children){
    const attrs=item.geometry.attributes;
    expect(attrs.position.array.every(Number.isFinite)).toBe(true);
    expect(attrs.position.count).toBe(attrs.normal.count);
    expect(attrs.position.count).toBe(attrs.uv.count);
    expect(attrs.position.count).toBe(attrs.color.count);
  }
});

test("curtains and light are presentation layers, independent of the interior view",()=>{
  const indoors=shell({interior:true});
  const outside=shell({night:true});
  expect(indoors.getObjectByName("SMK / shell / voile")).toBeUndefined();
  expect(outside.getObjectByName("SMK / shell / voile").material.emissiveIntensity).toBeGreaterThan(1);
  expect(outside.children.filter(m=>m.isPointLight)).toHaveLength(2);
  const glass=indoors.getObjectByName("SMK / shell / glazing");
  expect(glass.material.opacity).toBeLessThan(.2);
  expect(glass.castShadow).toBe(false);
  expect(glass.geometry.attributes.position.array)
    .toEqual(outside.getObjectByName("SMK / shell / glazing").geometry.attributes.position.array);
});

test("warm and cool finishes have deterministic data with separate texture lifecycles",()=>{
  const a=finishes({facade:"ivory",detail:true});
  const b=finishes({facade:"clay",wood:"walnut",trim:"black"});
  for(const key of ["render","wood","rim"])expect(a[key].color.equals(b[key].color)).toBe(false);
  expect(a.wood.map).not.toBe(b.wood.map);
  expect(a.wood.map.image.data).toBe(b.wood.map.image.data);
  expect(a.wood.bumpMap).toBe(a.wood.map);
  expect(b.wood.bumpMap).toBeNull();
});
