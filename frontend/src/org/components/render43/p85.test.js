import {PerspectiveCamera, Vector3} from "three";
import {passage} from "./passage";
import {modelViews,datum,modelPose} from "./maquette";
import {initialStyle} from "./engine";
import {seriesViews} from "./series";
import {exteriorSpec} from "./cycles";
import {restore} from "./memory";
import {sameCamera} from "./review";
import {displayBoxes} from "../levelVolume";
const rect=(x,y,u,v)=>[[x,y],[u,y],[u,v],[x,v]];
function study(clear=800){
  const level={stairs:{box:[200,200,1250,1800]}};
  const cells=[
    {number:1,role:"entry",label:[1500,3300],polygon:rect(200,1900,3800,3800)},
    {number:2,role:"living",label:[3150,800],polygon:rect(1250,200,3800,1800)}];
  const openings=[{kind:"door",a:1,b:0,box:[1000,3800,2000,4000],clear:900},
    {kind:"door",a:1,b:2,box:[2200,1800,3100,1900],clear}];
  const parts=[{kind:"partition",index:0,x:200,y:1800,u:2200,v:1900,z:0,w:2800},
    {kind:"partition",index:0,x:3100,y:1800,u:3800,v:1900,z:0,w:2800}];
  return {W:4000,D:4000,H:3000,T:200,crown:6450,parts,firstFlight:700,floors:[{level,cells,openings,objects:[]}]};
}
test("Each route follows contiguous orthogonal clear samples and respects both jambs",()=>{
  const m=study(),before=JSON.stringify(m);
  const a=passage(m,0,750),room=a.spaces[1];
  expect(room.length).toBeGreaterThan(0);
  expect(room.route[0]).toEqual(a.origin);
  room.route.forEach(([x,y],i)=>{
    if(i>0)expect(Math.abs(x-room.route[i-1][0])+Math.abs(y-room.route[i-1][1])).toBe(a.step);
    if(y>1425&&y<2275)expect(x>=2625&&x<=2675).toBe(true);
    expect(x%a.step+y%a.step).toBe(0);
  });
  expect(passage(m,0,900).spaces[1].length).toBeNull();
  expect(passage(study(590),0,600).spaces[1].length).toBeNull();
  expect(JSON.stringify(m)).toBe(before);
});
test("The no-furniture comparison keeps guards and the stair void blocked",()=>{
  const m=study(),obj={kind:"sofa",polygon:rect(1750,1900,3450,2400)};
  m.floors[0].objects.push(obj);
  expect(passage(m,0,600,true).spaces[1].length).toBeNull();
  expect(passage(m,0,600,false).spaces[1].length).toBeGreaterThan(0);
  obj.kind="guardrail";
  expect(passage(m,0,600,false).spaces[1].length).toBeNull();
});
test("Missing source or unsupported probe produces no result",()=>{
  const m=study();expect(passage(m,0,0)).toBeNull();
  m.floors[0].openings.shift();expect(passage(m,0,600)).toBeNull();
  expect(passage({...m,W:5000000},0)).toBeNull();
});
test.each([["x",700],["y",2000]])("Cut %s matches the sheet reference and keeps only the retained side",(axis,offset)=>{
  const m=study(),view=modelViews(m).find(v=>v.axis===axis);
  expect(datum(m,view,{}).offset).toBe(offset);
  expect(datum(m,view,{cut:325}).offset).toBe(1300);
  const clipped=displayBoxes(m,{mode:"slice",axis,offset:1850,storey:-1});
  expect(clipped.length).toBeGreaterThan(0);
  for(const p of clipped)expect(p[axis]).toBeGreaterThanOrEqual(1850);
});
test("All model cameras frame every retained corner in portrait and long footprints",()=>{
  for(const [W,D] of [[8100,11500],[18600,7700]]){
    const m={...study(),W,D};
    for(const view of modelViews(m)){
      const cam=new PerspectiveCamera(40,1.6,.045,600);
      modelPose(cam,m,view,initialStyle);
      for(const x of [view.axis==="x"?700:0,W])for(const y of [view.axis==="y"?D/2:0,D])
        for(const z of [-200,view.axis?m.crown:1650]){
          const v=new Vector3(x/1000,z/1000,-y/1000).project(cam);
          expect(Math.max(Math.abs(v.x),Math.abs(v.y),Math.abs(v.z))).toBeLessThan(1);
        }
    }
  }
});
test("Saved positions persist only in their study and cannot masquerade as an exterior render",()=>{
  const m=study(),views=modelViews(m);
  const style={...initialStyle,view:"section-x",cut:350};
  const read=s=>restore(JSON.stringify({format:"SMK-CAMERA-43",style:{...style,...s}}),views);
  expect(read({probe:600,roomNo:3})).toEqual(style);
  expect(read({view:"model-0",probe:750,roomNo:2})).toEqual({...initialStyle,view:"model-0",probe:750,roomNo:2});
  expect(()=>read({cut:-1})).toThrow();
  expect(()=>read({view:"model-0",probe:400})).toThrow();
  expect(sameCamera(style,{...style,cut:450})).toBe(false);
  expect(seriesViews(m,views,[{style}])).toEqual([]);
  expect(()=>exteriorSpec(m,views[1],style)).toThrow();
});
