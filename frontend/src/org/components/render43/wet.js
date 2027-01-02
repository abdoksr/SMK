// A single bed of tiles when fixtures share the same uninterrupted wall.
const finishedWalls=new WeakMap();

function dispenser(g,x,y,z,size){
  const profile=[[0,0],[.03,0],[.033,.008],[.033,.105],[.029,.117],[.014,.125],[.014,.137],[0,.137]];
  g.turn("amber",x,y,z,profile.map(([r,h])=>[r*size,h*size]),16);
  g.cone("milk",x,y+.062*size,z,.0333*size,.0333*size,.051*size);
  g.cone("dark",x,y+.147*size,z,.008*size,.015*size,.025*size);
  g.box("dark",x+.016*size,y+.16*size,z,.049*size,.007*size,.012*size);
}

function sconce(g,x,detail){
  // Concave leaf-shaped backplate, wall fixing and frosted globe.
  g.surface("metal",detail?16:6,detail?24:9,(t,v)=>{
    const u=t*2-1;
    return [x+u*(.029+.081*Math.sin(Math.PI*v)**.59),
      1.436+v*.39+.032*u*v,.033+.041*u*u+.016*(v-.53)**2];
  });
  g.cone("metal",x,1.52,.083,.012,.012,.126,Math.PI/2);
  g.turn("metal",x,1.45,.14,[[.008,0],[.022,.052],[.036,.068],[.029,.085],[.021,.096],[.046,.123]],16);
  g.sphere("bulb",x,1.622,.14,.065,.065,.065);
}

function handTowel(g){
  const tx=.627;
  g.cone("metal",tx,1.238,.057,.018,.018,.075,Math.PI/2);
  g.surface("metal",48,8,(u,v)=>{
    const theta=u*2*Math.PI,phi=v*2*Math.PI;
    const ring=.124+.006*Math.cos(phi);
    return [tx+ring*Math.cos(theta),1.114+ring*Math.sin(theta),.089+.006*Math.sin(phi)];
  });
  g.surface("cloth",32,14,(t,s)=>{
    const u=t-.5;
    return [tx+u*(.128+.124*s),1.003-s*.382-.034*Math.sin(Math.PI*s)+.018*Math.cos(6.28*u),
      .112+.019*Math.sin(28*u+.5*s)*(.41+.59*s)];
  });
  g.soft("cloth",tx,1.008,.089,.126,.069,.061,.023);
}

function tileWall(g,room,mid,span,h,detail,key){
  const wall=[room.id,...key].join("/");
  if(!finishedWalls.has(g))finishedWalls.set(g,new Set());
  if(finishedWalls.get(g).has(wall))return;
  finishedWalls.get(g).add(wall);
  const cols=Math.max(1,Math.round(span/(detail?.065:.102))),rows=detail?Math.ceil(h/.199):10;
  g.box("mortar",mid,h/2,.006,span,h,.012);
  for(let i=0;i<cols;i++)for(let j=0;j<rows;j++){
    const dx=mid+span*((i+.5)/cols-.5),dy=(j+.5)*h/rows;
    const seed=Math.sin(23.41*i+7.82*j)*7349.03;
    const tone=Math.floor((seed-Math.floor(seed))*5);
    g.tile("glaze"+tone,dx,dy,.0205,span/cols-.0022,h/rows-.0022,
      .014*Math.sin(61*i+13*j),.032*Math.sin(seed));
  }
}

// Match the offline shower return. Stop at a real opening and leave the
// opposite vanity wall to its own uninterrupted field of tile.
function showerReturn(g,a,room,model,detail,bath,nz,h){
  const rear=nz>0?room.f:room.b;
  for(const side of [-1,1]){
    const x=side<0?room.l:room.r;
    if(Math.abs(x-(side<0?a.l:a.r))>.03)continue;
    if(room.items.some(o=>o.kind==="basin"&&Math.min(Math.abs(o.l-x),Math.abs(o.r-x))<.03))continue;
    let reach=Math.min(room.d,bath==="wine"?Math.max(1.35,a.d):3.8);
    for(const p of model.parts){
      if(p.index!==room.index||!["door","window"].includes(p.kind)||Math.abs((p.x+p.u)/2000-x)>.22)continue;
      const ends=[-p.v/1000,-p.y/1000].map(z=>(z-rear)*nz);
      if(Math.max(...ends)>0)reach=Math.min(reach,Math.min(...ends)-.035);
    }
    if(reach<=.10)continue;
    g.face(x,room.alt,rear+nz*reach/2,-side*Math.PI/2);
    if(bath==="wine")g.box("vein",0,h/2,.012,reach,h,.022);
    else tileWall(g,room,0,reach,h,detail,["return",side,rear,reach]);
  }
}

