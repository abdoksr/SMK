import {diningDetail} from "./dining";
import {wetFinish,thresholdView,bathSection,wcDisplay,showerScreens,porcelain} from "./wet";
import {alcove,branches,ceiling,dressing,duvet,pendant,readingChair,suite,throwOverArm} from "./signature";
import {PointLight} from "three";
import {fittings} from "./interiorGeometry";
import {interiorMaterials} from "./interiorMaterials";

const mm=1/1000,pi=Math.PI,clamp=(n,a,b)=>Math.max(a,Math.min(n,b));
const roles={living:"Living",bedroom:"Bedroom",office:"Study",kitchen:"Kitchen",bath:"Bathroom"};
const ranking={sofa:0,bed:1,desk:2,counter:3,basin:4};
function bounds(polygon) {
  if(!Array.isArray(polygon)||polygon.length<4||polygon.some(p=>!Array.isArray(p)||!p.every(Number.isFinite)))return null;
  const xs=polygon.map(p=>p[0]*mm), zs=polygon.map(p=>-p[1]*mm);
  const l=Math.min(...xs),r=Math.max(...xs),f=Math.min(...zs),b=Math.max(...zs);
  if(l>=r||f>=b||polygon.some(([x,y])=>![l,r].includes(x*mm)||![f,b].includes(-y*mm)))return null;
  return {x:(l+r)/2,z:(f+b)/2,w:r-l,d:b-f,l,r,f,b};
}
function item(obj,room) {
  const a=bounds(obj.polygon);
  if(!a)return null;
  const horizontal=["bed","toilet"].includes(obj.kind)?a.w<a.d:a.w>=a.d;
  const angle=horizontal?(a.f-room.f<=room.b-a.b?0:pi):(a.l-room.l<=room.r-a.r?pi/2:-pi/2);
  return {...a,kind:obj.kind,angle,W:horizontal?a.w:a.d,D:horizontal?a.d:a.w};
}
// A separate WC can leave a six-sided room around it. Keep the fixtures
// on their own wall segments in the open model. Do not frame, finish or
// generate an interior camera from a rectangular approximation of that room.
function wetReturn(floor,cell,index,alt){
  if(cell.role!=="bath"||cell.polygon?.length!==6)return [];
  const outline=cell.polygon.map(([x,y])=>[x*mm,-y*mm]);
  const items=[];
  for(const obj of floor.objects||[]){
    if(obj.cell!==cell.number||!["basin","shower","toilet"].includes(obj.kind))continue;
    const a=bounds(obj.polygon);
    if(!a)continue;
    const along=obj.kind==="toilet"?a.w<a.d:a.w>=a.d;
    for(let i=0;i<outline.length;i++){
      const [x,z]=outline[i],[u,v]=outline[(i+1)%outline.length];
      if(along?(z!==v||Math.min(x,u)>a.l||Math.max(x,u)<a.r):
          (x!==u||Math.min(z,v)>a.f||Math.max(z,v)<a.b))continue;
      if(along?(z!==a.f&&z!==a.b):(x!==a.l&&x!==a.r))continue;
      const angle=along?(z===a.f?0:pi):(x===a.l?pi/2:-pi/2);
      items.push({...a,kind:obj.kind,angle,W:along?a.w:a.d,D:along?a.d:a.w});
      break;
    }
  }
  return [{id:"room-"+index+"-"+cell.number,index,alt,cell,items,corner:true}];
}

function rooms(model) {
  return model.floors.flatMap((floor,index)=>(floor.cells||[]).flatMap(cell=>{
    const room=bounds(cell.polygon);
    if(!room)return wetReturn(floor,cell,index,index*model.H*mm);
    const items=(floor.objects||[]).filter(o=>o.cell===cell.number).map(o=>item(o,room)).filter(Boolean);
    const subject=items.filter(o=>Object.hasOwn(ranking,o.kind)).sort((a,b)=>ranking[a.kind]-ranking[b.kind])[0];
    return [{...room,id:"room-"+index+"-"+cell.number,index,cell,items,subject,alt:index*model.H*mm}];
  }));
}

