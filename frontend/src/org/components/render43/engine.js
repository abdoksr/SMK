import {modelViews,modelPose,buildModel} from "./maquette";
import {reflectionPass} from "./reflection";
import {contactPass} from "./contact";
import * as T from "three";
import {buildShell} from "./shell";
import {buildInterior,interiorViews} from "./interior";
import {buildGarden} from "./garden";
import {illuminate} from "./light";

export const clamp=(n,l,h)=>Math.max(l,Math.min(n,h));
const rad=Math.PI/180;
export const resetLens={turn:0,tilt:0,zoom:1};
export const initialStyle={bath:"jade",facade:"rose",trim:"bronze",wood:"walnut",textile:"ivoire",floor:"marble",garden:"riad",
  pool:false,furnished:true,detail:true,time:"honey",azimuth:55,exposure:1,view:"entry",...resetLens};

export function viewpoints(model){
  return [
    {id:"entry",fr:"Entrée",en:"Entrance"},
    {id:"street",fr:"Depuis la rue",en:"Street view"},
    {id:"back",fr:"Façade arrière",en:"Rear elevation"},
    {id:"sky",fr:"Vue aérienne",en:"Aerial view"},
    ...interiorViews(model), ...modelViews(model)
  ];
}

export function pose(camera,m,view,o,delta=0){
  camera.near=view.cutNear||.045;
  if(view.study)return modelPose(camera,m,view,o,delta);
  camera.aspect=1.6;
  let shift=0,pan=0;
  if(view.eye){
    camera.position.fromArray(view.eye);
    shift=view.shift||0;
    const dir=new T.Vector3().fromArray(view.target).sub(camera.position);
    const a=rad*(o.turn+delta), tilt=Math.atan2(dir.y,Math.hypot(dir.x,dir.z))+rad*o.tilt;
    if(view.cutNear){
      // A section pans on the sensor, never through an adjacent wall.
      pan=clamp(-a,-.63,.63);
      shift+=clamp(tilt,-.49,.49);
    }else{
      dir.applyAxisAngle(new T.Vector3(0,1,0),a);
      dir.y=Math.hypot(dir.x,dir.z)*Math.tan(clamp(tilt,-1.23,1.23));
    }
    camera.lookAt(dir.add(camera.position));
    camera.fov=clamp((view.fov+5)/o.zoom,25,90);
  }else{
    const w=m.W/1000,d=m.D/1000,h=m.top/1000+.64;
    const north=m.parts.some(p=>p.kind==="door"&&p.index===0&&p.v>m.D-m.T);
    const sky=view.id==="sky",angle=({street:0,entry:22,sky:-30,back:199})[view.id];
    const a=rad*((north?0:180)+angle+o.turn+delta);
    const radius=Math.max(w,d,h)*2.19;
    const height=sky?h*1.93:2.4;
    const y=height+o.tilt*Math.max(h,w)*.032;
    const eye=clamp(y,1.05,3*h);
    camera.position.set(w/2+radius*Math.sin(a),eye,-d/2-radius*Math.cos(a));
    const target=h*.505;
    const level=eye<h;
    camera.lookAt(w/2,level?eye:target,-d/2);
    camera.fov=clamp((sky?42:40)/o.zoom,14,76);
    if(level)shift=(target-eye)/radius/Math.tan(camera.fov*rad*.5);
  }
  camera.updateProjectionMatrix();
  // Shift the sensor instead of pitching a street camera. Vertical edges stay parallel.
  camera.projectionMatrix.elements[8]=pan;
  camera.projectionMatrix.elements[9]=shift;
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
}

function clear(group){
  const resources=new Set();
  group.traverse(o=>{
    if(o.shadow)resources.add(o.shadow);
    if(o.geometry)resources.add(o.geometry);
    for(const m of [].concat(o.material||[])){
      for(const value of Object.values(m))if(value?.isTexture)resources.add(value);
      resources.add(m);
    }
  });
  group.clear();
  resources.forEach(o=>o.dispose());
}