// The arched display in the Cycles reflection needs real support. Keep the
// full-width jamb margin and reject openings above a continuous low sill.
export function wcDisplay(g,a,room,model,detail,illuminate){
  const radius=Math.min(.312,a.W*.477),high=Math.min(model.H/1000-.5,2.343),base=1.181;
  if(radius<.184||high-base<.977||a.D<.24)return;
  const nx=Math.sin(a.angle),nz=Math.cos(a.angle),along=Math.abs(nz)>.5;
  const x=a.x-nx*a.D/2,z=a.z-nz*a.D/2;
  const wall=along?-z:x,centre=along?x:-z;
  let solid=false;
  for(const p of model.parts){
    if(p.index!==room.index)continue;
    const [near,far,lo,hi]=(along?[p.y,p.v,p.x,p.u]:[p.x,p.u,p.y,p.v]).map(mm=>mm/1000);
    if(Math.max(near-wall,wall-far)>.212)continue;
    if(["door","window"].includes(p.kind)&&lo<centre+radius+.032&&hi>centre-radius-.032)return;
    if(["wall","partition"].includes(p.kind)&&p.z/1000<=room.alt+base&&p.w/1000>=room.alt+high&&
        Math.min(Math.abs(near-wall),Math.abs(far-wall))<.003&&lo<centre-radius&&hi>centre+radius)solid=true;
  }
  if(!solid)return;
  g.face(x,room.alt,z,a.angle);
  const crown=high-radius,lower=base+.042,upper=lower+.397;
  for(const [key,r,offset] of [["wood",radius,.054],["metal",radius-.019,.057],["stucco",radius-.026,.059]]){
    g.surface(key,detail?32:16,1,(u,v)=>{
      const phi=(1-u)*Math.PI;
      return [r*Math.cos(phi),base+v*(crown-base+r*Math.sin(phi)),offset];
    });
  }
  for(const shelf of [lower,upper]){
    g.box("wood",0,shelf,.106,2*radius,.029,.152);
    g.box("metal",0,shelf+.003,.18,2*radius-.012,.006,.009);
  }
  if(detail){
    g.box("bulb",0,upper-.017,.132,radius*1.72,.003,.022);
    illuminate?.(x+nx*.168,room.alt+upper-.052,z+nz*.168,.061);
    for(let i=0;i<2;i++){
      const k=i===0?.87:.55;
      g.turn("leaf",(i*.49-.44)*radius,upper+.014,.118,[[0,0],[.038,.002],[.059,.066],
        [.054,.101],[.026,.133],[.015,.167],[.019,.171],[.018,.174],[.014,.171]].map(v=>v.map(t=>t*k)));
      for(let j=0;j<3;j++)g.soft("cloth",(.53-i*1.06)*radius,lower+.041+.052*j,.111,radius*.817,.052,.121,.021);
    }
  }
}

