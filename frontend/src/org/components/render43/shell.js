import { BoxGeometry, BufferGeometry, Float32BufferAttribute, Mesh, PointLight } from "three";
import {roseReveal,blindReliefs} from "./rose";
import { finishes } from "./materials";

// Use the original plan convention (+X east, +Y north, +Z up, mm) throughout.
// Only the final geometry writer converts to THREE (+X east, +Y up, -Z north, m).
// One indexed mesh per finish keeps the mobile draw count independent of details.
const cube=new BoxGeometry();
function writer(group,materials) {
  const batches=new Map();
  function box(mat,x,y,z,u,v,w,shade=1) {
    if(!(x<u&&y<v&&z<w))return;
    const {position,normal}=cube.attributes;
    for(let i=0;i<24;i+=4) {
      const nx=normal.getX(i),ny=-normal.getZ(i),nz=normal.getY(i);
      const key=typeof mat==="function"?mat(nx,ny,nz):mat;
      if(!batches.has(key))batches.set(key,{position:[],normal:[],uv:[],color:[],index:[]});
      const b=batches.get(key),base=b.position.length/3;
      for(let j=i;j<i+4;j++) {
        const a=position.getX(j)>0?u:x;
        const c=position.getY(j)>0?w:z;
        const d=position.getZ(j)>0?y:v;
        b.position.push(a*.001,c*.001,-d*.001);
        b.normal.push(nx,nz,-ny);
        b.uv.push((nx?d:a)*.001,(nz?d:c)*.001);
        const tone=shade*(nz<0?.84:1);
        b.color.push(tone,tone,tone);
      }
      for(let j=0;j<6;j++)b.index.push(base+cube.index.getX(i*1.5+j)-i);
    }
  }
  function finish() {
    for(const [key,b] of batches){
      const shape=new BufferGeometry();
      for(const field of ["position","normal","uv","color"]){
        shape.setAttribute(field,new Float32BufferAttribute(b[field],field==="uv"?2:3));
      }
      shape.setIndex(b.index);
      const mesh=new Mesh(shape,materials[key]);
      mesh.name="SMK / shell / "+key;
      mesh.castShadow=key!=="glazing"&&key!=="light";
      mesh.receiveShadow=key!=="glazing";
      group.add(mesh);
    }
  }
  return {box,finish};
}

// Each opening is drawn along its own span. "out" is positive towards
// the street and zero on the exterior plane, irrespective of orientation.
function plane(box,along,origin,sign) {
  return (key,a,b,z,w,inside,out,shade)=>{
    const y=origin+sign*inside,v=origin+sign*out;
    const lo=Math.min(y,v),hi=Math.max(y,v);
    if(along)box(key,a,lo,z,b,hi,w,shade);
    else box(key,lo,a,z,hi,b,w,shade);
  };
}

function panel(p,model) {
  const along=p.u-p.x>p.v-p.y;
  const mid=along?(p.y+p.v)/2:(p.x+p.u)/2;
  const span=along?model.D:model.W;
  const outer=mid<model.T||mid>span-model.T;
  const sign=mid<span/2?-1:1;
  const origin=outer?(sign>0?span:0):mid;
  const side=along?(sign>0?"north":"south"):(sign>0?"east":"west");
  return {along,mid,outer,sign,origin,side,a:along?p.x:p.y,b:along?p.u:p.v,
    inset:(mid-origin)*sign,kind:p.kind,z:p.z,w:p.w,index:p.index};
}

