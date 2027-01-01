import {
  BufferGeometry, Color, DataTexture, DoubleSide, Float32BufferAttribute, Mesh,
  MeshBasicMaterial, MeshStandardMaterial, LinearMipmapLinearFilter, PlaneGeometry, RepeatWrapping, SRGBColorSpace
} from "three";
import {nursery} from "./plants";

const {cos,sin,PI}=Math;
const circle=2*PI;
const shade=(color,scale)=>[color[0]*scale,color[1]*scale,color[2]*scale];
const vec=(p,x,y,z)=>[p[0]+x,p[1]+y,p[2]+z];
const scale=(a,s)=>a.map(v=>v*s);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
// Fixed seeds keep the site stable between saved camera views.
function seed(start){
  let state=start;
  return ()=>{state=(Math.imul(state,1664525)+1013904223)>>>0;return state/4294967296;};
}
function batch(){
  const positions=[],colors=[],indices=[],cache=new Map();
  function paint(value){
    if(!cache.has(value))cache.set(value,new Color(value).toArray());
    return cache.get(value);
  }
  function tri(a,b,c,color,highlight=color){
    const i=positions.length/3;
    positions.push(...a,...b,...c);
    colors.push(...color,...color,...highlight);
    indices.push(i,i+1,i+2);
  }
  function quad(a,b,c,d,color,highlight=color){
    const i=positions.length/3;
    positions.push(...a,...b,...c,...d);
    colors.push(...color,...color,...highlight,...highlight);
    indices.push(i,i+1,i+2,i,i+2,i+3);
  }
  function tube(p,q,r,t,color,n=5){
    const v=q.map((x,i)=>x-p[i]);
    if(Math.hypot(...v)<1e-6)return;
    const axis=scale(v,1/Math.hypot(...v));
    const temp=cross(axis,Math.abs(axis[1])<.9?[0,1,0]:[1,0,0]);
    const u=scale(temp,1/Math.hypot(...temp)),w=cross(axis,u);
    const point=(a,s,k)=>a.map((x,i)=>x+s*(u[i]*cos(k)+w[i]*sin(k)));
    let a=point(p,r,0),b=point(q,t,0);
    for(let i=1;i<=n;i++){
      const c=point(p,r,i*circle/n),d=point(q,t,i*circle/n);
      if(t===0)tri(a,c,q,color);
      else quad(a,c,d,b,color,shade(color,1.08));
      a=c;b=d;
    }
  }
  function block(x,y,z,w,h,d,color){
    const a=[x-w/2,y,z-d/2],b=vec(a,w,0,0),c=vec(b,0,0,d),e=vec(c,-w,0,0);
    const top=[a,b,c,e].map(p=>vec(p,0,h,0));
    const base=shade(color,.74);
    [a,b,c,e].forEach((p,i,row)=>{
      let k=(i+1)%4;
      quad(p,top[i],top[k],row[k],base,color);
    });
    quad(top[0],top[3],top[2],top[1],color);
  }
  function finish(group,name,shadow,unlit=false){
    if(!positions.length)return;
    const g=new BufferGeometry();
    g.setAttribute("position",new Float32BufferAttribute(positions,3));
    g.setAttribute("color",new Float32BufferAttribute(colors,3));
    g.setIndex(indices);
    const params={vertexColors:true,side:DoubleSide};
    // Flat normals are generated from derivatives in the shader. This avoids
    // normal buffers and per-plant draw calls even at full export resolution.
    const material=unlit?new MeshBasicMaterial(params):
      new MeshStandardMaterial({...params,roughness:.93,flatShading:true});
    const mesh=new Mesh(g,material);
    mesh.castShadow=shadow;
    mesh.receiveShadow=shadow;
    mesh.name=name;
    group.add(mesh);
  }
  return {paint,tri,quad,block,tube,finish};
}

// One repeating local atlas, irregular limestone pavers or granular earth.
function surface(group,name,x,z,w,d,y,kind,detail){
  const n=detail?256:128,texels=new Uint8Array(4*n*n),noise=seed(83584);
  const base=kind==="earth"?[189,153,113]:kind==="dry"?[205,178,142]:[210,199,177];
  const stone=Array.from({length:16},()=>noise()*12-6);
  for(let j=0;j<n;j++){
    for(let i=0;i<n;i++){
      const off=4*(j*n+i),a=4*i/n,b=4*j/n;
      const shift=(Math.floor(b)%2)*.5;
      const grain=(noise()-.5)*(kind==="earth"?44:17);
      const joint=a+shift-Math.floor(a+shift)<3.9/n||b%1<3.9/n;
      const slab=stone[Math.floor(a+shift)%4+4*Math.floor(b)];
      const value=grain+(kind==="earth"?0:joint?-46:slab);
      texels[off]=base[0]+value;texels[off+1]=base[1]+value;
      texels[off+2]=base[2]+value;texels[off+3]=255;
    }
  }
  const map=new DataTexture(texels,n,n);
  map.needsUpdate=true;
  map.generateMipmaps=true;
  map.colorSpace=SRGBColorSpace;
  map.minFilter=LinearMipmapLinearFilter;
  map.wrapS=map.wrapT=RepeatWrapping;
  map.repeat.set(w/3.2,d/2.1);
  const mesh=new Mesh(new PlaneGeometry(w,d),new MeshStandardMaterial({map,roughness:.89}));
  mesh.rotation.x=-PI/2;
  mesh.position.set(x,y,z);mesh.receiveShadow=true;
  mesh.name=name;
  group.add(mesh);
}