// Coordinates in metres relative to the position of each fixture.
export function wetFinish(g,a,room,model,detail,illuminate,bath) {
  const basin=a.kind==="basin";
  let angle=a.angle;
  if(!basin && Math.min(a.f-room.f,room.b-a.b)<.04)angle=a.f-room.f<.04?0:Math.PI;
  const horizontal=Math.abs(Math.cos(angle))>.5;
  const w=horizontal?a.w:a.d,d=horizontal?a.d:a.w;
  const nx=Math.sin(angle),nz=Math.cos(angle),x=a.x-nx*d/2,z=a.z-nz*d/2;
  if(Math.min(Math.abs(room.l-x),Math.abs(room.r-x),Math.abs(room.f-z),Math.abs(room.b-z))>.042)return;
  const u=horizontal?x:z,h=model.H/1000-.2;
  let lo=horizontal?room.l:room.f,hi=horizontal?room.r:room.b;
  for(const p of model.parts){
    if(!["door","window"].includes(p.kind)||p.index!==room.index)continue;
    if(Math.abs(horizontal?-(p.y+p.v)/2000-z:(p.x+p.u)/2000-x)>.22)continue;
    const [start,end]=horizontal?[p.x/1000,p.u/1000]:[-p.v/1000,-p.y/1000];
    if(end<=u)lo=Math.max(lo,end+.045);
    else if(start>=u)hi=Math.min(hi,start-.045);
    else return;
  }
  const span=Math.min(hi-lo,3.8);
  if(span<w-.01)return;
  const mid=(Math.min(hi-span/2,Math.max(lo+span/2,u))-u)*(horizontal?nz:-nx);
  g.face(x,room.alt,z,angle);
  tileWall(g,room,mid,span,h,detail,[horizontal,Math.round((horizontal?z:x)*1000),lo,hi]);
  if(!basin){
    g.cone("metal",0,2.185,.21,.013,.013,.401,Math.PI/2);
    g.cone("metal",0,2.155,.41,.013,.013,.068);
    g.soft("metal",0,2.122,.41,.278,.026,.25,.008);
    if(detail){
      for(let i=-4;i<=4;i++)for(let j=-3;j<=3;j++)
        g.cone("dark",i*.028,2.106,.41+j*.03,.003,.003,.006);
      // The flexible hose follows a hanging U between the hand piece and mixer.
      const hx=-w*.32;
      g.cone("metal",hx,1.228,.134,.015,.015,.274);
      g.cone("metal",hx,1.12,.08,.019,.019,.108,Math.PI/2);
      g.surface("dark",8,32,(u,v)=>{
        const t=u*2*Math.PI;
        return [hx+.10*v-.006*Math.cos(t),1.105-.52*Math.sin(v*Math.PI)-.11*v,
          .133+.021*Math.sin(v*Math.PI)+.006*Math.sin(t)];
      });
    }
    g.soft("metal",-w*.22,1.04,.05,.118,.217,.071,.02);
    g.cone("metal",-w*.22,1.045,.098,.016,.016,.065,Math.PI/2);
    g.cone("metal",-w*.22,1.006,.12,.016,.016,.076);
    const sx=w*.194,sw=Math.min(.485,w*.528);
    for(const level of [1.131,1.462])g.box("vein",sx,level,.098,sw,.026,.148);
    for(const sign of [-1,1])g.box("metal",sx+sign*(sw*.5-.005),1.296,.098,.01,.319,.143);
    g.box("bulb",sx,1.445,.128,sw-.028,.008,.012);
    illuminate?.(x+sx*nz+.197*nx,room.alt+1.36,z-sx*nx+.197*nz,.15);
    if(sw>.28)for(let j=-1;j<=1;j++)dispenser(g,sx+j*sw*.208,1.144,.086,(1.13+j*.16)*Math.min(1,sw/.43));
    if(horizontal)showerReturn(g,a,room,model,detail,bath,nz,h);
    return;
  }
  g.box("wood",0,.46,d/2,w-.012,.45,d-.018);
  g.box("vein",0,.742,d/2,w,.112,d);
  g.box("vein",0,.935,.039,w,.3,.045);
  if(detail){
    // Vary the outside of the stone without displacing the water line inside.
    g.surface("travertine",86,17,(u,t)=>{
      const theta=u*Math.PI*2;
      const grain=.0036*Math.sin(13*theta+3*t)+.0023*Math.cos(21*theta-13*t)+.0018*Math.sin(57*theta+21*t);
      const r=.108+.05*Math.sin(t*Math.PI*.72)**.44+(.68+.32*t)*grain;
      return [r*Math.cos(theta),.797+.125*t,d*.586-r*Math.sin(theta)];
    });
    g.turn("travertine",0,.797,d*.586,[[.146,.121],[.161,.124],[.154,.128],[.137,.124],[.122,.08],[.056,.045],[0,.042]],58);
    g.cone("metal",0,.841,d*.586,.018,.018,.005);
  }else g.turn("travertine",0,.797,d*.586,[[0,0],[.103,.002],[.158,.032],[.161,.11],[.152,.125],[.137,.12],[.123,.081],[.056,.045],[0,.042]],40);
  g.cone("metal",0,1.057,.128,.012,.012,.166,Math.PI/2);
  g.cone("metal",0,1.036,.205,.013,.012,.06);
  const free=span/2-Math.abs(mid),rx=Math.min(.327,free*.565);
  for(const s of [-1,1]){
    g.cone("metal",.127*s,1.057,.069,.039,.039,.018,Math.PI/2);
    g.cone("metal",.127*s,1.057,.086,.023,.023,.038,Math.PI/2);
    if(detail){
      g.box("wood",s*w*.242,.456,d-.004,.476*w,.426,.019);
      g.box("metal",s*.023,.534,d+.009,.006,.123,.019);
    }
    if(free>=rx+.361){
      const offset=s*(rx+.234);
      sconce(g,offset,detail);
      illuminate?.(x+offset*nz+.205*nx,room.alt+1.622,z-offset*nx+.205*nz,.46);
    }
  }
  if(detail&&free>.83)handTowel(g);
  if(w>=.49)dispenser(g,w*.383,.798,.115,.807);
  if(rx>.13)for(const [key,r,offset] of [["metal",1.022,.057],["silver",1,.058]]){
    g.surface(key,64,2,(t,f)=>{
      const theta=t*Math.PI*2;
      return [r*f*(rx*Math.cos(theta)*(1-.097*Math.sin(3*theta))+.047*Math.sin(theta)),
        1.613+r*f*(.463*Math.sin(theta)+.017*Math.cos(2*theta)+.065*Math.cos(theta)),offset];
    });
  }
  return true;
}