export function interiorViews(model){
  const list=[];
  for(const room of rooms(model)){
    const {subject:a,index,cell,alt}=room;
    if(!a||Math.min(room.w,room.d)<1.5)continue;
    const meal=room.items.find(obj=>obj.kind==="dining_table");
    if(meal&&a.kind==="sofa"){
      // Look down the long side from an unoccupied position, with both rows in frame.
      const across=meal.w>meal.d;
      let found=false;
      for(const range of [3.15,2.85,2.55,2.3])for(const sign of [1,-1])for(const offset of [.95,-.95,0]){
        if(found)continue;
        const x=meal.x+(across?range*sign:offset),z=meal.z+(across?offset:range*sign);
        if(x<room.l+.32||x>room.r-.32||z<room.f+.32||z>room.b-.32||
          room.items.some(o=>x>o.l-.23&&x<o.r+.23&&z>o.f-.23&&z<o.b+.23))continue;
        list.push({id:room.id+"-meal",room:room.id,fr:"Repas · RDC",en:"Dining · Ground",
          eye:[x,alt+1.42,z],target:[meal.x,alt+.99,meal.z],fov:51,rank:6});
        found=true;
      }
    }
    const sin=Math.sin(a.angle),cos=Math.cos(a.angle),targetY=a.kind==="bed"?.89:a.kind==="sofa"?.925:1.04;
    const u=a.x+.16*sin,v=a.z+.16*cos;
    if(a.kind==="basin"){
      const test=(x,z)=>x>room.l+.05&&x<room.r-.05&&z>room.f+.05&&z<room.b-.05&&
        !room.items.some(o=>x>o.l-.05&&x<o.r+.05&&z>o.f-.05&&z<o.b+.05);
      const threshold=thresholdView(room,model.floors[index],test);
      if(threshold){
        list.push(threshold);
        const section=bathSection(room,threshold);
        if(section)list.push(section);
      }
      const level=index?"R+"+index:"RDC";
      const wallX=a.x-sin*a.D/2,wallZ=a.z-cos*a.D/2;
      for(const depth of [1.35,1.23,1.1,.98]){
        const x=wallX+depth*sin+.085*cos,z=wallZ+depth*cos+.085*sin;
        if(!test(x,z))continue;
        list.push({id:room.id,fr:"Vasque · "+level,en:"Vanity · "+level,eye:[x,alt+1.4,z],target:[wallX,alt+1.303,wallZ],fov:64,rank:4});
        const shower=room.items.find(obj=>obj.kind==="shower");
        if(shower){
          const dx=room.x-.105,dz=room.z-.035;
          if(test(dx,dz))list.push({id:room.id+"-shower",room:room.id,fr:"Douche · "+level,en:"Shower · "+level,
            eye:[dx,alt+1.5,dz],target:[shower.x,alt+1.45,shower.z+(shower.z<room.z?-.33:.33)],fov:60,rank:5});
        }
        break;
      }
      if(list.some(o=>o.id===room.id))continue;
    }
    let eye=null,best=Infinity,bestRange=0;
    // Search the free floor on the front side. A small oblique angle shows
    // both the furniture and its depth while keeping wall faces readable.
    for(let i=0;i<=10;i++)for(let j=0;j<=10;j++){
      const x=room.l+.32+i*(room.w-.64)/10,z=room.f+.32+j*(room.d-.64)/10;
      if(room.items.some(o=>x>o.l-.19&&x<o.r+.19&&z>o.f-.19&&z<o.b+.19))continue;
      const range=Math.hypot(x-u,z-v);
      if(range<.9)continue;
      const angle=Math.acos(clamp(((x-u)*sin+(z-v)*cos)/range,-1,1));
      const score=Math.abs(range-(a.kind==="sofa"?3.5:2.83))+2.6*Math.abs(angle-.46);
      if(score>=best)continue;
      best=score;bestRange=range;eye=[x,alt+1.4,z];
    }
    if(!eye)continue;
    const type=roles[cell.role]||"Room";
    list.push({id:room.id,fr:cell.name+" · "+(index?"R+"+index:"RDC"),
      en:type+" "+cell.number+" · "+(index?"L"+index:"Ground"),
      eye,target:[u,alt+targetY,v],fov:clamp(2*Math.atan((a.kind==="sofa"?1.81:1.61)/bestRange)*180/pi,46,74),
      rank:ranking[a.kind]});
  }
  return list.sort((a,b)=>a.rank-b.rank).map(v=>{delete v.rank;return v;});
}

