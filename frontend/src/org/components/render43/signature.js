// P44. All dimensions in metres, +z faces the room after g.face(). These are
// reversible presentation layers on a solid wall, never a cut in the BIM.
const pi=Math.PI;

// Match the stepped imposts and crown in the offline renderer. Descending
// back down the second half allows a single indexed strip for the reveal.
function profile(r,h){
  const side=[[r,.08],[r,1.413],[r*.946,1.413],[r*.946,1.462],[r*.9,1.462],[r*.9,1.508]];
  for(let i=1;i<=32;i++){
    const t=i/32;
    side.push([r*(1-t)*(.9+1.62*t),1.508+(h-1.508)*(1.35*t-.35*t*t)]);
  }
  return side.concat(side.slice(0,-1).reverse().map(([x,y])=>[-x,y]));
}

export function alcove(g,width,height,gap,details) {
  if(width<.81||height<2.25||gap<.16)return;
  const pts=profile(width*.37,Math.min(height-.26,2.53));
  const depth=.159;
  // Every return, including the stepped imposts, has actual physical depth.
  // Texture the back in wall-space to avoid stretching the zellige at the apex.
  const n=(pts.length-1)/2;
  g.surface("oxblood",1,n,(u,v)=>{
    const [x,y]=pts[Math.round(n*v)],s=(2*u-1)*x;
    return [s,y,.044,s*.7,y*.7];
  });
  for(const side of [1,-1]){
    g.surface("stucco",1,n,(u,v)=>{
      const [x,y]=pts[Math.round(n*v)];
      const s=side>0?x+u*(width/2-x):-width/2+u*(width/2-x);
      return [s,y,depth,s,y];
    });
  }
  const peak=pts[n][1], cap=height-.09;
  g.box("stucco",0,(cap+peak)/2,depth-.002,width,cap-peak,.004);
  for(const sign of [-1,1])g.box("stucco",sign*(width/2-.002),cap/2,depth/2,.004,cap,depth);
  for(const [key,z,d] of [["ivory",.044,.032],["bulb",.076,.009],["ivory",.085,depth-.085]]){
    g.surface(key,2*n,1,(u,v)=>{
      const [x,y]=pts[Math.round(2*n*u)];
      return [x,y,z+d*v];
    });
  }

  // Octagonal lantern with suspension and filigree, held above the sofa.
  const h=Math.min(peak-.325,1.794), z=.22;
  g.cone("brass",0,h+.274,z,.007,.007,.085);
  g.box("brass",0,h+.31,z/2,.014,.014,z);
  g.turn("dark",0,h,z,[[.002,-.24],[.019,-.21],[.016,-.17],[.075,-.14],[.09,-.12],
    [.085,-.11],[.079,-.106],[.079,.106],[.092,.12],[.084,.13],[.031,.19],[.022,.23],[.002,.262]],8);
  g.turn("bulb",0,h,z,[[.081,-.101],[.081,.101]],8);
  for(let i=0;i<8;i++){
    const a=i*pi/4;
    g.cone("dark",Math.sin(a)*.082,h,z+.082*Math.cos(a),.006,.006,.22);
  }
  if(details){
    for(let j=-2;j<=2;j++){
      g.turn("brass",0,h+j*.04,z,[[.083,-.004],[.083,.004]],8);
      for(let i=0;i<8;i++){
        const a=(i+.5)*pi/4;
        g.box("dark",.078*Math.sin(a),h+j*.04,z+.078*Math.cos(a),.023,.023,.004,0,a,pi*.25);
      }
    }
  }
}

