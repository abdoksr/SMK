// P72. Dimensions in metres, common placement rules with the Cycles scene.
// Restrict the art to an unbroken wall facing the short end of the table.
export function diningZone(room,model,top){
  const along=top.w>=top.d,mid=along?top.z:top.x;
  const w=Math.max(top.w,top.d),a=along?w/2+.531:1.19,b=along?1.19:w/2+.531;
  const rug=top.x-a>room.l+.02&&top.x+a<room.r-.02&&top.z-b>room.f+.02&&top.z+b<room.b-.02&&
    !model.parts.some(o=>o.kind==="door"&&o.index===room.index&&o.x/1000<top.x+a+.14&&o.u/1000>top.x-a-.14&&
      -o.v/1000<top.z+b+.14&&-o.y/1000>top.z-b-.14);
  const supports=along?[[top.l-room.l,room.l,Math.PI/2],[room.r-top.r,room.r,-Math.PI/2]]:
    [[top.f-room.f,room.f,0],[room.b-top.b,room.b,Math.PI]];
  const support=supports.sort((u,v)=>u[0]-v[0]).find(([gap,wall,yaw])=>
    gap>.73&&gap<2.41&&model.parts.some(o=>{
      if(!["wall","partition"].includes(o.kind)||o.index!==room.index||
        o.z/1000-room.alt>.19||o.w/1000-room.alt<2.42)return false;
      const edge=along?(yaw>0?o.u:o.x):yaw===0?-o.y:-o.v;
      return Math.abs(edge/1000-wall)<.002&&(along?-o.v:o.x)/1000<mid-.92&&(along?-o.y:o.u)/1000>mid+.92;
    }));
  const art=support&&{x:along?support[1]:mid,z:along?mid:support[1],yaw:support[2]};
  return {rug,art,w,yaw:along?0:Math.PI/2};
}

export function diningDetail(g,room,model,top,height,lamp){
  const {w,yaw,art,rug}=diningZone(room,model,top);
  g.face(top.x,room.alt,top.z,yaw);
  if(rug)g.floor("carpet",0,.012,0,w+1.062,2.38);
  if(height<2.38)return;
  g.box("wood",0,height-.075,0,w*.66,.04,.109);
  for(const sign of [-1,1]){
    const x=sign*w*.312,h=Math.min(2.059,height-.39)-sign*.036;
    const r=Math.min(.223,w*.132);
    g.cone("dark",x,(height+h+.09)/2,0,.005,.005,height-h-.225);
    g.turn("brass",x,h,0,[[.016,.226],[.02,.16],[.029,.146],[r*.3,.093],[r*.63,.053],[r,.027],[r,.019]],40);
    g.turn("alabaster",x,h,0,[[0,-.056],[r*.4,-.043],[r*.78,-.008],[r*.978,.021]],40);
    lamp?.(top.x+x*Math.cos(yaw),room.alt+h-.09,top.z-x*Math.sin(yaw),.54);
  }
  if(!art)return;
  g.face(art.x,room.alt,art.z,art.yaw);
  g.box("wood",0,1.475,.027,1.589,1.246,.046);
  g.box("dark",0,1.475,.051,1.554,1.211,.004);
  g.box("landscape",0,1.475,.058,1.526,1.184,.011);
  g.cone("dark",0,height-.034,.585,.05,.052,.066);
  g.cone("bulb",0,height-.069,.585,.029,.029,.004);
  lamp?.(art.x+Math.sin(art.yaw)*.42,room.alt+height-.43,art.z+Math.cos(art.yaw)*.42,.51);
}