// Subtle local details are clipped by the actual rectangular room bounds.
// No added geometry is written into the approved surfaces, CAD files or IFC.
function lighting(g,room,height,detail) {
  const {x,z,alt,subject:a}=room;
  if(!a)return;
  if(room.cell.role==="kitchen"||a.kind==="basin")return;
  if(["living","bedroom"].includes(room.cell.role)){
    pendant(g,room,height);
    return;
  }
  // Centre the woven pendant on the conversation area in wide salons.
  const table=room.items.find(i=>i.kind==="table");
  g.face(table?.x??x,alt,table?.z??z);
  const {sphere,cone,box}=g;
  const shade=Math.min(.31,room.w*.105,room.d*.105),h=height-(table?.94:.61);
  cone("brass",0,height-.024,0,.076,.076,.04);
  cone("dark",0,(height+h+.30)/2,0,.005,.005,height-h-.30);
  sphere("bulb",0,h+.075,0,shade*.54,.154,shade*.54);
  if(!detail)return;
  const n=28;
  // A woven shade of bent brass rods with concentric brass hoops.
  for(let i=0;i<n;i++){
    const t=i*2*pi/n;
    const sections=[[.06,.31],[.73,.22],[1,.09],[.9,-.055]];
    for(let j=1;j<sections.length;j++){
      const [r1,h1]=sections[j-1],[r2,h2]=sections[j],mid=shade*(r1+r2)/2;
      const len=Math.hypot((r2-r1)*shade,h1-h2);
      const tilt=Math.atan2((r1-r2)*shade,h1-h2);
      const sine=Math.sin(t),cosine=Math.cos(t);
      const rotZ=-Math.asin(Math.sin(tilt)*sine);
      const rotX=Math.atan2(Math.sin(tilt)*cosine,Math.cos(tilt));
      box("cane",sine*mid,h+(h2+h1)/2,cosine*mid,.012,len+.005,.012,rotX,0,rotZ);
    }
    for(const [r,yt] of [[.73,.22],[1,.09],[.9,-.055]]){
      box("brass",Math.sin(t)*shade*r,h+yt,Math.cos(t)*shade*r,2.1*pi*shade*r/n,.01,.01,0,t);
    }
  }
}

function stillLife(g,base,x,z) {
  const {box}=g;
  g.floor("shadow",x+.117,base+.003,z-.03,.29,.26);
  g.floor("shadow",x-.07,base+.002,z+.02,.47,.29);
  box("ivory",x-.07,base+.016,z+.02,.235,.032,.17,0,.12);
  box("jade",x-.075,base+.046,z+.02,.207,.028,.157,0,-.12);
  g.turn("ceramic",x+.117,base,z-.03,[[0,0],[.051,0],[.072,.02],[.089,.071],[.093,.108],
    [.084,.148],[.065,.178],[.036,.189],[.026,.229],[.025,.274],[.02,.274],[.017,.262]]);
  branches(g,x+.117,base+.162,z-.03,base>.5?.9:.73);
  if(base<.5){
    g.turn("wood",x-.104,base,z+.164,[[0,0],[.038,0],[.041,.01],[.061,.023],[.081,.039],
      [.087,.061],[.082,.064],[.064,.038],[.042,.025],[0,.018]],30);
  }
}