export function suite(g,width,height,gap) {
  const {box,soft}=g;
  const h=height-.095;
  if(gap<.018||width<.8||h<2.08)return;
  const d=Math.min(.042,gap-.002),n=Math.floor(width/.036);
  box("wood",0,h/2,d*.16,width,h,d*.32);
  for(let i=0;i<n;i++){
    const x=width*((i+.5)/n-.5);
    const y=1.78+.49*Math.sin((i/n-.54)*4.55);
    box("stucco",x,y/2,d*.56,width/n-.003,y,d*.59);
    box("wood",x,(h+y)/2,d*.45,width/n-.006,h-y,d*.7);
  }
  g.surface("bulb",64,1,(u,v)=>{
    const x=(u-.5)*width;
    return [x,1.78+.49*Math.sin((u-.54)*4.55)+v*.019,d];
  });
  for(const k of [-1,1]){
    const x=k*(width*.5-.128);
    soft("rust",x,.94,.034,.248,.97,.053,.026);
    soft("wood",x,.591,.185,.253,.054,.23,.012);
    box("brass",x,1.11,.103,.018,.018,.10);
    g.turn("bulb",x,1.123,.142,[[0,-.103],[.052,-.102],[.052,.101],[0,.101]]);
    for(const y of [1.025,1.22])g.cone("brass",x,y,.142,.054,.054,.014);
  }
}

export function ceiling(g,room,height) {
  const {w,d,x,z,alt}=room;
  if(Math.min(w,d)<2.2||height<2.48)return;
  g.face(x,alt,z);
  for(const [margin,thick,drop,key] of [
    [.092,.1,.08,"stucco"],[.166,.048,.056,"ivory"],[.196,.014,.039,"bulb"],
    [.29,.035,.029,"stucco"]]){
    for(const side of [-1,1]){
      g.box(key,0,height-drop/2,side*(d/2-margin),w-margin*2+thick,drop,thick);
      g.box(key,side*(w/2-margin),height-drop/2,0,thick,drop,d-margin*2-thick);
    }
  }
}

export function pendant(g,room,height) {
  const table=room.items.find(i=>i.kind==="table");
  if(room.subject.kind==="bed"){
    const a=room.subject;
    g.face(a.x,room.alt,a.z,a.angle);
    for(let i=-1;i<=1;i++){
      const x=i*.128,h=height-.649-i*.089;
      g.cone("brass",x,(h+height)/2,.22,.004,.004,height-h);
      g.turn("ceramic",x,h,.22,[[.067,-.127],[.074,-.122],[.074,.039],[.054,.057],[.005,.061]]);
      g.cone("bulb",x,h-.129,.22,.067,.067,.013);
    }
    return;
  }
  g.face(table?.x??room.x,room.alt,table?.z??room.z);
  for(const sign of table?[-1,1]:[0]){
    const x=sign*.294,z=-sign*.048,r=.291+sign*.043,h=height-.755+sign*.123;
    g.cone("brass",x,height-.014,z,.04,.04,.028);
    g.cone("dark",x,(height+h)/2,z,.004,.004,height-h+.082);
    g.turn("alabaster",x,h,z,[[0,-.083],[r*.23,-.077],[r*.49,-.056],[r*.75,-.021],
      [r,.036],[r,.042],[r*.957,.039],[r*.71,-.011],[r*.49,-.036],[0,-.067]],40);
    g.turn("brass",x,h,z,[[r,.036],[r+.001,.042]],40);
  }
}