// Door-centre eye just inside the authored room. A generic vanity shot
// cannot tell a reviewer what is visible from the corridor.
export function thresholdView(room,floor,free){
  for(const door of floor.openings||[]){
    if(door.kind!=="door"||![door.a,door.b].includes(room.cell.number)||door.box?.length!==4)continue;
    const [l,b,r,t]=door.box.map(mm=>mm/1000);
    const x=(l+r)/2,z=-(b+t)/2;
    const across=r-l>t-b;
    if(across?Math.min(Math.abs(room.b+b),Math.abs(room.f+t))>.005&&
        Math.min(Math.abs(room.b+t),Math.abs(room.f+b))>.005:
        Math.min(Math.abs(room.l-r),Math.abs(room.r-l))>.005)continue;
    const eyeX=across?x:(x<room.x?room.l+.06:room.r-.06);
    const eyeZ=across?(z<room.z?room.f+.06:room.b-.06):z;
    if(!free(eyeX,eyeZ))continue;
    const level=room.index?"R+"+room.index:"RDC";
    // Keep the eye on the opening centreline. Look slightly towards the
    // middle of the far wall, retaining both sides of the room in view.
    return {id:room.id+"-threshold",room:room.id,fr:"Salle d’eau · seuil "+level,
      en:"Bath · doorway "+(room.index?"L"+room.index:"Ground"),
      eye:[eyeX,room.alt+1.29,eyeZ],
      target:[across?(eyeX+room.x)/2:room.x,room.alt+1.29,across?room.z:(eyeZ+room.z)/2],
      fov:71,shift:-.12,rank:7};
  }
}