function softGoods(g,a,room,detail){
  const {box,soft,floor,quilt}=g;
  const {W:w,D:d,kind}=a;
  const bed=kind==="bed",half=w/2,end=d/2;
  const deck=bed?.28:.26,base=bed?.46:.425,back=bed?1.06:.86;
  if(detail){
    g.face();
    const cx=a.x+Math.sin(a.angle)*(bed?.37:.85),cz=a.z+Math.cos(a.angle)*(bed?.37:.85);
    const east=Math.abs(Math.sin(a.angle))>.5;
    const width=Math.min(room.w-.16,(east?d:w)+(east?(bed?.94:1.72):1.17));
    const depth=Math.min(room.d-.16,(east?w:d)+(!east?(bed?.94:1.72):1.17));
    floor(bed?"carpet":"rug",clamp(cx,room.l+.08+width/2,room.r-.08-width/2),room.alt+.011,
      clamp(cz,room.f+.08+depth/2,room.b-.08-depth/2),width,depth);
  }
  g.face(a.x,room.alt,a.z,a.angle);
  floor("shadow",0,.016,0,w*1.35,d*1.62);
  for(const k of [-1,0,1])floor("shadow",k*w*.298,.015,0,w*.727,d*1.69);
  box("wood",0,.085,0,w-.15,.14,d-.12);
  soft("cloth",0,(deck+.126)/2,0,w,deck-.126,d,.044);
  if(bed){
    for(const k of [-1,1])soft("cloth",k*w*.249,.674,-end+.068,w*.498,1.076,.136,.065);
  }else soft("cloth",0,(back+.13)/2,-end+.066,w,back-.13,.132,.055);
  const seats=bed?(w>1.16?2:1):2;
  const sw=(w-(bed?.06:.286))/seats;
  if(!bed)for(const side of [-1,1]){
    soft("cloth",side*(half-.071),.433,0,.142,.42,d-.018,.054);
  }
  for(let i=0;i<seats;i++){
    const x=(i-(seats-1)/2)*sw;
    if(!bed){
      soft("cloth",x,(deck+base)/2,.063,sw-.008,base-deck,d-.13,.054);
      soft("cloth",x,.623,-end+.223,sw-.009,.425,.196,.073,-.16);
      if(detail){
        quilt(i?"jade":"pillow",x+(i?.143:-.144),.657,-end+.387,.46,.465,.222,-.27,i?-.05:.14,(i-1)*.18);
        quilt(i?"pillow":"rust",x+(i?-.088:.076),.603,-end+.472,.351,.356,.163,-.33,i?-.24:.12,i?.14:-.18);
      }
    }else{
      quilt("pillow",x,.688,-end+.252,sw,.411,.231,-.225);
      if(detail)quilt("rust",x*.73,.648,-end+.418,.46,.357,.154,-.28,0,i?.055:-.055);
    }
  }
  if(!bed&&detail&&w>1.31&&d>.65)throwOverArm(g,w,d);
  if(bed){
    soft("pillow",0,(base+deck)/2,.065,w-.014,base-deck,d-.13,.04);
    duvet(g,w,d);
  }
}

