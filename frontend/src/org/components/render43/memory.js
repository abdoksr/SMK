import {palette} from "./directions";

// Keep only portable artistic settings, never coordinates or project identifiers.
// The engine recomputes a safe position for the same room in the new revision.
const bounds={turn:[-360,360],tilt:[-18,35],zoom:[.7,2.4],azimuth:[0,359],exposure:[.6,1.5]};
export function restore(raw,views){
  if(typeof raw!=="string"||raw.length>6144)throw Error("size");
  const parsed=JSON.parse(raw);
  if(parsed?.format!=="SMK-CAMERA-43")throw Error("format");
  const o=parsed.style;
  if(!views.some(v=>v.id===o?.view))throw Error("view");
  const style={view:o.view};
  for(const [key,allowed] of Object.entries(palette)){
    if(key==="bath"&&o[key]===undefined){style.bath="jade";continue;}
    if(!allowed.some(a=>a[0]===o[key]))throw Error("option");
    style[key]=o[key];
  }
  for(const [key,[a,b]] of Object.entries(bounds)){
    if(!Number.isFinite(o[key])||o[key]<a||o[key]>b)throw Error("range");
    style[key]=o[key];
  }
  for(const key of ["furnished","detail"]){
    if(typeof o[key]!=="boolean")throw Error("boolean");
    style[key]=o[key];
  }
  if(o.pool!==undefined&&typeof o.pool!=="boolean")throw Error("pool");
  style.pool=o.pool===true&&style.garden!=="none";
  const view=views.find(v=>v.id===style.view);
  if(view.study){
    if(view.axis&&o.cut!=null){
      if(!Number.isInteger(o.cut)||o.cut<5||o.cut>995)throw Error("cut");
      style.cut=o.cut;
    }else if(!view.axis&&o.probe){
      if(![600,750,900].includes(o.probe))throw Error("probe");
      style.probe=o.probe;
      if(Number.isInteger(o.roomNo)&&o.roomNo>0&&o.roomNo<1000)style.roomNo=o.roomNo;
    }
  }
  return style;
}
export function cameraFile(style){
  return new Blob([JSON.stringify({format:"SMK-CAMERA-43",style})],{type:"application/json"});
}
