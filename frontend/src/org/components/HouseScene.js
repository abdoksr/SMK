import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { makeHouse, disposeTree } from "./HouseGeometry";

// This viewer is independent of the legacy volume viewer and never changes
// the signed plan. World Y is up. Moving away from the street decreases Z.
export function mountHouse(canvas, model, onLost) {
  const renderer=new T.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true});
  const scene=new T.Scene();
  scene.background=new T.Color("#f5f2ec");
  const camera=new T.OrthographicCamera(-1,1,1,-1,.05,200);
  const controls=new OrbitControls(camera,canvas);
  controls.enablePan=false;
  controls.maxPolarAngle=Math.PI*.494;
  controls.minZoom=.55;
  controls.maxZoom=6;
  const sun=new T.DirectionalLight("#fff2df",2.07);
  sun.position.set(-12,17,9);
  sun.castShadow=true;
  Object.assign(sun.shadow.camera,{left:-16,right:16,top:16,bottom:-16,near:.1,far:55});
  sun.shadow.mapSize.set(1536,1536);
  sun.shadow.normalBias=.013;
  sun.shadow.bias=-.00018;
  sun.shadow.radius=2;
  const fill=new T.DirectionalLight("#f1f6ff",.68);
  fill.position.set(2,4,-6);
  scene.add(new T.HemisphereLight("#fffdf8","#d4bb9e",1.83),sun,fill);
  const shade=new T.Mesh(new T.PlaneGeometry(110,110),new T.ShadowMaterial({opacity:.12}));
  shade.rotation.x=-Math.PI/2;
  shade.receiveShadow=true;
  scene.add(shade);
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate=false;
  const plane=new T.Plane(new T.Vector3(0,0,-1),0);
  let house,previous,loop=0,initial=0;
  const render=()=>{if(house) renderer.render(scene,camera);};
  const resize=()=>{
    if (!house) return;
    const width=canvas.clientWidth, height=canvas.clientHeight;
    if (!width||!height) return;
    const {size}=house;
    const aspect=width/height;
    const diagonal=Math.hypot(size.x,size.y);
    const vertical=typeof previous.view==="number"?Math.hypot(diagonal,size.z):size.z+.51*diagonal;
    const half=.538*Math.max(diagonal/aspect,vertical);
    Object.assign(camera,{left:-aspect*half,right:aspect*half,top:half,bottom:-half});
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2,2000/Math.max(width,height)));
    renderer.setSize(width,height,false);
    render();
  };
  const aim=(angle,altitude,zoom=1)=>{
    const c=Math.cos(altitude);
    camera.position.set(Math.sin(angle)*c,Math.sin(altitude),Math.cos(angle)*c).multiplyScalar(60);
    camera.zoom=zoom;
    camera.updateProjectionMatrix();
    controls.removeEventListener("change",render);
    controls.update();
    controls.addEventListener("change",render);
    render();
  };
  function reset() {
    if(!previous) return;
    const v=previous.view;
    if(typeof v==="number") aim(.46,.96,1.065);
    else if(v==="section") aim(-.15,.33,1.09);
    else aim(-.50,v==="exploded"?.43:.51,1.04);
  }
  function update(options) {
    const {view,low,furniture,depth}=options;
    const changed=previous?.view!==view;
    const rebuild=changed || previous.low!==low || previous.furniture!==furniture;
    if(rebuild) {
      const next=makeHouse(model,view,low,furniture);
      if(house) {scene.remove(house.root);disposeTree(house.root);}
      house=next;
      scene.add(house.root);
      shade.position.y=-house.size.z/2-.015;
    }
    previous=options;
    plane.constant=house.size.y*(.5-depth/100);
    renderer.clippingPlanes=view==="section"?[plane]:[];
    // Removing the street side must also let light reach the section.
    renderer.shadowMap.enabled=view!=="section";
    renderer.shadowMap.needsUpdate=true;
    if(rebuild) resize();
    if(changed) reset();
    else render();
  }
  function spin(enabled) {
    cancelAnimationFrame(loop);
    if(!enabled) return;
    initial=0;
    const move=time=>{
      if(initial) {
        const arc=Math.min(90,time-initial)*.00032;
        camera.position.applyAxisAngle(camera.up,arc);
        controls.update();
      }
      initial=time;
      loop=requestAnimationFrame(move);
    };
    loop=requestAnimationFrame(move);
  }
  function dispose() {
    spin(false);
    observer.disconnect();
    canvas.removeEventListener("webglcontextlost",onLost);
    controls.dispose();
    disposeTree(scene);
    sun.shadow.dispose();
    renderer.dispose();
  }
  const observer=new ResizeObserver(resize);
  observer.observe(canvas);
  controls.addEventListener("change",render);
  canvas.addEventListener("webglcontextlost",onLost);
  return {update,reset,spin,dispose,aim,top:()=>aim(0,Math.PI/2-.0001,1.15)};
}