function furniture(g,room,a,detail,cut=false){
  const {box,soft,cone,sphere,floor}=g;
  const {W:w,D:d,kind}=a;
  if(kind==="sofa"||kind==="bed"){
    softGoods(g,a,room,detail);
    return;
  }
  let orientation=a.angle;
  if(kind==="chair"){
    const desk=room.items.find(i=>i.kind==="desk");
    if(desk)orientation=desk.angle;
  }
  if(kind==="dining_chair"){
    const meal=room.items.find(i=>i.kind==="dining_table");
    if(meal)orientation=meal.w>meal.d?(a.z>meal.z?0:pi):(a.x>meal.x?pi/2:-pi/2);
  }
  g.face(a.x,room.alt,a.z,orientation);
  if(kind!=="guardrail")floor("shadow",0,.017,0,w*1.37,d*1.57);
  switch(kind){
    case "table":
    case "dining_table":
    case "desk":{
      const desk=kind==="desk",coffee=kind==="table",h=coffee?.385:.752;
      soft(desk?"wood":"travertine",0,h-.032,0,w,.064,d,.023);
      if(coffee){
        for(const side of [-1,1]){
          floor("shadow",w*.271*side,.019,0,.64,.59);
          soft("travertine",w*.271*side,(h-.055)/2,0,.173,h-.067,d*.72,.019);
        }
      }else if(detail&&kind==="dining_table"){
        for(const sign of [-1,1]){
          const cx=sign*w*.258;
          g.turn("brass",cx,.014,0,[[.141,0],[.141,.017],[.133,.02]]);
          g.turn("wood",cx,0,0,[[.138,.024],[.148,.038],[.147,.065],[.107,.32],[.098,.49],[.121,.64],[.154,.686],[.151,.702]]);
        }
        box("wood",0,.68,0,w-.126,.034,d-.126);
      }else{
        for(const x of [-1,1])for(const z of [-1,1])box("wood",x*(w/2-.055),h/2,z*(d/2-.06),.066,h-.06,.066);
      }
      if(detail&&kind==="dining_table"){
        const seats=room.items.filter(i=>i.kind==="dining_chair").length/2;
        for(let j=0;j<seats;j++)for(const side of [-1,1]){
          const x=(j+.5-seats/2)*.6,z=side*.205;
          soft("cloth",x,h+.002,z,.395,.004,.293,.002);
          g.turn("milk",x,h+.005,z,[[0,0],[.083,0],[.126,.013],[.126,.018],[.082,.008],[0,.008]]);
          box("brass",x+.158,h+.009,z,.012,.008,.181);
          cone("ceramic",x-.188,h+.05,z*.39,.039,.029,.092);
        }
        g.turn("wood",0,h,0,[[0,0],[.061,0],[.11,.043],[.102,.044],[.054,.015],[0,.015]]);
        for(let j=-1;j<2;j++)sphere("rust",j*.055,h+.049,0,.032,.03,.032);
      }else if(detail&&w>.6&&d>.35){
        stillLife(g,h,desk?-w*.29:0,0);
        if(desk){
          box("dark",.16,h+.013,0,.39,.025,.25);
          box("dark",.16,h+.135,-.145,.39,.236,.018,-.22);
          box("mirror",.16,h+.135,-.135,.37,.217,.012,-.22);
        }
      }
      break;
    }
    case "chair":
    case "dining_chair":{
      for(const x of [-1,1])for(const z of [-1,1])box("wood",x*w*.385,.21,z*d*.375,.044,.413,.044);
      if(kind==="dining_chair"&&detail){
        soft("cloth",0,.434,0,w,.089,d,.039);
        for(const sign of [-1,1])box("wood",sign*w*.406,.571,d*.412,.036,.342,.037);
        soft("cloth",0,.726,d*.42,w,.243,.072,.032);
        break;
      }
      soft("jade",0,.434,0,w,.087,d,.035);
      soft("wood",0,.633,d/2-.031,w,.406,.062,.03);
      break;
    }
    case "wardrobe":
    case "storage":{
      const h=cut?1.235:kind==="wardrobe"?2.23:1.75,n=Math.max(2,Math.round(w/.44));
      box("dark",0,h/2,0,w-.02,h,d-.054);
      if(cut){
        box("wood",0,h-.006,0,w,.022,d);
        for(let j=1;j<n;j++)box("dark",(j/n-.5)*w,h+.006,0,.009,.002,d);
      }
      for(let j=0;j<n;j++){
        const x=(j+.5-n/2)*w/n;
        box("wood",x,h/2,d/2-.018,w/n-.007,h-.018,.036);
        if(detail)box("brass",x+w/n*.32,.94,d/2,.016,.32,.017);
      }
      break;
    }
    case "counter":{
      box("dark",0,.437,0,w,.863,d-.071);
      for(const side of [-1,1])box("wood",side*(w/2-.006),.47,0,.018,.76,d-.018);
      box("travertine",0,.872,0,w,.05,d);
      const n=Math.max(1,Math.round(w/.53));
      for(let i=0;i<n;i++){
        const x=(i+.5-n/2)*w/n;
        box("wood",x,.476,d/2-.029,w/n-.008,.75,.046);
        if(detail)box("brass",x,.809,d/2-.004,w/n*.72,.012,.014);
      }
      if(w>1&&detail){
        box("dark",.18*w,.898,0,.47,.008,.37);
        cone("brass",.18*w,.994,-.228,.015,.015,.2);
        box("brass",.18*w,1.091,-.154,.031,.026,.173);
        if(w>1.8)stillLife(g,.897,-w*.31,-.029);
      }
      break;
    }
    case "shower":
      box("marble",0,.029,0,w,.044,d);
      box("metal",0,.052,-d/2+.076,w*.57,.004,.04);
      showerScreens(g,a,room,cut);
      break;
    case "toilet":porcelain(g,a);break;
    case "basin":
      box("wood",0,.464,0,w,.672,d);
      soft("milk",0,.823,0,w,.119,d,.047);
      if(cut){
        box("metal",0,1.091,-d/2+.016,w*.94,.306,.02);
        box("silver",0,1.091,-d/2+.028,w*.90,.286,.008);
      }
      cone("brass",0,.968,-d*.364,.014,.014,.209);
      box("brass",0,1.065,-d*.221,.027,.023,d*.285);
      break;
    default:break;
  }
}