// A presentation-only tub chair opposite the sofa. Retain the original
// furnishing policy in tight rooms and leave approaches to doors clear.
export function readingChair(g,model,room,eye) {
  const a=room.subject;
  if(a?.kind!=="sofa"||!room.items.some(p=>p.kind==="table"))return;
  const sin=Math.sin(a.angle),cos=Math.cos(a.angle);
  const x=a.x+2.43*sin-.085*cos,z=a.z+2.43*cos+.085*sin;
  if(x<room.l+.47||x>room.r-.47||z<room.f+.47||z>room.b-.47)return;
  const overlaps=(l,r,f,b,buffer)=>x>l-buffer&&x<r+buffer&&z>f-buffer&&z<b+buffer;
  if(room.items.some(p=>overlaps(p.l,p.r,p.f,p.b,.79)))return;
  if(model.parts.some(p=>p.index===room.index&&p.kind==="door"
      &&overlaps(p.x*.001,p.u*.001,-p.v*.001,-p.y*.001,1.02)))return;
  if(eye&&(x-eye[0])**2+(z-eye[2])**2<1.17)return;
  g.face(x,room.alt,z,a.angle+pi+.14);
  g.floor("shadow",0,.018,0,1.45,1.45);
  g.cone("wood",0,.064,0,.32,.32,.094);
  g.turn("cloth",0,0,0,[[0,.097],[.322,.097],[.354,.101],[.381,.132],[.39,.159],[.39,.27],
    [.384,.284],[.358,.29],[.342,.286],[.36,.295],[.375,.309],[.378,.379],[.368,.411],[.325,.425],[0,.431]],40);
  const path=[[.29,0],[.35,0],[.383,.03],[.408,.11],[.411,.5],[.421,.91],[.415,.966],
    [.397,.996],[.361,1],[.332,.98],[.314,.94],[.307,.87],[.293,.61],[.28,.39],[.29,0]];
  g.surface("cloth",48,path.length-1,(u,v)=>{
    const [r,k]=path[Math.round(v*(path.length-1))];
    const theta=(.5-u)*3.91;
    const h=.62+.132*Math.cos(theta)-.076*Math.max(0,Math.abs(theta)-1.43);
    return [r*Math.sin(theta),.158+k*(h-.158),-r*Math.cos(theta),u*3,v];
  });
  for(const sign of [-1,1]){
    g.soft("cloth",sign*.322,.351,.125,.123,.378,.128,.056);
  }
  g.quilt("rust",.026,.522,-.177,.385,.292,.21,-.27,.15,.16);
}

// A low relief woven throw, joining the top to the outside face of the arm.
export function throwOverArm(g,w,d) {
  const half=w/2;
  const path=[[-.366,.439],[-.273,.446],[-.23,.451],[-.206,.525],[-.19,.613],[-.152,.653],[-.089,.657],
    [-.056,.657],[-.026,.653],[-.004,.635],[.012,.602],[.014,.56],[.015,.46],[.015,.3]];
  g.surface("rust",22,path.length-1,(u,v)=>{
    const [x,y]=path[Math.round(v*(path.length-1))];
    const ridge=(.008+.004*v)*Math.cos(32*u+v*5)+.006*Math.cos(12*u-v*2);
    const out=v>.73;
    return [half+x+(out?ridge:0),y+(out?.022*Math.sin(u*14):ridge*.74),d*.398-u*d*.46+.014*Math.sin(9*v+u)];
  });
}

// Sparse real outlines replace the ball-shaped leaves on the presentation view.
export function branches(g,x,y,z,scale=1) {
  const twigs=[[-.23,.61,.026],[.074,.73,-.014],[.25,.498,.074],[-.049,.594,-.082]];
  for(const [dx,dy,dz] of twigs){
    const tx=dx*scale,ty=dy*scale,tz=dz*scale;
    const length=Math.hypot(tx,ty,tz);
    g.box("wood",x+tx/2,y+ty/2,z+tz/2,.0035,length,.0035,
      Math.atan2(tz,ty),0,-Math.asin(tx/length));
    for(let i=0;i<13;i++){
      const f=.48+i*.042,side=i%2?1:-1,a=i*1.33;
      const hx=x+tx*f,hy=y+ty*f,hz=z+tz*f;
      const len=scale*(.062+.018*Math.sin(24*f)),lateral=side*len*(.74+.24*Math.sin(a));
      g.surface("leaf",2,4,(u,v)=>{
        const bend=Math.sin(pi*v);
        return [hx+lateral*v+(u-.5)*bend*.019,
          hy+len*(.47*v+.15*bend)-(u-.5)*bend*.012,
          hz+len*v*Math.sin(a)+.031*bend*(u-.5)];
      });
    }
  }
}

