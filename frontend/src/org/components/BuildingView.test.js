import { sectionData } from "./StairSection";
import { renderPrisms, orientation } from "./buildingRenderer";

const floors = [0,1,2].map(()=>({level:{stairs:{
  floor_height_mm:3000,going_mm:280,run_mm:2240,landing_mm:1000,risers:18,
}}}));
const values={target:"2100",slab:"210",flight:"305",landing:"250",ceiling:"2400"};

test("two separate routes and no clearance claim with missing geometry",()=>{
  const lower=sectionData(floors,0,values);
  expect(lower.steps).toHaveLength(19);
  expect(lower.low.clear).toBe(2695);
  expect(lower.steps[9].z).toBe(1500);
  expect(lower.steps[18].z).toBe(3000);
  expect(lower.pass).toBe(true);
  expect(sectionData(floors,0,{...values,flight:""}).complete).toBe(false);
  expect(sectionData(floors,1,{...values,ceiling:""}).complete).toBe(false);
  expect(sectionData(floors,0,{...values,slab:"3000"}).complete).toBe(false);
  const last=sectionData(floors,1,{...values,ceiling:"1900"});
  expect(last.pass).toBe(false);
  expect(last.low.clear).toBe(1900);
  expect(last.low.number).toBe(18);
});

test("minimum includes the soffit over the half landing",()=>{
  const result=sectionData(floors,0,{...values,landing:"960"});
  expect(result.low.kind).toBe("landing");
  expect(result.low.clear).toBe(2040);
  expect(result.pass).toBe(false);
});

test("actual occlusion, change of viewpoint, floor selection and wall cut",()=>{
  const square=[[0,0],[4000,0],[4000,4000],[0,4000]];
  const slab={kind:"slab",index:0,polygon:square,z:-200,height:200};
  const wall={kind:"wall",index:0,polygon:[[400,500],[3000,500],[3000,700],[400,700]],z:0,height:2800};
  const model=[slab,wall,{...slab,index:1,z:2800}];
  function image(elements,view=orientation,level=-1,spread=false,cut=false) {
    const data=new Uint8ClampedArray(160*100*4);
    renderPrisms({canvas:{width:160,height:100},createImageData:()=>({data}),putImageData:()=>{}},{elements},view,level,spread,cut);
    expect(new Set(data).size).toBeGreaterThan(5);
    return data.join(",");
  }
  const all=image(model);
  expect(image(model.slice().reverse())).toEqual(all);
  expect(image(model,{...orientation,azimuth:60})).not.toEqual(all);
  expect(image(model,orientation,-1,true)).not.toEqual(all);
  expect(image(model,orientation,0)).not.toEqual(all);
  expect(image(model,orientation,0,false,true)).not.toEqual(image(model,orientation,0));
});