function backdrop(g,model,room,height,detail) {
  const {subject:a,index,alt}=room;
  if(!a||!["sofa","bed"].includes(a.kind))return;
  const horizontal=Math.abs(Math.cos(a.angle))>.5;
  const side=Math.round(horizontal?Math.cos(a.angle):Math.sin(a.angle));
  const wall=horizontal?(side>0?room.f:room.b):(side>0?room.l:room.r);
  const mid=horizontal?a.x:a.z;
  const wallStart=horizontal?room.l:room.f,wallEnd=horizontal?room.r:room.b;
  const width=Math.min(a.W+(a.kind==="bed"?.61:.18),
    2*(mid-wallStart-.005),2*(wallEnd-mid-.005));
  // Only install the feature across a contiguous wall behind the subject.
  const behind=model.parts.some(p=>{
    if(p.index!==index||!["wall","partition"].includes(p.kind)||p.z*mm>alt+.01||p.w*mm<alt+height-.01)return false;
    const edge=horizontal?-(side>0?p.y:p.v)*mm:(side>0?p.u:p.x)*mm;
    if(Math.abs(wall-edge)>.002)return false;
    return (horizontal?p.x:-p.v)*mm<=mid-width/2&&(horizontal?p.u:-p.y)*mm>=mid+width/2;
  });
  if(a.kind==="bed"&&detail)dressing(g,model,room,wall,horizontal);
  if(!behind)return;
  g.face(horizontal?mid:wall,alt,horizontal?wall:mid,a.angle);
  const gap=Math.abs((horizontal?a.z:a.x)-wall)-a.D/2;
  if(a.kind==="sofa")alcove(g,width,height,gap,detail);
  else suite(g,width,height,gap);
}

function drapes(g,model,room,height) {
  if(!["living","bedroom","office","kitchen"].includes(room.cell.role))return;
  for(const p of model.parts){
    if(p.kind!=="window"||p.index!==room.index||p.u-p.x<p.v-p.y)continue;
    const north=p.y>model.D/2;
    const wall=north?room.f:room.b;
    if(Math.abs((p.v+p.y)*mm/2+wall)>model.T*mm||p.x*mm<room.l||p.u*mm>room.r)continue;
    g.face((p.x+p.u)*mm/2,room.alt,wall,north?0:pi);
    const span=(p.u-p.x)*mm;
    if(room.cell.role==="kitchen"){
      const head=p.w*mm-room.alt;
      g.box("wood",0,head-.02,.023,span,.042,.053);
      for(let i=0;i<9;i++)g.box("wood",0,head-.052-i*.026,.021,span,.006,.033,.57);
      continue;
    }
    const w=Math.min(span*.29,.58);
    g.surface("sheer",48,4,(u,v)=>[(u-.5)*span,.015+(height-.124)*v,.029+.011*Math.cos(28*u*pi)]);
    g.box("brass",0,height-.105,.087,span,.014,.014);
    for(const side of [-1,1]){
      g.surface("voile",48,9,(u,v)=>{
        const x=(span/2-w/2)*side+(u-.5)*w*(1-.175*v);
        const a=u*12*pi+.33*Math.sin(5*u+v*2.5);
        return [x,.012+(height-.118)*v+.008*Math.sin(2*a)*(1-v),.092+.047*Math.cos(a)];
      });
    }
  }
}

