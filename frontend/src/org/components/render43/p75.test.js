import {BoxGeometry,Mesh,PerspectiveCamera,PlaneGeometry,Vector3} from "three";
import {reflectLens,reflectingSurface} from "./reflection";
import {diningZone} from "./dining";
import {initialStyle} from "./engine";
import {seriesViews,seriesPackage} from "./series";

test.each([0,.27])("A reflected view preserves the projected point on the reflective plane at shift %s",shift=>{
  const camera=new PerspectiveCamera(60,1.6,.02,150);
  camera.position.set(1,2.1,4);
  camera.lookAt(0,1.42,0);
  camera.projectionMatrix.elements[9]=shift;
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  for(const n of [new Vector3(0,0,1),new Vector3(0,1,0),new Vector3(1,0,0)]){
    const lens=new PerspectiveCamera();
    const p=new Vector3(.3,1,.6);
    p.addScaledVector(n,-n.dot(p));
    expect(reflectLens(camera,n,p,lens)).toBe(true);
    expect(lens.position.dot(n)).toBeCloseTo(-camera.position.dot(n),5);
    const a=p.clone().project(camera),b=p.clone().project(lens);
    expect(a.x).toBeCloseTo(-b.x,5);expect(a.y).toBeCloseTo(b.y,5);
    expect(p.clone().addScaledVector(n,.08).project(lens).z).toBeGreaterThan(-1);
    expect(p.clone().addScaledVector(n,-.08).project(lens).z).toBeLessThan(-1);
  }
});
test("Invalid surfaces are excluded. The reflecting plane uses the actual mesh coordinate.",()=>{
  const mesh=new Mesh(new PlaneGeometry(.685,1).translate(1,1.6,2));
  expect(reflectingSurface(mesh,false).point.z).toEqual(2);
  expect(reflectingSurface(new Mesh(new BoxGeometry()),false)).toBeNull();
  const camera=new PerspectiveCamera();
  expect(reflectLens(camera,new Vector3(0,1,0),new Vector3(),new PerspectiveCamera())).toBe(false);
});
test("The dining rug stays clear of doorways, and wall art requires continuous solid backing",()=>{
  const room={l:.2,r:7.093,f:-4.13,b:-.2,alt:0,index:0};
  const table={x:1.9,z:-1.65,w:1.8,d:.75,l:1,r:2.8,f:-2.025,b:-1.275};
  const wall={index:0,x:0,u:200,y:200,v:4100,z:0,w:2800,kind:"wall"};
  const a=diningZone(room,{parts:[wall]},table);
  expect(a.art.x).toBe(.2);expect(a.rug).toBe(true);
  const fragments=[{...wall,v:920},{...wall,y:1820},{...wall,kind:"door",y:920,v:1820,u:550}];
  const b=diningZone(room,{parts:fragments},table);
  expect(b.art).toBeUndefined();expect(b.rug).toBe(false);
});
const views=[{id:"entry"},{id:"room-0-5",eye:[0,1,2]}];
const model={floors:[{objects:[{kind:"basin",cell:5}]}],D:8800,allowance:{east:0}};
const row={style:{...initialStyle,title:"private",address:"secret"},url:"data:photo"};
test("Only compatible local cameras enter the private series. Ignore even preapproved AI plates.",()=>{
  const room={...row,style:{...row.style,view:"room-0-5"}};
  const valid=seriesViews(model,views,[row,{...row,external:true},{...room,ai:true},
    {...room,style:{...room.style,furnished:false}},room,{style:{...row.style,pool:true}}]);
  expect(valid).toHaveLength(2);
  expect(valid[1].view.id).toBe("room-0-5");
  expect(JSON.stringify(valid)).not.toMatch(/secret|private|photo/);
});
test("Series limits and resolution profiles are checked before any I/O",async()=>{
  for(const [rows,profile] of [[[row],"invalid"],[Array(7).fill(row),"proof"],[[],"print"]]){
    await expect(seriesPackage(null,model,views,rows,profile)).rejects.toThrow("series");
  }
});
