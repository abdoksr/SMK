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

// Coordinates in metres relative to the position of each fixture.
export function wetFinish(g,a,room,model,detail,illuminate) {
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
  const n=detail?Math.round(span/.065):Math.round(span/.102), rows=detail?Math.ceil(h/.199):10;
  const wall=[room.id,horizontal,Math.round((horizontal?z:x)*1000),lo,hi].join("/");
  if(!finishedWalls.has(g))finishedWalls.set(g,new Set());
  if(!finishedWalls.get(g).has(wall)){
    finishedWalls.get(g).add(wall);
    g.box("mortar",mid,h/2,.006,span,h,.012);
    for(let i=0;i<n;i++)for(let j=0;j<rows;j++){
      const dx=mid+span*((i+.5)/n-.5),dy=(j+.5)*h/rows;
      const seed=Math.sin(23.41*i+7.82*j)*7349.03;
      const tone=Math.floor((seed-Math.floor(seed))*5);
      g.box("glaze"+tone,dx,dy,.015,span/n-.0022,h/rows-.0022,.011,
        .014*Math.sin(61*i+13*j),.032*Math.sin(seed));
    }
  }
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
    const edge=Math.abs(a.r-room.r)<.03?1:Math.abs(a.l-room.l)<.03?-1:0;
    if(edge&&horizontal)g.box("vein",edge*nz*(w/2-.012),h/2,d/2,.02,h,d);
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