export function buildInterior(group,model,options={}) {
  const g=fittings(group,interiorMaterials(options));
  const places=rooms(model);
  const focus=places.find(r=>r.id===options.room)||places.find(r=>r.subject?.kind==="sofa");
  const height=(model.H-200)*mm;
  const finish=["marble","oak","zellige"].includes(options.floor)?options.floor:"marble";
  const border=mm*model.T;
  for(const p of model.parts){
    if(p.kind!=="slab"||p.w!==p.index*model.H)continue;
    const l=Math.max(border,p.x*mm),r=Math.min((model.W-model.T)*mm,p.u*mm);
    const n=Math.min((model.D-model.T)*mm,p.v*mm),s=Math.max(border,p.y*mm);
    if(l<r&&s<n)g.floor(finish,(l+r)/2,p.w*mm+.004,-(s+n)/2,r-l,n-s,finish==="zellige"?1.08:1.88);
  }
  if(options.furnished!==false){
    for(const room of places) {
      // The exterior shell has curtains. Skip furniture on hidden storeys.
      if(!options.interior||(focus&&room.index!==focus.index))continue;
      const detailed=room===focus||room.cell.role==="kitchen"||room.cell.role==="living";
      const localLamp=room===focus&&options.detail?(x,y,z,watts)=>{
        const lamp=new PointLight(0xffcb8c,watts*(options.night?1.35:1),1.22,2);
        lamp.position.set(x,y,z);group.add(lamp);
      }:null;
      for(const obj of room.items){
        if(detailed&&obj.kind==="basin"&&wetFinish(g,obj,room,model,options.detail,localLamp,options.bath))continue;
        furniture(g,room,obj,detailed);
        if(detailed&&obj.kind==="toilet"&&options.bath!=="wine")
          wcDisplay(g,obj,room,model,options.detail,localLamp);
        if(detailed&&obj.kind==="shower")wetFinish(g,obj,room,model,options.detail,localLamp,options.bath);
      }
      if(detailed){
        backdrop(g,model,room,height,options.detail!==false);
        if(options.detail&&room===focus){
          ceiling(g,room,height);
        }
        if(room===focus&&room.subject?.kind==="sofa"&&!room.items.some(o=>o.kind==="dining_table")){
          readingChair(g,model,room,interiorViews(model).find(v=>v.id===room.id)?.eye);
        }
        drapes(g,model,room,height);
        const meal=room.items.find(obj=>obj.kind==="dining_table");
        if(meal&&options.detail)diningDetail(g,room,model,meal,height,localLamp);
        lighting(g,room,height,options.detail!==false);
      }
    }
  }
  if(options.interior&&focus){
    const {x,z,alt,subject:a}=focus;
    const table=focus.items.find(i=>i.kind==="table");
    const noon=options.time==="noon",morning=options.time==="dawn";
    const glow=new PointLight(options.night?0xffc087:morning?0xffdbc2:0xffe6c6,
      options.night?8:noon?.85:morning?1.55:2.1,6);
    glow.position.set(table?.x??x,alt+height-(table?1.05:.72),table?.z??z);
    group.add(glow);
    if(a){
      const fill=new PointLight(options.night?0xffdbac:0xfff6e5,options.night?4.1:1.35,4.7);
      fill.position.set(a.x+Math.sin(a.angle)*.95,alt+height-.42,a.z+Math.cos(a.angle)*.95);
      group.add(fill);
      // Approximate daylight bounced from the closest real opening. The sun
      // and its direction remain those selected for the whole building.
      if(!options.night){
        const openings=model.parts.filter(p=>p.index===focus.index&&p.kind==="window"
          &&p.u-p.x>p.v-p.y&&p.x*mm>=focus.l&&p.u*mm<=focus.r
          &&Math.min(Math.abs(focus.f+p.y*mm),Math.abs(focus.b+p.y*mm))<model.T*mm);
        for(const p of openings.slice(0,2)){
          const wall=p.y>model.D*.5?focus.f+.25:focus.b-.25;
          const bounce=new PointLight(noon?0xe1eeff:morning?0xffedd7:0xffd5ab,
            noon?8.6:morning?6.1:5.6,5.4);
          bounce.position.set((p.x+p.u)*mm/2,(p.z+p.w)*mm/2,wall);
          group.add(bounce);
        }
      }
    }
  }
  g.finish();
}

// Use the same authored objects in the open floor model, without the
// suspended lamps, backgrounds or ceiling that would obscure a high view.
export function studyFurniture(g,model,index,detail){
  for(const room of rooms(model)){
    if(room.index!==index)continue;
    for(const obj of room.items)furniture(g,room,obj,detail,true);
  }
  g.face();
}