export function createStudio(canvas,model){
  const context=canvas.getContext("webgl2",{antialias:true,alpha:false,powerPreference:"high-performance"});
  if(!context)throw Error("webgl2");
  const renderer=new T.WebGLRenderer({canvas,context,alpha:false,antialias:true});
  renderer.toneMapping=T.ACESFilmicToneMapping;
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate=false;
  renderer.setPixelRatio(1);
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(42,1.6,.045,600);
  const small=window.innerWidth<740;
  const views=viewpoints(model);
  const groups={}, signatures={};
  let study=null,stamp=null,visible=scene;
  let done=false,contact=null,reflection=null;
  function set(key,signature,builder){
    const value=JSON.stringify(signature);
    if(signatures[key]===value)return;
    const group=groups[key]||(groups[key]=new T.Group());
    clear(group);
    if(!group.parent)scene.add(group);
    builder(group);
    signatures[key]=value;
    renderer.shadowMap.needsUpdate=true;
  }
  function draw(state,width,delta=0,final=true){
    if(done||context.isContextLost())throw Error("context");
    const view=views.find(v=>v.id===state.view)||views[0];
    if(view.study){
      const id=JSON.stringify([view.id,state.floor,state.wood,state.textile,state.bath,state.furnished,state.detail,
        state.azimuth,state.cut,state.probe,state.roomNo]);
      if(id!==stamp){
        if(study)clear(study);
        study=new T.Scene();
        buildModel(study,model,view,state,small);
        stamp=id;
        renderer.shadowMap.needsUpdate=true;
      }
      visible=study;
      pose(camera,model,view,state,delta);
      renderer.toneMappingExposure=.97*state.exposure;
      const w=Math.ceil(width/16)*16;
      if(canvas.width!==w)renderer.setSize(w,w*.625,false);
      if(final&&state.detail){
        contact=contact||contactPass(renderer,camera);
        if(contact)return contact.render(study,false);
      }
      renderer.render(study,camera);
      return;
    }
    visible=scene;
    const o={...state,room:view.eye?(view.room||view.id):null,interior:!!view.eye,night:state.time==="night"||state.time==="dusk"};
    set("garden",[o.garden,o.pool,o.night,o.detail,o.interior],g=>buildGarden(g,model,o));
    set("house",[o.facade,o.wood,o.trim,o.detail,o.night,o.interior,view.cutDoor],
      g=>buildShell(g,model,{...o,cutDoor:view.cutDoor}));
    set("inside",[o.room,o.bath,o.floor,o.furnished,o.textile,o.wood,o.time,o.detail],g=>buildInterior(g,model,o));
    set("light",[o.time,o.azimuth,o.interior,o.garden],g=>{
      scene.environment?.dispose();
      illuminate(g,model,{...o,exposure:1},scene,renderer,small);
      g.userData.ev=renderer.toneMappingExposure;
    });
    renderer.toneMappingExposure=groups.light.userData.ev*o.exposure;
    pose(camera,model,view,o,delta);
    const w=Math.ceil(width/16)*16;
    if(canvas.width!==w)renderer.setSize(w,w*.625,false);
    if(final&&o.detail&&(!small||w<=1280)){
      contact=contact||contactPass(renderer,camera);
      if(contact){
        const surface=o.interior?groups.inside.getObjectByName("SMK / interior / silver"):
          o.pool&&groups.garden.getObjectByName("SMK Basin");
        let reset;
        if(surface){
          reflection=reflection||reflectionPass(renderer,small);
          reset=reflection.prepare(scene,camera,surface,!o.interior,w,o.night);
        }
        try{contact.render(scene,o.interior);}finally{reset?.();}
        return;
      }
    }
    renderer.render(scene,camera);
  }
  function destroy(){
    if(done)return;
    done=true;
    clear(scene);
    if(study)clear(study);
    scene.environment?.dispose();
    reflection?.dispose();
    contact?.dispose();
    renderer.dispose();
  }
  async function exportScene(){
    const {glb}=await import(/* webpackChunkName: "smk-scene-glb" */ "./exportScene");
    if(done)throw Error("closed");
    return glb(visible,camera);
  }
  return {draw,views,destroy,exportScene};
}