export function duvet(g,w,d) {
  const end=d/2;
  const hem=(u,v)=>{
    const x=(u-.5)*w,bend=Math.max(0,Math.abs(x)-w*.5+.066)/.066;
    const wave=.008*Math.cos(31*u+v*5)+.007*Math.sin(29*u+v*4.3)+.004*Math.sin(55*u+17*v);
    return [x,.555+wave-bend**3*.086,end-.04-v*(d-.632)+.011*Math.sin(u*17)];
  };
  if(d<1||w<.35)return;
  const cols=Math.min(162,Math.max(22,Math.round(w/.022)*2));
  g.soft("cloth",0,.486,.275,w-.028,.103,d-.556,.049);
  g.surface("cloth",cols,17,hem);
  g.soft("pillow",0,.561,-end+.643,w,.073,.191,.035);
  g.surface("rust",cols,12,(u,v)=>{
    const [x,y,z]=hem(u,(.068+v*.425)/(d-.632));
    return [x,y+.014+.003*Math.sin(v*7+u*55),z+.008*Math.cos(17*u)];
  });
}

// A vanity is installed only if the uninterrupted support extends across the
// whole width. Its stool has a separate clearance envelope to the door.
export function dressing(g,model,room,wall,horizontal) {
  const a=room.subject;
  if(a.W<1.2)return;
  const sin=Math.sin(a.angle),cos=Math.cos(a.angle);
  for(const sign of [-1,1]){
    const offset=sign*(a.W/2+1.08);
    const x=horizontal?a.x+cos*offset:wall,z=horizontal?wall:a.z-sin*offset;
    const mid=horizontal?x:z;
    if(mid-.57<(horizontal?room.l:room.f)||mid+.57>(horizontal?room.r:room.b))continue;
    if(!model.parts.some(p=>{
      if(p.index!==room.index||!["wall","partition"].includes(p.kind)
        ||p.z*.001>room.alt+.01||p.w*.001<room.alt+2.22)return false;
      return horizontal?
        Math.min(Math.abs(-p.y*.001-wall),Math.abs(-p.v*.001-wall))<.002
          &&p.x*.001<=mid-.57&&p.u*.001>=mid+.57:
        Math.min(Math.abs(p.x*.001-wall),Math.abs(p.u*.001-wall))<.002
          &&-p.v*.001<=mid-.57&&-p.y*.001>=mid+.57;
    }))continue;
    const px=x+sin*.335,pz=z+cos*.335;
    const near=(l,r,f,b,k)=>px>l-k&&px<r+k&&pz>f-k&&pz<b+k;
    if(room.items.some(p=>near(p.l,p.r,p.f,p.b,.57)))continue;
    if(model.parts.some(p=>p.index===room.index&&p.kind==="door"
        &&near(p.x*.001,p.u*.001,-p.v*.001,-p.y*.001,1)))continue;
    g.face(x,room.alt,z,a.angle);
    g.soft("wood",0,.706,.192,1.062,.124,.384,.015);
    for(let i=0;i<48;i++)g.box("wood",(i-23.5)*.0218,.706,.391,.018,.107,.015);
    g.soft("travertine",0,.784,.201,1.084,.035,.402,.015);
    for(const [key,r,depth] of [["brass",.371,.048],["mirror",.356,.052]]){
      g.surface(key,36,1,(u,v)=>{
        const theta=(1-u)*pi;
        return [r*Math.cos(theta),.898+v*(.799+r*Math.sin(theta)),depth];
      });
    }
    g.turn("ceramic",.312,.802,.191,[[0,0],[.061,.001],[.076,.068],[.069,.133],[.026,.213],[.025,.236]]);
    branches(g,.312,.943,.191,.71);
    g.floor("shadow",-.06,.018,.412,.95,.95);
    g.turn("cloth",-.06,0,.412,[[.001,.023],[.195,.023],[.22,.051],[.22,.338],
      [.21,.381],[.18,.394],[0,.397]],32);
    break;
  }
}
