// Orthographic projection with a per-pixel depth buffer. Model coordinates
// are millimetres. Scan conversion also handles concave outlines and avoids
// drawing the back of a wall through a stair when there is no GPU available.
const colours={
  roof:[225,202,178],parapet:[192,120,93],wall:[239,223,205],partition:[246,238,225],door:[172,114,76],slab:[222,207,187],
  window:[101,165,175],stair:[199,145,85],
};
const rad=Math.PI/180;
export const orientation={azimuth:-32, tilt:42, zoom:1};

export function renderPrisms(ctx, scene, view, floor, spread, cut) {
  const {width:W,height:H}=ctx.canvas;
  const prisms=scene.elements.filter(e=>floor===-1||e.index===floor);
  if (!prisms.length) return;
  const az=view.azimuth*rad, el=view.tilt*rad;
  const ca=Math.cos(az),sa=Math.sin(az),ce=Math.cos(el),se=Math.sin(el);
  const shift=i=>spread&&floor===-1?i*1900:0;
  let l=Infinity,b=Infinity,r=-Infinity,t=-Infinity,low=Infinity,high=-Infinity;
  const surfaces=new Map();
  for(const e of prisms) {
    for(const [x,y] of e.polygon){l=Math.min(l,x);b=Math.min(b,y);r=Math.max(r,x);t=Math.max(t,y);}
    low=Math.min(low,e.z+shift(e.index)); high=Math.max(high,e.z+shift(e.index)+e.height);
    if(e.kind==="slab") surfaces.set(e.index,e.z+e.height);
  }
  const size=Math.hypot(r-l,t-b);
  const scale=Math.min(.94*W/size,.9*H/(size*se+(high-low)*ce))*view.zoom;
  const project=([x,y],z)=>{
    x-=(l+r)/2;y-=(b+t)/2;z-=(high+low)/2;
    const v=x*sa+y*ca;
    return [W/2+(x*ca-y*sa)*scale,H/2-(v*se+z*ce)*scale,z*se-v*ce];
  };
  const image=ctx.createImageData(W,H), buf=image.data;
  const depth=new Float32Array(W*H).fill(-Infinity);
  for(let i=0;i<buf.length;i+=4){buf[i]=251;buf[i+1]=248;buf[i+2]=243;buf[i+3]=255;}
  function face(vertices,colour,light) {
    const rows=vertices.map(v=>v[1]);
    const first=Math.max(0, Math.ceil(Math.min(...rows)-.5));
    const last=Math.min(H, Math.ceil(Math.max(...rows)-.5));
    const rgb=colour.map(v=>Math.min(255,v*light));
    for(let y=first;y<last;y++){
      const pairs=[];
      for(let i=0,j=vertices.length-1;i<vertices.length;j=i++){
        const a=vertices[j],q=vertices[i];
        if((a[1]>y+.5)===(q[1]>y+.5))continue;
        const f=(y+.5-a[1])/(q[1]-a[1]);
        pairs.push([a[0]+f*(q[0]-a[0]),a[2]+f*(q[2]-a[2])]);
      }
      if(pairs.length>2)pairs.sort((a,b)=>a[0]-b[0]);
      else if(pairs.length===2&&pairs[0][0]>pairs[1][0]) pairs.reverse();
      for(let i=1;i<pairs.length;i+=2){
        const [x0,d0]=pairs[i-1],[x1,d1]=pairs[i];
        const start=Math.max(0,Math.ceil(x0-.5)),end=Math.min(W,Math.ceil(x1-.5));
        const slope=(d1-d0)/(x1-x0);
        for(let x=start;x<end;x++){
          const k=y*W+x,z=d0+(x+.5-x0)*slope;
          if(z<=depth[k])continue;
          depth[k]=z;
          buf[k*4]=rgb[0];buf[k*4+1]=rgb[1];buf[k*4+2]=rgb[2];
        }
      }
    }
  }
  for(const {kind,index,z,height,polygon} of prisms) {
    const colour=colours[kind]||colours.wall;
    const limit=cut&&kind!=="stair"?(surfaces.get(index)??0)+1250:Infinity;
    const cap=Math.min(z+height,limit);
    if(cap<=z) continue;
    const up=polygon.map(pt=>project(pt,cap+shift(index)));
    const down=polygon.map(pt=>project(pt,z+shift(index)));
    for(let i=0,j=up.length-1;i<up.length;j=i++){
      const dx=Math.abs(polygon[j][0]-polygon[i][0]),dy=Math.abs(polygon[j][1]-polygon[i][1]);
      face([down[j],down[i],up[i],up[j]],colour,dx>dy?.89:.74);
    }
    face(up,cap<z+height && ["wall","partition"].includes(kind)?[108,84,70]:colour,1.03);
  }
  // Screen-space contours only along actual depth discontinuities.
  const jump=4/scale;
  for(let i=W+1;i<depth.length-W-1;i++){
    if(!Number.isFinite(depth[i]))continue;
    const diff=depth[i]-Math.min(depth[i-1],depth[i+1],depth[i-W],depth[i+W]);
    if(diff>jump)for(let c=0;c<3;c++)buf[i*4+c]*=.67;
  }
  ctx.putImageData(image,0,0);
}
