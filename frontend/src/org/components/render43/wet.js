// Coordinates in metres relative to the position of each fixture.
export function wetFinish(g,a,room,model,detail) {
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
  const span=Math.min(hi-lo,basin?2.45:w+.65);
  if(span<w-.01)return;
  const mid=(Math.min(hi-span/2,Math.max(lo+span/2,u))-u)*(horizontal?nz:-nx);
  g.face(x,room.alt,z,angle);
  const n=detail?Math.round(span/.065):Math.round(span/.102), rows=detail?Math.ceil(h/.199):10;
  g.box("mortar",mid,h/2,.006,span,h,.012);
  for(let i=0;i<n;i++)for(let j=0;j<rows;j++){
    const dx=mid+span*((i+.5)/n-.5),dy=(j+.5)*h/rows;
    g.box("glaze"+((13*i+7*j+i*j)%5),dx,dy,.015,span/n-.0026,h/rows-.0026,.011,.022*Math.sin(61*i+13*j));
  }
  if(!basin){
    g.box("metal",0,2.185,.21,.023,.023,.401);
    g.box("metal",0,2.129,.41,.275,.031,.253);
    g.soft("metal",-w*.22,1.04,.05,.118,.217,.071,.02);
    g.box("vein",w*.203,1.30,.096,w*.55,.042,.16);
    for(let i=0;i<3;i++)g.cone("dark",w*.3-i*.084,1.381,.08,.026,.031,.125-i*.01);
    const edge=Math.abs(a.r-room.r)<.03?1:Math.abs(a.l-room.l)<.03?-1:0;
    if(edge&&horizontal)g.box("vein",edge*nz*(w/2-.012),h/2,d/2,.02,h,d);
    return;
  }
  g.box("wood",0,.46,d/2,w-.012,.45,d-.018);
  g.box("vein",0,.742,d/2,w,.112,d);
  g.box("vein",0,.935,.039,w,.3,.045);
  g.turn("travertine",0,.797,d*.586,[[0,0],[.103,.002],[.158,.032],[.161,.11],[.152,.125],[.137,.12],[.123,.081],[.056,.045],[0,.042]],40);
  g.box("metal",0,1.057,.128,.024,.024,.166);
  g.cone("metal",0,1.036,.205,.013,.012,.06);
  const rx=Math.min(.331,span*.29);
  for(const s of [-1,1]){
    g.box("metal",.127*s,1.035,.069,.042,.043,.039);
    const sx=s*Math.min(span*.42,rx+.173);
    g.soft("metal",sx,1.60,.05,.068,.299,.064,.021);
    g.sphere("bulb",sx,1.61,.10,.057,.057,.057);
  }
  for(const [key,r,offset] of [["metal",1.04,.057],["mirror",1,.058]]){
    g.surface(key,54,4,(t,f)=>{
      const theta=t*Math.PI*2;
      return [r*f*rx*Math.cos(theta)*(1+.11*Math.sin(3*theta)),1.615+r*f*(.48*Math.sin(theta)+.052*Math.cos(2*theta)),offset];
    });
  }
  return true;
}