// A second view, distinct from a person's view through the door. Cut on
// the inside face of the entrance wall. Keep the optical axis normal to it
// so both rendered scenes retain the same verticals and the same cut.
export function bathSection(room,threshold){
  const basin=room.items.find(a=>a.kind==="basin");
  const tray=room.items.find(a=>a.kind==="shower");
  if(!basin||!tray||room.corner)return;
  const [x,y,z]=threshold.eye;
  const across=Math.abs(z-room.f-.06)<.001||Math.abs(z-room.b+.06)<.001;
  if(!across||Math.abs(x-room.x)>room.w/2-.05)return;
  const face=z<room.z?room.f:room.b,sign=z<room.z?1:-1;
  // Only for a shower opposite the entrance and a lateral vanity.
  if((tray.z-room.z)*sign<=0||Math.min(basin.l-room.l,room.r-basin.r)>.041)return;
  const axis=(x+room.x)*.5;
  const slope=Math.tan(38*Math.PI/180),shift=-.105,edge=.94;
  const height=y-room.alt;
  let setback=.425;
  function fit(left,right,depth,bottom,top){
    const lateral=Math.max(Math.abs(left-axis),Math.abs(right-axis));
    const distance=Math.max(lateral/(1.6*edge*slope),
      (height-bottom)/((edge-shift)*slope),(top-height)/((edge+shift)*slope));
    setback=Math.max(setback,distance-depth);
  }
  for(const a of room.items){
    const d=(a.z-face)*sign;
    if(a.kind==="toilet")fit(a.l,a.r,d-a.d/2,0,.865);
    if(a.kind==="shower")fit(a.l,a.r,d-a.d/2,.045,2.08);
  }
  // Conservative extents for the mirror frame, brass leaves and vanity.
  const centre=(basin.z-face)*sign;
  fit(basin.l,basin.r,centre-basin.d/2,.225,1.09);
  fit(basin.l,basin.r,centre-.364,1.11,2.085);
  if(Math.min(basin.z-room.f,room.b-basin.z)>=.688)
    fit(basin.l,basin.r,centre-.676,1.398,1.88);
  setback=Math.ceil(setback*100)/100;
  if(!Number.isFinite(setback)||setback>1.3)return;
  return {id:room.id+"-cutaway",room:room.id,
    fr:"Salle d’eau · coupe perspective "+(room.index?"R+"+room.index:"RDC"),
    en:"Bath · cutaway "+(room.index?"L"+room.index:"Ground"),
    eye:[axis,y,face-sign*setback],target:[axis,y,room.z],
    cutDoor:{index:room.index,x:x*1000,wall:-face*1000},
    cutNear:setback+.002,fov:71,shift,rank:8};
}

// Full-width walk-in only. Match the two fixed panes and 900 mm central
// opening in the bathroom drawing. The cut model keeps the glass below its cap.
export function showerScreens(g,a,room,cut){
  if(room.corner||a.w<1.79999||a.l-room.l>.001||room.r-a.r>.001||
      Math.min(a.f-room.f,room.b-a.b)>.001)return;
  const w=(a.w-.9)/2,h=cut?1.235:2.06,front=a.d/2-.012;
  for(const side of [-1,1]){
    const x=side*(.45+w/2);
    g.box("screen",x,(h+.053)/2,front,w,h-.053,.01);
    g.box("metal",side*(a.w/2-.013),(h+.053)/2,front,.026,h-.053,.027);
    g.box("metal",x,.056,front,w,.014,.022);
    g.box("metal",side*.457,(h+.053)/2,front,.014,h-.053,.017);
    g.box("metal",x,h,front,w,.012,.018);
  }
}

// The cistern is on the narrow, wall-facing end. Maintain the exact
// footprint even when the WC switches from the east to the west wall.
export function porcelain(g,a){
  const {W:w,D:d}=a;
  const tank=Math.min(.162,d*.255),lip=(d-tank)*.492;
  g.soft("milk",0,.553,-d/2+tank/2,w,.566,tank,.033);
  g.soft("ivory",0,.839,-d/2+tank/2,w,.027,tank,.012);
  g.cone("metal",0,.856,-d/2+tank/2,.031,.031,.01);
  g.soft("milk",0,.184,-d*.058,w*.55,.36,d*.62,.082);
  g.soft("milk",0,.313,tank/2,w*.88,.212,lip*2,.104);
  g.soft("ivory",0,.435,tank/2,w*.87,.034,lip*1.98,.016);
}
