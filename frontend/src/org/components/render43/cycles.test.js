import {cyclesView,specification} from "./cycles";
import {initialStyle,viewpoints} from "./engine";
import {direction} from "./directions";
import {plateSize} from "./plate";
import {portfolio} from "./portfolio";

const shape=(x,y,u,v)=>[[x,y],[u,y],[u,v],[x,v]];
function house(){
  const floor={
    workspace:"Not public",cells:[{number:1,name:"secret",polygon:shape(200,200,5800,4200)}],
    objects:[{kind:"bed",cell:1,polygon:shape(330,1400,2280,2800)}]
  };
  const model={W:6000,H:3000,T:200,D:4400,top:8800,floors:[floor,floor,floor],parts:
    [0,1,2].flatMap(index=>[
      {kind:"slab",x:0,y:0,z:index*3000-200,u:6000,v:4400,w:index*3000,index},
      {kind:"window",x:2200,y:75,z:index*3000+900,u:3700,v:125,w:index*3000+2100,index}
    ])};
  const views=viewpoints(model),view=views.find(v=>v.id==="room-1-1");
  return {views,view,model,style:{...initialStyle,view:view.id}};
}

test("The interior export keeps dimensions relative to the finished floor, not room labels",()=>{
  const {model,view,style}=house(),unchanged=JSON.stringify(model);
  const s=specification(model,view,{...style,email:"forbidden"});
  expect(s.parts).toEqual([["slab",0,0,-.2,6,4.4,0],["window",2.2,.075,.9,3.7,.125,2.1],["slab",0,0,2.8,6,4.4,3]]);
  expect(s.rooms[0].items[0]).toEqual(["bed",.33,1.4,2.28,2.8]);
  expect(s.eye[2]).toBeCloseTo(1.4);
  expect(Math.hypot(...s.ray)).toBeCloseTo(1);
  expect(Math.hypot(...s.sun)).toBeCloseTo(1);
  expect(JSON.stringify(s)).not.toMatch(/secret|workspace|forbidden/);
  expect(JSON.stringify(model)).toBe(unchanged);
});

test("Style and focal length can change while the geometric study remains identical",()=>{
  const {model,view,style,views}=house();
  const a=specification(model,view,style),b=specification(model,view,{...style,turn:25,zoom:1.2,furnished:false});
  expect(a.parts).toEqual(b.parts);expect(b.fov).toBeLessThan(a.fov);
  expect(b.ray).not.toEqual(a.ray);
  expect(cyclesView(views[0],model)).toBe(false);
  expect(()=>specification(model,view,{...style,view:"entry"})).toThrow();
  expect(()=>specification(model,view,{...style,turn:NaN})).toThrow();
  expect(direction("Noyer, bordeaux")).toEqual({wood:"walnut",textile:"ivoire"});
});

test("A manual plate is explicitly labelled and cannot inherit unverified material claims",()=>{
  const bytes=new ArrayBuffer(33), header=new DataView(bytes);
  [0x89504e47,0x0d0a1a0a,13,0x49484452,1920,1200].forEach((n,i)=>header.setUint32(4*i,n));
  expect(plateSize(bytes)).toEqual({width:1920,height:1200});
  header.setUint32(20,1080);
  expect(()=>plateSize(bytes)).toThrow();
  header.setUint32(16,32000);header.setUint32(20,20000);
  expect(()=>plateSize(bytes)).toThrow();
  expect(()=>plateSize(new ArrayBuffer(33))).toThrow();
  const book=portfolio([{label:"Salon",style:initialStyle,external:true,url:"data:image/jpeg;base64,YWI="}],"SMK",true);
  expect(book).toContain("Association manuelle");
  expect(book).not.toContain("Noyer");
});

test("PNG rounding up to one pixel is accepted for retouched 16:10 images",()=>{
  const bytes=new ArrayBuffer(33),header=new DataView(bytes);
  [0x89504e47,0x0d0a1a0a,13,0x49484452,1586,992].forEach((n,i)=>header.setUint32(4*i,n));
  expect(plateSize(bytes).width).toBe(1586);
  header.setUint32(20,994);
  expect(()=>plateSize(bytes)).toThrow();
});