// A thin glass pane and operable frame are centred on the original infill.
// Reveals and sunshades sit outside the clear bay. No hole is cut in the model.
function windowBay(draw,{a,b,z,w,inset:q,left,right},options,T){
  const n=Math.max(1,Math.ceil((b-a)/1300)),pitch=(b-a)/n;
  const jamb=48;
  for(let i=0;i<=n;i++){
    const x=a+i*pitch;
    draw("rim",Math.max(x-jamb/2,a),Math.min(x+jamb/2,b),z,w,q-38,q+38);
  }
  for(const height of [z,w-jamb])draw("rim",a,b,height,height+jamb,q-38,q+38);
  draw("glazing",a,b,z+jamb,w-jamb,q-6,q+6);
  // Only an exterior render gets a drawn sun curtain. An indoor camera
  // always has a clear line of sight to the actual garden.
  if(!options.interior){
    const folds=options.detail?Math.ceil((b-a)/87):6;
    const step=(b-a)/folds;
    for(let i=0;i<folds;i++){
      if(!options.night && i>=folds*.18 && i<folds*.82)continue;
      const tone=.86+.14*Math.sin(i*2.7);
      draw("voile",a+i*step,a+(i+1)*step,z,w,-T-98,-T-86+6*(i%2),tone);
    }
  }
  if(options.facade==="rose")return;
  const x=a-Math.min(left,125),u=b+Math.min(right,125);
  draw("limestone",x,u,z-90,z,0,180);
  draw("limestone",x,u,w,w+150,0,365);
  draw("limestone",x,a,z,w,0,139);
  draw("limestone",b,u,z,w,0,139);
  draw("rim",x+12,u-12,w-4,w+24,139,357);
  // A fixed strip of slatted timber sits beside the reveal, never across it.
  const shutter=right>left ? Math.min(right-165,420) : Math.min(left-165,420);
  if(shutter>155){
    const l=right>left?u:x-shutter;
    draw("rim",l,l+shutter,z-90,w+150,0,36);
    const count=Math.floor(shutter/65),step=shutter/count;
    for(let i=0;i<count;i++){
      const blade=l+(i+.17)*step;
      draw("wood",blade,blade+step*.67,z-78,w+137,36,110,.88+Math.sin(i)*.08);
    }
    draw("limestone",l,l+shutter,w,w+150,110,365);
    draw("limestone",l,l+shutter,z-90,z,110,180);
  }
  if(options.detail){
    draw("wood",a,b,w-10,w,q+42,265);
    for(let i=0;i<n;i++){
      const start=a+i*pitch;
      draw("rim",start+29,start+43,z+jamb,w-jamb,q-29,q+31);
      draw("rim",start+pitch-43,start+pitch-29,z+jamb,w-jamb,q-29,q+31);
    }
    draw("limestone",a-25,b+25,z-37,z,-T-52,q-42);
    draw("base",a,b,z-150,z-133,0,8);
  }
}

function door(draw,{a,b,z,w,inset:q,outer,left,right,index,along,mid},options,sconce){
  draw("wood",a+32,b-32,z,w-28,q-23,q+23);
  draw("rim",a,a+37,z,w,q-40,q+40);
  draw("rim",b-37,b,z,w,q-40,q+40);
  draw("rim",a+37,b-37,w-34,w,q-40,q+40);
  const x=a+140;
  if(outer&&options.facade==="rose"){
    // Flush battens and pull remain inside the entrance opening, including
    // when the declared setback rules out any applied façade relief.
    for(let i=a+75;i<b-52;i+=82)draw("recess",i,i+5,z+15,w-36,q+23,q+26);
    for(const h of [z+704,z+1424])draw("brass",x,x+24,h,h+24,q+23,q+66);
    draw("brass",x,x+24,z+564,z+1580,q+62,q+86);
    return;
  }
  if(!outer){
    // The casing and lever project past the cut wall. Only suppress that
    // opening’s applied trim, keeping the authored leaf and every other bay.
    const cut=options.cutDoor;
    if(cut&&along&&cut.index===index&&Math.abs(cut.wall-mid)<110&&
      cut.x>a&&cut.x<b)return;
    // Minimal inner timber casing and a return lever on both sides.
    for(const k of [-1,1]){
      const edge=k<0?-72:39;
      draw("wood",a-38,a+45,z,w+42,edge,edge+33);
      draw("wood",b-45,b+38,z,w+42,edge,edge+33);
      draw("wood",a+45,b-45,w-42,w+42,edge,edge+33);
      draw("brass",x-40,x,z+932,z+979,edge,edge+33);
      draw("rim",x-29,x+97,z+947,z+967,k<0?-81:70,k<0?-70:81);
    }
    return;
  }
  const count=Math.floor((b-a)/83);
  for(let i=1;i<count;i++){
    const p=a+i*(b-a)/count;
    draw("recess",p,p+5,z+15,w-47,q+23,q+26);
  }
  for(const h of [z+650,w-480])draw("brass",x,x+30,h,h+30,q+23,q+116);
  draw("brass",x,x+30,z+530,w-360,q+100,q+130);
  const start=a-Math.min(590,left),end=b+Math.min(590,right);
  draw("limestone",start,end,w,w+395,0,275);
  draw("limestone",start,a,z,w,0,275);
  draw("limestone",b,end,z,w,0,275);
  draw("rim",start-95,end+95,w+335,w+421,0,825);
  draw("wood",start-74,end+74,w+292,w+335,275,805);
  draw("light",start+64,end-64,w+285,w+292,514,535);
  draw("limestone",start,end,z-48,z+7,0,905);
  for(const [j,l] of [[start,a],[b,end]]){
    if(l-j<190)continue;
    const t=(j+l)/2;
    draw("rim",t-80,t+80,z+80,w+247,275,294);
    draw("zellige",t-68,t+68,z+88,w+230,294,299);
    draw("rim",t-59,t+59,z+1180,z+1680,299,367);
    draw("light",t-35,t+35,z+1240,z+1620,367,377);
    if(options.night&&!options.interior)sconce(t,z+1430);
    if(options.detail){
      for(let k=-1;k<=1;k++)draw("brass",t+17*k-2,t+17*k+2,z+1238,z+1622,377,391);
    }
  }
}

