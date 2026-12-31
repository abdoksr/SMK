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
  const horizontal=obj.kind==="bed"?a.w<a.d:a.w>=a.d;
  const angle=horizontal?(a.f-room.f<=room.b-a.b?0:pi):(a.l-room.l<=room.r-a.r?pi/2:-pi/2);
  return {...a,kind:obj.kind,angle,W:horizontal?a.w:a.d,D:horizontal?a.d:a.w};
}
function rooms(model) {
  return model.floors.flatMap((floor,index)=>(floor.cells||[]).flatMap(cell=>{
    const room=bounds(cell.polygon);
    if(!room)return [];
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
    const sin=Math.sin(a.angle),cos=Math.cos(a.angle),targetY=a.kind==="bed"?.89:a.kind==="sofa"?.925:1.04;
    const u=a.x+.16*sin,v=a.z+.16*cos;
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
  return list.sort((a,b)=>a.rank-b.rank).map(({rank,...v})=>v);
}

// Subtle local details are clipped by the actual rectangular room bounds.
// No added geometry is written into the approved surfaces, CAD files or IFC.
function lighting(g,room,height,detail) {
  const {x,z,alt,subject:a}=room;
  if(!a)return;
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
  const {sphere,cone,box}=g;
  g.floor("shadow",x+.117,base+.003,z-.03,.29,.26);
  g.floor("shadow",x-.07,base+.002,z+.02,.47,.29);
  box("ivory",x-.07,base+.016,z+.02,.235,.032,.17,0,.12);
  box("jade",x-.075,base+.046,z+.02,.207,.028,.157,0,-.12);
  cone("ceramic",x+.117,base+.087,z-.03,.077,.062,.174);
  sphere("ceramic",x+.117,base+.134,z-.03,.091,.092,.091);
  cone("ceramic",x+.117,base+.211,z-.03,.037,.044,.095);
  for(const k of [-1,0,1]){
    const a=k*.38;
    box("leaf",x+.117+a*.124,base+.348,z-.03,.005,.255,.004,0,0,-a);
    for(let i=0;i<5;i++){
      sphere(i%2?"jade":"leaf",x+.117+a*(.138+i*.023)+(i%2?.03:-.03),base+.35+i*.029,z-.03,
        .017,.047,.013,0,.24,(i%2?-.7:.7)-a);
    }
  }
}

function softGoods(g,a,room,detail){
  const {box,soft,floor}=g;
  const {W:w,D:d,kind}=a;
  const bed=kind==="bed",half=w/2,end=d/2;
  const deck=bed?.28:.26,base=bed?.46:.425,back=bed?1.06:.86;
  if(detail){
    g.face();
    const cx=a.x+Math.sin(a.angle)*(bed?.1:.69),cz=a.z+Math.cos(a.angle)*(bed?.1:.69);
    const east=Math.abs(Math.sin(a.angle))>.5;
    const width=Math.min(room.w-.16,(east?d:w)+(east&&!bed?1.45:.94));
    const depth=Math.min(room.d-.16,(east?w:d)+(!east&&!bed?1.45:.94));
    floor("rug",clamp(cx,room.l+.08+width/2,room.r-.08-width/2),room.alt+.011,
      clamp(cz,room.f+.08+depth/2,room.b-.08-depth/2),width,depth);
  }
  g.face(a.x,room.alt,a.z,a.angle);
  floor("shadow",0,.016,0,w*1.35,d*1.62);
  for(const k of [-1,0,1])floor("shadow",k*w*.298,.015,0,w*.727,d*1.69);
  box("wood",0,.085,0,w-.15,.14,d-.12);
  soft("cloth",0,(deck+.126)/2,0,w,deck-.126,d,.044);
  soft(bed?"wood":"cloth",0,(back+.13)/2,-end+.066,w,back-.13,.132,.055);
  const seats=bed?(w>1.16?2:1):3;
  const sw=(w-(bed?.06:.286))/seats;
  if(!bed)for(const side of [-1,1]){
    soft("cloth",side*(half-.071),.433,0,.142,.42,d-.018,.054);
    box("wood",side*(half-.073),.645,-.04,.112,.016,d-.134);
  }
  for(let i=0;i<seats;i++){
    const x=(i-(seats-1)/2)*sw;
    if(!bed){
      soft("cloth",x,(deck+base)/2,.063,sw-.008,base-deck,d-.13,.054);
      soft("cloth",x,.623,-end+.223,sw-.009,.425,.196,.073,-.16);
      if(detail&&i!==1){
        soft(i?"jade":"rust",x+(i?.029:-.029),.632,-end+.355,.378,.405,.159,.079,-.26,.14,(i-1)*.18);
        soft("pillow",x,.547,-end+.463,.305,.212,.118,.053,-.31);
      }
    }else{
      soft("pillow",x,.612,-end+.321,sw-.021,.222,.411,.077,-.35);
      if(detail)soft((room.cell.number+i)%2?"rust":"jade",x,.673,-end+.45,.377,.373,.163,.077,-.36,0,i?.055:-.055);
    }
  }
  if(bed){
    soft("pillow",0,(base+deck)/2,.065,w-.014,base-deck,d-.13,.04);
    soft("cloth",0,.492,.28,w,.119,d-.562,.055);
    soft("pillow",0,.558,-end+.643,w,.072,.191,.035);
    soft(room.cell.number%2?"jade":"rust",0,.556,end-.291,w,.039,.41,.018);
    if(detail)for(let i=0;i<6;i++)box("cane",0,.577,end-.143-.015*i,w-.01,.003,.006);
  }
}

function furniture(g,room,a,detail){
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
  g.face(a.x,room.alt,a.z,orientation);
  if(kind!=="guardrail")floor("shadow",0,.017,0,w*1.37,d*1.57);
  switch(kind){
    case "table":
    case "dining_table":
    case "desk":{
      const desk=kind==="desk",coffee=kind==="table",h=coffee?.385:.752;
      soft(desk?"wood":"marble",0,h-.032,0,w,.064,d,.023);
      if(coffee){
        for(const side of [-1,1]){
          floor("shadow",w*.271*side,.019,0,.64,.59);
          cone("wood",w*.271*side,(h-.054)/2,0,.118,.136,h-.06);
          if(detail)for(let i=0;i<24;i++){
            const t=2*pi*i/24;
            box("cane",w*.271*side+.124*Math.sin(t),h/2,Math.cos(t)*.124,.016,h-.087,.016);
          }
        }
      }else{
        for(const x of [-1,1])for(const z of [-1,1])box("wood",x*(w/2-.055),h/2,z*(d/2-.06),.066,h-.06,.066);
      }
      if(detail&&w>.6&&d>.35){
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
      soft("jade",0,.434,0,w,.087,d,.035);
      soft("wood",0,.633,d/2-.031,w,.406,.062,.03);
      break;
    }
    case "wardrobe":
    case "storage":{
      const h=kind==="wardrobe"?2.23:1.75,n=Math.max(2,Math.round(w/.44));
      box("dark",0,h/2,0,w-.02,h,d-.054);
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
      box("marble",0,.872,0,w,.05,d);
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
    case "shower":box("marble",0,.047,0,w,.08,d);box("mirror",0,.09,0,.078,.01,.078);break;
    case "toilet":sphere("milk",0,.259,0,w*.47,.209,d*.48);break;
    case "basin":
      box("wood",0,.464,0,w,.672,d);
      soft("milk",0,.823,0,w,.119,d,.047);
      cone("brass",0,.968,-d*.364,.014,.014,.209);
      box("brass",0,1.065,-d*.221,.027,.023,d*.285);
      break;
    default:break;
  }
}

function backdrop(g,model,room) {
  const {subject:a,index,alt}=room;
  if(!a||!["sofa","bed"].includes(a.kind))return;
  const {box,cone,sphere}=g;
  const horizontal=Math.abs(Math.cos(a.angle))>.5;
  const side=Math.round(horizontal?Math.cos(a.angle):Math.sin(a.angle));
  const wall=horizontal?(side>0?room.f:room.b):(side>0?room.l:room.r);
  const mid=horizontal?a.x:a.z;
  const width=Math.min(1.95,a.W*.92);
  // Only install the feature across a contiguous wall behind the subject.
  const behind=model.parts.some(p=>{
    if(p.index!==index||!["wall","partition"].includes(p.kind)||p.z*mm>alt+.9||p.w*mm<alt+2.25)return false;
    const edge=horizontal?-(side>0?p.y:p.v)*mm:(side>0?p.u:p.x)*mm;
    if(Math.abs(wall-edge)>.002)return false;
    return (horizontal?p.x:-p.v)*mm<=mid-width/2&&(horizontal?p.u:-p.y)*mm>=mid+width/2;
  });
  if(!behind)return;
  g.face(horizontal?mid:wall,alt,horizontal?wall:mid,a.angle);
  // Fine fluting is integrated in the backing panel. The window and door
  // openings are never occluded, even when the headboard sits off-centre.
  const panels=3,pitch=width/panels,w=pitch*.93;
  const n=Math.floor(width/.037);
  box("dark",0,1.194,.005,width,2.38,.009);
  for(let i=0;i<n;i++)box("wood",width*((i+.5)/n-.5),1.194,.012,width/n-.006,2.38,.013);
  box("brass",0,2.386,.014,width,.013,.024);
  if(a.kind==="bed"||index===2){
    // Woven sunburst mirror or lapis blossom, specific to this room.
    const woven=(room.cell.number+index)%2===0;
    const r=Math.min(.397,width*.36);
    const y=1.79;
    const n=woven?32:12;
    const color=room.cell.number===1?"jade":"ceramic";
    cone("brass",0,y,.034,r,r,.022,pi/2);
    cone(woven?"dark":"milk",0,y,.05,r*.971,r*.971,.022,pi/2);
    for(let i=0;i<n;i++){
      const t=2*pi*i/n, d=r*(woven?.77:.578);
      const x=d*Math.sin(t),dy=d*Math.cos(t);
      if(woven)box(i%2?"brass":"cane",x,y+dy,.077,.022,r*.39,.018,0,0,-t);
      else {
        sphere(color,x,y+dy,.07,r*.103,r*.31,.018,0,0,-t);
        sphere("cane",x*1.52,y+dy*1.52,.07,.017,.017,.012);
      }
    }
    const inner=r*(woven?.57:.259);
    cone("brass",0,y,.081,inner,inner,.016,pi/2);
    cone(woven?"mirror":"wood",0,y,.098,inner*.923,inner*.923,.016,pi/2);
  }else for(let j=0;j<panels;j++){
    const x=(j-1)*pitch;
    const h=.87;
    box("wood",x,1.678,.022,w,h,.036);
    box("ivory",x,1.678,.041,w-.032,h-.032,.008);
    const color=["ceramic","cane","jade"][j];
    const y=1.69-j*.063;
    const radius=w*.345;
    box(color,x,y/2+.643,.049,2*radius,y-1.286,.004);
    sphere(color,x,y,.048,radius,radius,.004);
    for(let i=1;i<6;i++){
      const d=(i-3)*radius/3;
      box("ivory",x+d,y-.11,.053,.005,.22,.003);
    }
    sphere(j===2?"ceramic":"brass",x,2.025,.052,.044,.044,.004);
  }
  if(a.kind==="bed"){
    for(const k of [-1,1]){
      const x=k*width*.438;
      box("brass",x,1.127,.074,.018,.018,.12);
      cone("brass",x,1.154,.128,.045,.045,.056);
      sphere("bulb",x,1.247,.128,.063,.071,.063);
    }
  }
}

function drapes(g,model,room,height) {
  if(!["living","bedroom","office"].includes(room.cell.role))return;
  const {soft,box}=g;
  for(const p of model.parts){
    if(p.kind!=="window"||p.index!==room.index||p.u-p.x<p.v-p.y)continue;
    const north=p.y>model.D/2;
    const wall=north?room.f:room.b;
    if(Math.abs((p.v+p.y)*mm/2+wall)>model.T*mm||p.x*mm<room.l||p.u*mm>room.r)continue;
    g.face((p.x+p.u)*mm/2,room.alt,wall,north?0:pi);
    const span=(p.u-p.x)*mm;
    box("brass",0,height-.15,.077,span,.018,.018);
    for(const side of [-1,1]){
      for(let j=0;j<6;j++){
        soft(j%2?"pillow":"ivory",side*(span/2-j*.053),height/2-.048,.067+(j%2)*.028,
          .079,height-.215,.072,.022);
      }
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
      for(const obj of room.items)furniture(g,room,obj,detailed);
      if(detailed){
        backdrop(g,model,room);
        drapes(g,model,room,height);
        lighting(g,room,height,options.detail!==false);
      }
    }
  }
  if(options.interior&&focus){
    const {x,z,alt,subject:a}=focus;
    const table=focus.items.find(i=>i.kind==="table");
    const glow=new PointLight(options.night?0xffc087:0xffe6c6,options.night?10:4,6);
    glow.position.set(table?.x??x,alt+height-(table?1.05:.72),table?.z??z);
    group.add(glow);
    if(a){
      const fill=new PointLight(options.night?0xffdbac:0xfff6e5,options.night?4.1:2.6,4.7);
      fill.position.set(a.x+Math.sin(a.angle)*.95,alt+height-.42,a.z+Math.cos(a.angle)*.95);
      group.add(fill);
    }
  }
  g.finish();
}
