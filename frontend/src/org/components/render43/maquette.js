import * as T from "three";
import {displayBoxes} from "../levelVolume";
import {studyFurniture} from "./interior";
import {fittings} from "./interiorGeometry";
import {interiorMaterials} from "./interiorMaterials";
import {passage} from "./passage";

export function modelViews(m){
  if(!m.parts?.length||!m.firstFlight)return [];
  return [...m.floors.map((_,index)=>({id:"model-"+index,study:true,index,
    fr:"Maquette · "+(index?"R+"+index:"RDC"),en:"Model · "+(index?"L"+index:"Ground")})),
    {id:"section-x",study:true,axis:"x",fr:"Coupe A–A · Escalier",en:"Section A–A · Stairs"},
    {id:"section-y",study:true,axis:"y",fr:"Coupe B–B · Traversée",en:"Section B–B · Cross section"}];
}

export function datum(m,view,state){
  const limit=view.axis==="x"?m.W:m.D;
  const nominal=view.axis==="x"?m.firstFlight:Math.round(m.D/2);
  return {limit,nominal,offset:state.cut!=null?Math.round(limit*state.cut/1000):nominal};
}

export function modelPose(camera,m,view,state,delta=0){
  const {axis,index}=view,{offset}=datum(m,view,state);
  const x0=axis==="x"?offset:0,y0=axis==="y"?offset:0;
  const h=axis?m.crown:1650,z=axis?0:index*m.H;
  const centre=new T.Vector3((m.W+x0)/2000,(z+h*.47)/1000,-(m.D+y0)/2000);
  const angle=(state.turn+delta+(axis==="x"?-110:axis?17:18))*Math.PI/180;
  const pitch=T.MathUtils.clamp((axis?13:60)+state.tilt,4,89)*Math.PI/180;
  const sight=new T.Vector3(Math.sin(angle)*Math.cos(pitch),Math.sin(pitch),Math.cos(angle)*Math.cos(pitch));
  const across=new T.Vector3().crossVectors(new T.Vector3(0,1,0),sight).normalize();
  const up=new T.Vector3().crossVectors(sight,across);
  camera.fov=20; camera.aspect=1.6;
  const tangent=Math.tan(camera.fov*Math.PI/360);
  let distance=0;
  for(const x of [x0,m.W])for(const y of [y0,m.D])for(const k of [-200,h]){
    const a=new T.Vector3(x*.001,(z+k)*.001,-y*.001).sub(centre);
    const reach=Math.max(Math.abs(up.dot(a)),Math.abs(across.dot(a))/camera.aspect);
    distance=Math.max(distance,sight.dot(a)+reach*1.12/tangent);
  }
  camera.position.copy(centre).addScaledVector(sight,distance);
  camera.lookAt(centre);camera.fov=2*Math.atan(tangent/state.zoom)*180/Math.PI;
  camera.updateProjectionMatrix();camera.updateMatrixWorld();
}

const tone={frame:"dark",door:"wood",window:"glass",stair:"oak",wall:"stucco",partition:"stucco",
  slab:"stone",parapet:"stucco",roof:"stone",linen:"cloth",cushion:"rust",ceramic:"milk",wood:"wood"};

// The first point is the hinge, every subsequent point lies on the
// authored latch arc. Never infer handedness from the camera or the wall.
export function modelDoor(g,door,z){
  const swing=door.swing;
  if(door.kind!=="door"||door.sliding||!swing||swing.length<3)return;
  const [x,y]=swing[0],[u,v]=swing.at(-1),h=z/1000;
  const width=Math.hypot(u-x,v-y);
  if(width<=10)return;
  const turn=Math.atan2(v-y,u-x);
  g.box("wood",(x+u)/2000,h+.603,-(y+v)/2000,width*.001,1.19,.035,0,turn);
  g.cone("brass",x/1000,h+1.201,-y/1000,.034,.034,.022);
  g.box("metal",(.09*x+.91*u)/1000,h+.996,-(.09*y+.91*v)/1000,.04,.04,.155,0,turn);
  // Follow the CAD arc using short alternating strokes, below the path layer.
  // Leave the guide off if all we have is the three control points.
  if(swing.length<6)return;
  for(let i=1;i<swing.length-1;i+=2){
    const [a,b]=swing[i],[c,d]=swing[i+1];
    g.box("swing",(a+c)/2000,h+.018,-(b+d)/2000,Math.hypot(c-a,d-b)/1000,.002,.021,0,Math.atan2(d-b,c-a));
  }
}