// Find continuous blind strips from the union of actual bays on every floor.
// An accent can never be placed over a window, even on a revised study.
function clearBands(panels,width){
  let x=0;
  const spans=[];
  for(const p of [...panels].sort((a,b)=>a.a-b.a)){
    const pad=p.kind==="door"?730:560;
    if(p.a-pad>x)spans.push([x,p.a-pad]);
    x=Math.max(x,p.b+pad);
  }
  if(x<width)spans.push([x,width]);
  return spans.sort(([a,b],[c,d])=>(d-c)-(b-a));
}

function verticalScreen(draw,start,end,high,detail){
  draw("recess",start,end,135,high,-1,88);
  draw("rim",start-46,start,100,high+20,0,206);
  draw("rim",end,end+46,100,high+20,0,206);
  const n=Math.floor((end-start)/(detail?86:130)),step=(end-start)/n;
  for(let i=0;i<n;i++){
    const x=start+step*(i+.22);
    draw("wood",x,x+step*.5,158,high-10,88,180,.82+.16*Math.cos(4*i));
  }
  draw("limestone",start-46,end+46,95,158,0,225);
  draw("limestone",start-46,end+46,high-10,high+64,0,225);
}

function elevation({along,origin,sign,width,panels},model,box,options,group,material){
  const draw=plane(box,along,origin,sign);
  const sconce=(offset,altitude)=>{
    const glow=new PointLight(0xffa65b,2.25,3.8,2);
    const depth=origin+sign*543;
    glow.position.set((along?offset:depth)/1000,altitude/1000,-(along?depth:offset)/1000);
    group.add(glow);
  };
  const face=along?(sign>0?"north":"south"):(sign>0?"east":"west");
  const limit=model.allowance?.[face]??Infinity;
  const plain=limit<380;
  const finish=plain?{...options,facade:"rose"}:options;
  const height=model.top+200;
  for(const p of panels){
    // Limit trim width to half of each unused pier on the current floor.
    const nearest=panels.filter(s=>s.index===p.index&&s!==p);
    p.left=Math.min(p.a,...nearest.filter(s=>s.b<=p.a).map(s=>(p.a-s.b)/2));
    p.right=Math.min(width-p.b,...nearest.filter(s=>s.a>=p.b).map(s=>(s.a-p.b)/2));
    if(!plain&&options.facade==="rose")roseReveal(group,material,draw,p,panels,width,model.H);
    if(p.kind==="window")windowBay(draw,p,finish,model.T);
    else door(draw,p,finish,sconce);
  }
  if(plain)return;
  const entry=panels.find(p=>p.kind==="door");
  for(const [a,b] of entry?[[0,entry.a],[entry.b,width]]:[[0,width]]){
    draw("base",a,b,-28,140,0,36);
  }
  if(options.facade==="rose"){
    blindReliefs(group,material,draw,{along,origin,sign,width,panels},model);
    return;
  }
  for(let j=1;j<=model.floors.length;j++){
    const elevation=j*model.H;
    draw("base",0,width,elevation-100,elevation-63,0,4,.63);
    draw("limestone",0,width,elevation-62,elevation+25,0,75);
  }
  // Oblong masonry recedes behind a full-height contemporary cedar screen.
  const bands=clearBands(panels,width);
  if(!bands.length)return;
  const [a,b]=bands[0];
  if(b-a<740)return;
  const span=Math.min(1460,(b-a)*.7);
  const center=panels.length?(a+b)/2:width*.25;
  verticalScreen(draw,center-span/2,center+span/2,height-156,options.detail);
  const ashlar=entry ? bands.slice(1).find(([l,r])=>r-l>1250) :
    (!panels.length&&width>4700?[width*.6,width*.91]:null);
  if(ashlar){
    const start=ashlar[0]+116,end=ashlar[1]-116;
    draw("base",start,end,153,height-156,0,96,.67);
    const cols=Math.ceil((end-start)/946),rows=Math.ceil(height/660);
    for(let k=0;k<rows;k++)for(let j=0;j<cols;j++){
      const x=start+j*(end-start)/cols,z=153+k*(height-309)/rows;
      draw("limestone",x+4,x+(end-start)/cols-4,z+4,z+(height-309)/rows-4,96,159,
        .81+.11*Math.sin(13*k+23*j));
    }
  }
}