// Indicative skyline only, not a reconstruction of a specific plot or city.
function skyline(group,cx,cz,r,night,plants){
  const distant=batch(),{quad,paint,block,tube}=distant;
  const rand=seed(13);
  const count=218;
  for(let k=0;k<2;k++){
    const ridge=paint(k===0?"#a79a94":"#beaa98");
    const sky=paint(k===0?"#c5b5a7":"#ccb7a3");
    function sample(i){
      const theta=i*circle/count;
      const distance=r*(k===0?2.16:1.75);
      const h=(.19+.047*sin(theta*7)+.035*sin(theta*19)+.034*sin(theta*4)+.034*rand()-.085*k)*distance;
      const p=[cx+cos(theta)*distance,-.54,cz+sin(theta)*distance];
      return [p,vec(p,0,h,0)];
    }
    const first=sample(0);
    let last=first;
    for(let i=1;i<=count;i++){
      const next=i===count?first:sample(i);
      quad(last[0],next[0],next[1],last[1],sky,shade(ridge,.94+rand()*.08));
      last=next;
    }
  }
  const town=["#c89576","#cc9f7d","#d4ab86","#c3896d","#dcb498"];
  for(let i=0;i<42;i++){
    const a=i*circle/42,rad=r*(1+rand()*.3),w=4.5+rand()*5;
    const x=cx+rad*cos(a),z=cz+rad*sin(a),h=2.3+rand()*4.6;
    const c=paint(town[Math.floor(rand()*town.length)]);
    block(x,-.45,z,w,h,4.7,c);
    block(x,h-.56,z,w+.14,.22,4.82,shade(c,1.12));
    block(x+.6,h-.38,z-.4,2.4,.4+rand(),1.7,shade(c,.96));
    const side=sin(a)>0?-1:1;
    for(let j=-1;j<2;j++){
      block(x+w*j*.27,h-2.37,z+side*2.35,.67,1,.045,paint(night&&rand()>.67?"#fac884":"#6c5345"));
    }
    if(i%5===0)plants.palm(x-2,-.18,z-3,h+1.6,.37,true);
  }
  for(const a of [.74,3.8]){
    const x=cx+1.28*r*cos(a),z=cz+1.28*r*sin(a),clay=paint("#bb825e");
    block(x,0,z,2.1,10.4,2.1,clay);
    block(x,9.3,z,2.13,.53,2.13,paint("#547971"));
    block(x,10.38,z,2.22,.16,2.22,paint("#caa27e"));
    block(x,10.46,z,1.04,1.9,1.04,clay);
    tube([x,12.36,z],[x,13.07,z],.82,0,paint("#477061"),4);
  }
  distant.finish(group,"Atlas · horizon",false);
}

// A soft ground contact under each planting. Baked vertex alpha is shared
// by all footprints and independent of the time of day.
function contacts(group,warm=false){
  const pos=[],tints=[],index=[];
  function add(x,y,z,r){
    const j=pos.length/3,h=y+.002;
    pos.push(x,h,z);
    const tone=warm?[1,.455,.12]:[.026,.015,.008];
    tints.push(...tone,warm?.52:.69);
    for(let i=0;i<10;i++){
      const a=i*circle/10;
      pos.push(x+r*cos(a),h,z+r*sin(a));
      tints.push(...tone,0);
      index.push(j,j+1+(i+1)%10,j+1+i);
    }
  }
  function finish(){
    const geo=new BufferGeometry();
    geo.setAttribute("position",new Float32BufferAttribute(pos,3));
    geo.setAttribute("color",new Float32BufferAttribute(tints,4));
    geo.setIndex(index);
    const mat=new MeshBasicMaterial({vertexColors:true,transparent:true,depthWrite:false});
    const mesh=new Mesh(geo,mat);
    mesh.name=warm?"Halos de nuit":"Ombres de contact";
    group.add(mesh);
  }
  return {add,finish};
}