export function buildModel(scene,m,view,state,small){
  const {axis,index}=view,{offset}=datum(m,view,state);
  const other=interiorMaterials(state),swatches={};
  const paint={swing:0xa04424,stone:0xc9ae96,cut:0x58372d,cap:0x956447,glass:0x97c0c4,paper:0xe9e1d1,
    route:0x308b78,node:0xffbb4e,stroke:0xfff2d4};
  const g=fittings(scene,k=>{
    if(!paint[k])return other(k);
    if(!swatches[k])swatches[k]=new T.MeshStandardMaterial({color:paint[k],roughness:.83,
      ...(k==="glass"?{transparent:true,opacity:.32,depthWrite:false}:{})});
    return swatches[k];
  });
  const z=axis?0:index*m.H;
  const box=(key,x,y,lo,u,v,hi)=>{
    if(x>=u||y>=v||lo>=hi)return;
    g.box(key,(x+u)/2000,(lo+hi)/2000,-(y+v)/2000,(u-x)/1000,(hi-lo)/1000,(v-y)/1000);
  };
  const boxes=displayBoxes(m,{mode:axis?"slice":"model",axis,offset,storey:axis?-1:index,furnished:!!axis&&state.furnished});
  for(const p of boxes){
    const {x,y,u,v,kind,edge}=p;
    const hi=axis?p.w:Math.min(p.w,z+1250);
    if(hi<=p.z||(!axis&&kind==="door"))continue;
    const isWall=kind==="wall"||kind==="partition";
    box(tone[kind]||"stucco",x,y,p.z,u,v,hi);
    if(!axis&&isWall&&hi===z+1250)box("cut",x,y,hi,u,v,hi+3);
    if(edge&&(isWall||["roof","slab","parapet","stair"].includes(kind))){
      if(axis==="x")box("cut",x-3,y,p.z,x,v,hi);
      else box("cut",x,y-3,p.z,u,y,hi);
    }
    if(kind==="slab"){
      const l=Math.max(m.T,x),r=Math.min(m.W-m.T,u),b=Math.max(m.T,y),t=Math.min(m.D-m.T,v);
      if(r>l&&t>b)g.floor(state.floor,(l+r)/2000,hi*.001+.004,-(t+b)/2000,(r-l)*.001,(t-b)*.001,1.77);
    }
    if(kind==="stair"&&p.w<=hi)box("cap",x,y,hi,u,v,hi+9);
  }
  if(!axis){
    // Draw the opening leaves in plan at their authored open position.
    for(const door of m.floors[index].openings||[])modelDoor(g,door,z);
    for(const o of m.floors[index].objects||[]){
      if(o.kind!=="guardrail")continue;
      const xs=o.polygon.map(p=>p[0]),ys=o.polygon.map(p=>p[1]);
      const l=Math.min(...xs),b=Math.min(...ys),r=Math.max(...xs),t=Math.max(...ys);
      box("wood",l,b,z+955,r,t,z+1010);
      const n=Math.ceil(Math.max(t-b,r-l)/130);
      for(let j=0;j<=n;j++){
        const x=l+22+(r-l-44)*j/n,y=b+22+(t-b-44)*j/n;
        box("dark",x-12,y-12,z,x+12,y+12,z+955);
      }
    }
    if(state.furnished)studyFurniture(g,m,index,state.detail);
    const scan=state.probe&&passage(m,index,state.probe,state.furnished);
    if(scan){
      const size=scan.step;
      for(const [x,y,w] of scan.spans)box("route",x-size/2,y-size/2,z+20,x+w-size/2,y+size/2,z+23);
      const target=scan.spaces.find(s=>s.number===state.roomNo);
      if(target?.route.length){
        for(const [x,y] of target.route)box("stroke",x-28,y-28,z+24,x+28,y+28,z+32);
        for(const [x,y] of [scan.origin,target.route.at(-1)])g.cone("node",x*.001,z*.001+.047,-y*.001,.146,.146,.036);
      }
      g.cone("node",scan.origin[0]*.001,z*.001+.083,-scan.origin[1]*.001,.069,.069,.04);
    }
  }
  g.finish();
  scene.background=new T.Color(0xeadfcd);
  // Exclude the display ground from the exported scene.
  const ground=new T.Mesh(new T.PlaneGeometry(2400,2400),new T.MeshStandardMaterial({color:0xf6f2e9,roughness:1}));
  ground.name="SMK / study / paper";ground.rotation.x=-Math.PI*.5;ground.position.y=z*.001-.215;
  ground.receiveShadow=true;scene.add(ground);
  const mid=new T.Vector3(m.W/2000,z*.001+(axis?m.crown/2000:.52),-m.D/2000);
  const key=new T.DirectionalLight(0xffefd7,2.7);
  const az=state.azimuth*Math.PI/180;
  key.position.copy(mid).add(new T.Vector3(Math.cos(az)*-9,axis?10:17,Math.sin(az)*10));
  key.castShadow=true;key.target.position.copy(mid);
  const reach=Math.hypot(m.W,m.D,axis?m.crown:1400)*.00057;
  Object.assign(key.shadow.camera,{left:-reach,right:reach,bottom:-reach,top:reach,near:.1,far:80});
  key.shadow.camera.updateProjectionMatrix();
  const resolution=small||!state.detail?1024:2048;
  key.shadow.mapSize.set(resolution,resolution);
  key.shadow.normalBias=.012;key.shadow.bias=-.00015;key.shadow.radius=3;
  scene.add(key,key.target,new T.HemisphereLight(0xfffbf4,0xe9e0db,1.76));
}