// Trim follows only solid segments. A window sill can carry skirting,
// a lintel can carry a cornice, but an open threshold never gets a strip.
function interiorTrim(box,p,model) {
  const {x,y,u,v,z,w,index}=p,base=index*model.H,ceiling=base+model.H-200;
  const along=p.kind==="wall"?(y===0||v===model.D)&&x!==0&&u!==model.W:
    u-x>v-y;
  const a=along?x:y,b=along?u:v;
  for(const sign of [-1,1]){
    const edge=along?(sign>0?v:y):(sign>0?u:x);
    if(p.kind==="wall"&&edge!==(sign>0?model.T:(along?model.D:model.W)-model.T))continue;
    const draw=plane(box,along,edge,sign);
    if(z===base){
      draw("limestone",a,b,z+5,z+91,0,15,.88);
      draw("base",a,b,z+91,z+98,0,11,.74);
    }
    if(w===ceiling){
      draw("inside",a,b,w-85,w-26,0,43,.86);
      draw("ceiling",a,b,w-41,w,0,74,.91);
      draw("light",a,b,w-47,w-41,44,66);
    }
  }
}

function roof(box,{W,D,top}) {
  // Presentation assumptions only, separate from the measured study.
  box((x,y,z)=>z<0?"ceiling":"render",0,0,top,W,D,top+200);
  const rim=(material,lo,hi,over,wall)=>{
    box(material,-over,-over,lo,W+over,wall,hi);
    box(material,-over,D-wall,lo,W+over,D+over,hi);
    box(material,-over,wall,lo,wall,D-wall,hi);
    box(material,W-wall,wall,lo,W+over,D-wall,hi);
  };
  rim("render",top+200,top+550,0,150);
  rim("rim",top+550,top+580,25,160);
  rim("limestone",top+580,top+640,93,207);
}

export function buildShell(group,model,options={}) {
  const {W,D,T}=model;
  const paints=finishes(options);
  const {box,finish}=writer(group,paints);
  const sides={
    north:{along:true,origin:D,sign:1,width:W,panels:[]},
    south:{along:true,origin:0,sign:-1,width:W,panels:[]},
    west:{along:false,origin:0,sign:-1,width:D,panels:[]},
    east:{along:false,origin:W,sign:1,width:D,panels:[]}
  };
  for(const p of model.parts){
    const {kind,x,y,z,u,v,w}=p;
    if(options.interior&&(kind==="wall"||kind==="partition"))interiorTrim(box,p,model);
    if(kind==="window"||kind==="door"){
      const bay=panel(p,model);
      if(bay.outer)sides[bay.side].panels.push(bay);
      else door(plane(box,bay.along,bay.origin,bay.sign),bay,options);
    }else if(kind==="wall"){
      box((nx,ny)=>((nx>0&&u===T)||(nx<0&&x===W-T)||(ny>0&&v===T)||(ny<0&&y===D-T))?
        "inside":"render",x,y,z,u,v,w);
    }else if(kind==="partition")box("inside",x,y,z,u,v,w);
    else if(kind==="parapet")box("render",x,y,z,u,v,w);
    else if(kind==="roof")box((a,b,c)=>c<0?"ceiling":"render",x,y,z,u,v,w);
    else if(kind==="slab")box((a,b,c)=>c<0?"ceiling":c>0?"limestone":"render",x,y,z,u,v,w);
    else if(kind==="stair"){
      box("limestone",x,y,z,u,v,w);
      if(options.detail)box("wood",x+2,y+2,w,u-2,v-2,w+13);
    }
  }
  for(const side of Object.values(sides))elevation(side,model,box,options,group,paints.render);
  if(!model.parts.some(p=>p.kind==="roof"))roof(box,model);
  finish();
}