// Both north and south entries occur in the approved R+1/R+2 generator.
export function gardenEntrance(model){
  const door=model.parts.find(p=>p.kind==="door"&&p.index===0&&
    p.u-p.x>p.v-p.y&&(p.v>model.D-model.T||p.y<model.T));
  const north=!door||door.v>model.D-model.T;
  return {x:(door?(door.x+door.u)/2:model.W/2)/1000,
    z:north?-model.D/1000:0,sign:north?-1:1};
}

export function buildGarden(group,model,options={}){
  const W=model.W/1000,D=model.D/1000,centerX=W/2,centerZ=-D/2;
  const {x:door,z:edge,sign}=gardenEntrance(model);
  const front=distance=>edge+distance*sign;
  const {garden="riad",night=false,detail=true}=options;
  const size=Math.max(38,W*2.7,D*2.7);
  const dry=garden==="dry";
  if(garden==="none"){
    surface(group,"Parvis",centerX,centerZ,5*size,5*size,-.035,"stone",detail);
    return;
  }
  const plants=batch(),gardenBeds=batch(),lanterns=batch();
  const {block,paint}=gardenBeds;
  const shadePlants=contacts(group),glow=night?contacts(group,true):null;
  plants.contact=shadePlants.add;
  const flora=nursery(plants,seed(437),detail,dry);
  const rand=seed(436),ground=-.157;
  surface(group,"Sol",centerX,centerZ,5*size,5*size,ground,"earth",detail);
  const coping=paint(dry?"#d3b797":"#d6c6ae"),path=paint("#d6c6ad");
  // A perimeter terrace floats 15 cm above the garden, below the sill.
  block(centerX,ground-.04,centerZ,W+2.42,.155,D+2.42,paint("#b29b80"));
  surface(group,"Terrasse",centerX,centerZ,W+2.42,D+2.42,-.038,dry?"dry":"stone",detail);
  const width=2.12;
  // Extend the front path to the neutral public paving beyond the plot.
  block(centerX,ground-.04,front(11.45),W+23,.136,2.0,paint("#bca88c"));
  block(centerX,ground-.04,front(14.55),W+48,.07,4.2,paint("#8e8173"));
  block(centerX,ground-.04,front(17.37),W+48,.136,1.44,paint("#c8b49b"));
  block(centerX,-.105,front(-D-3.85),W+4.4,.46,.24,paint("#bc8d6a"));
  block(centerX,.355,front(-D-3.85),W+4.56,.058,.33,paint("#e5c7a8"));
  for(let i=0;i<14;i++){
    const d=1.21+.323+i*.66;
    block(door,ground-.012,front(d),width,.124,.64,shade(path,.94+rand()*.1));
  }
  // Restrained lighting along the path. Decoration stays clear of the door.
  for(const s of [-1,1]){
    const x=door+s*(width*.5+.17);
    for(const d of [1.71,4.55,7.39]){
      block(x,ground,front(d),.11,.44,.11,paint("#46382b"));
      shadePlants.add(x,ground,front(d),.28);
      glow?.add(x,ground,front(d),1.08);
      block(x,ground+.59,front(d),.12,.025,.12,paint("#46382b"));
      lanterns.block(x,ground+.44,front(d),.104,.15,.104,
        night?shade(paint("#ffc56b"),3.2):paint("#dfd3b2"));
    }
  }
  // Staggered low beds align with the façade without crossing the access.
  for(const side of [-1,1]){
    const end=side<0?-1.31:W+1.31;
    const start=door+side*(width*.5+.37);
    const span=Math.abs(end-start);
    if(span<.48||Math.sign(end-start)!==side)continue;
    const x=(start+end)/2;
    block(x,ground,front(2.51),span,.22,2.38,coping);
    block(x,.064,front(2.51),span-.17,.003,2.2,paint(dry?"#b79271":"#836347"));
    const n=Math.max(1,Math.floor(span/.67));
    for(let i=0;i<n;i++){
      const xx=start+(i+.5)*(end-start)/n;
      const r=.34+.18*rand();
      if(i%4===0&&!dry)flora.shrub(xx,.07,front(2.25),r*1.25);
      else flora.aloe(xx,.07,front(1.98+rand()*.46),r*1.26);
      flora.aloe(xx+.08,.07,front(2.99+rand()*.2),r,true);
      if(!dry)flora.aloe(xx-.14,.07,front(2.55),r*.69,true);
    }
    const px=door+side*1.12;
    if(px>-.7&&px<W+.7){
      flora.urn(px,-.038,front(.56),side===1?.4:.29);
    }
    // A second border creates foreground depth when the camera is low.
    for(let i=0;i<Math.ceil(span*.84);i++){
      const xx=start+side*(.35+rand()*.45+i*1.16);
      const d=6.9+rand()*1.6;
      if(i%3===0&&!dry)flora.shrub(xx,ground,front(d),.45+.32*rand());
      flora.aloe(xx+.13,ground,front(d+.52),.26+rand()*.49,i%4!==0);
      if(i%3===1)flora.aloe(xx+.41,ground,front(d-.3),.52+rand()*.43);
    }
  }

  const pool=options.pool&&poolFits(model);
  if(pool)basin(group,W+4.5,centerZ,night,detail);
  const height=Math.min(9,Math.max(6.7,model.top/1000*.91));
  flora.palm(-2.87,ground,front(-.72),height*.96,.55);
  if(!pool)flora.palm(W+3.72,ground,front(-1.5),height*1.16,.41);
  if(!dry&&!pool){
    flora.palm(W+4.62,ground,front(-3.1),height*.78,.62);
  }
  for(const s of [-1,1]){
    const x=s<0?-2.29:W+2.28;
    const z=front(-D*.8);
    if((!dry&&!pool)||s<0)flora.olive(x,ground,z,s<0?1.27:1.04);
    for(let k=0;k<Math.min(22,D+5);k++){
      const d=front(1.68-k*.92);
      if(pool&&s>0&&Math.abs(d-centerZ)<4.4)continue;
      if(k%3===1)flora.shrub(x,ground,d,.83);
      flora.aloe(x+s*rand()*.91,ground,d,.53+rand()*.57,k%2===0);
    }
    // Keep the taller secondary palms outside the orbit camera radius.
    flora.palm(centerX+s*(W+4),ground,front(-D-size*.58),height*1.07,.33,true);
    if(!dry)flora.olive(centerX+s*(W*.55+1.68),ground,front(-D-4.9),.91);
  }
  for(let i=0;i<Math.min(22,W+3);i++){
    const x=i-.94;
    if(i%3===0&&!dry)flora.shrub(x,ground,front(-D-2.2),.73);
    flora.aloe(x,ground,front(-D-2.15-rand()*.9),.43+rand()*.51,i%2===1);
  }
  if(glow){
    glow.add(door,-.038,front(.32),.88);
    glow.finish();
  }
  for(let k=0;k<8;k++){
    const x=centerX+(k-3.5)*5.5;
    const d=D+Math.max(size*.67,Math.max(W,D)*2.5)+rand()*2.5;
    block(x,-.17,front(-d),5.46,.75+rand()*.28,.2,paint("#cb9678"));
    block(x,-.135,front(-d-2),5.38,.05,3.8,paint("#b38460"));
    if(k%2===0)flora.palm(x+1.88,ground,front(-d-.45),5.25+rand()*2,.4,true);
  }
  shadePlants.finish();
  skyline(group,centerX,centerZ,size,night,nursery(gardenBeds,seed(477),false,dry));
  gardenBeds.finish(group,"Parvis · accès",true);
  plants.finish(group,"Jardin",true);
  lanterns.finish(group,"Luminaires",false,true);
}

// Option d'esquisse indépendante des quantités et de la structure. Le
// dégagement inclut les margelles de 25 cm. Un site absent reste fictif.
export function poolFits(model){
  return model.D>=7000&&(model.allowance?.east??Infinity)>=6150;
}
function basin(group,x,z,night,detail) {
  const rim=batch(),stone=rim.paint("#e2ccae");
  for(const s of [-1,1]){
    for(let i=0;i<10;i++)rim.block(x+s*1.525,-.16,z-2.925+i*.65,.25,.12,.645,stone);
    for(let i=0;i<4;i++)rim.block(x-1.05+i*.7,-.16,z+s*3.125,.695,.12,.25,stone);
  }
  rim.block(x-2.03,-.16,z,.76,.116,6.5,rim.paint("#ccb699"));
  rim.finish(group,"SMK Deck",true);
  const n=detail?256:96,bits=new Uint8Array(n*n*4);
  for(let i=0;i<n;i++)for(let j=0;j<n;j++){
    const u=i*circle/n,v=j*circle/n;
    const a=sin(4*u+sin(6*v)+.45*sin(3*v-2*u)),b=sin(7*v+sin(3*u+v));
    const k=14*a+9*b+57*Math.pow(1-Math.abs(a*b),12);
    bits.set([36+k,131+k,142+k*.87,255],4*(i+n*j));
  }
  const map=new DataTexture(bits,n,n);
  map.needsUpdate=true;map.generateMipmaps=true;
  map.colorSpace=SRGBColorSpace;map.minFilter=LinearMipmapLinearFilter;
  map.wrapS=map.wrapT=RepeatWrapping;map.repeat.set(2,4);
  const mesh=new Mesh(new PlaneGeometry(2.8,6),new MeshStandardMaterial({
    map,bumpMap:map,bumpScale:.018,roughness:.16,metalness:.16,
    emissive:night?0x084754:0x000000
  }));
  mesh.name="SMK Basin";mesh.rotation.x=-PI/2;mesh.position.set(x,-.08,z);
  mesh.receiveShadow=true;group.add(mesh);
}
