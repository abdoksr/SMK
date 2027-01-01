// Orthographic solid renderer. CPU scan conversion and a directional shadow map
// keep linked sections usable on laptops and phones without requiring WebGL.
const paints={
  roof:[225,202,178],parapet:[192,120,93],slab:[210,200,182],wall:[246,237,217],partition:[254,248,237],
  window:[122,174,184],frame:[66,84,86],door:[184,126,78],stair:[202,152,99],
  linen:[133,168,158],cushion:[205,218,206],wood:[201,158,112],ceramic:[240,246,247],cut:[62,81,83],
};
const rad=Math.PI/180;
const canCut=new Set(["slab","wall","partition","stair","roof","parapet"]);
const colour=(ink,f)=>ink.map(c=>Math.round(c*f));
const centre=(a,b)=>(a+b)*.5;

// Each projected face is convex. Fill pixel-centre spans and interpolate
// depth linearly along the horizontal scanline.
function stamp(points,ink,W,H,depth,data) {
  const ymin=Math.max(0,Math.ceil(Math.min(...points.map(p=>p[1]))-.5));
  const ymax=Math.min(H,Math.ceil(Math.max(...points.map(p=>p[1]))-.5));
  for(let y=ymin;y<ymax;y++){
    let left=Infinity, right=-Infinity, near, far;
    for(let i=0;i<4;i++){
      const a=points[i], b=points[(i+1)%4];
      if ((a[1]>y+.5)===(b[1]>y+.5)) continue;
      const t=(y+.5-a[1])/(b[1]-a[1]);
      const x=a[0]+t*(b[0]-a[0]), z=a[2]+t*(b[2]-a[2]);
      if(x<left){left=x;near=z;}
      if(x>right){right=x;far=z;}
    }
    const start=Math.max(0,Math.ceil(left-.5)), end=Math.min(W,Math.ceil(right-.5));
    const dz=(far-near)/(right-left);
    for(let x=start;x<end;x++){
      const pos=y*W+x, z=near+(x+.5-left)*dz;
      if(z<=depth[pos]) continue;
      depth[pos]=z;
      if(data){
        data[pos*4]=ink[0];
        data[pos*4+1]=ink[1];
        data[pos*4+2]=ink[2];
        data[pos*4+3]=255;
      }
    }
  }
}

function projectBoxes(boxes,project,positiveX,positiveY,W,H,data) {
  const depth=new Float32Array(W*H).fill(-Infinity);
  for(const {x,y,z,u,v,w,kind,edge} of boxes) {
    const bottom=[project(x,y,z),project(u,y,z),project(u,v,z),project(x,v,z)];
    const top=[project(x,y,w),project(u,y,w),project(u,v,w),project(x,v,w)];
    const ink=(face,f)=>face&&canCut.has(kind)&&edge===face ? paints.cut : colour(paints[kind],f);
    const side=(i,j,face,f)=>stamp([bottom[i],bottom[j],top[j],top[i]],ink(face,f),W,H,depth,data);
    if(positiveX)side(1,2,"",.76);
    else side(0,3,"x",.84);
    if(positiveY)side(2,3,"",.72);
    else side(0,1,"y",.98);
    stamp(top,ink("z",1.01),W,H,depth,data);
  }
  return depth;
}

export function paintModel(ctx,boxes,view,fast=false) {
  if(!boxes.length) return;
  const {width:W,height:H}=ctx.canvas;
  const ca=Math.cos(view.az*rad), sa=Math.sin(view.az*rad);
  const ce=Math.cos(view.tilt*rad), se=Math.sin(view.tilt*rad);
  const x0=Math.min(...boxes.map(p=>p.x)), x1=Math.max(...boxes.map(p=>p.u));
  const y0=Math.min(...boxes.map(p=>p.y)), y1=Math.max(...boxes.map(p=>p.v));
  const z0=Math.min(...boxes.map(p=>p.z)), z1=Math.max(...boxes.map(p=>p.w));
  const spanU=Math.abs((x1-x0)*ca)+Math.abs((y1-y0)*sa);
  const spanV=(Math.abs((x1-x0)*sa)+Math.abs((y1-y0)*ca))*se+(z1-z0)*ce;
  const scale=Math.min(.91*W/spanU,.88*H/spanV)*view.zoom;
  const cx=W*(.5+view.px), cy=H*(.51+view.py);
  const mx=centre(x0,x1), my=centre(y0,y1), mz=centre(z0,z1);
  function camera(x,y,z){
    x-=mx;y-=my;z-=mz;
    const across=ca*x-sa*y, away=sa*x+ca*y;
    return [cx+across*scale,cy-(away*se+z*ce)*scale,z*se-away*ce];
  }
  const image=ctx.createImageData(W,H), data=image.data;
  const depth=projectBoxes(boxes,camera,sa<0,ca<0,W,H,data);
  const jump=4.5/scale;
  const resolution=720;
  const light=resolution/Math.max(x1-x0+.56*(z1-z0),y1-y0+.42*(z1-z0));
  const sun=(x,y,z)=>[(x-x0+.56*(z-z0))*light,(y-y0+.42*(z-z0))*light,z];
  const shadows=fast?null:projectBoxes(boxes,sun,false,false,resolution,resolution);
  const bias=3.0/light;
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
    const i=y*W+x, d=depth[i];
    if(d===-Infinity)continue;
    let factor=1;
    if(shadows) {
      // Reconstruct the visible point, then compare it to the sun's depth.
      const u=(x+.5-cx)/scale, v=(cy-y-.5)/scale;
      const b=v*se-d*ce, z=mz+v*ce+d*se;
      const sx=(mx+ca*u+sa*b-x0+.56*(z-z0))*light;
      const sy=(my-sa*u+ca*b-y0+.42*(z-z0))*light;
      const k=Math.floor(sx)+resolution*Math.floor(sy);
      if(shadows[k]>z+bias)factor=.80;
    }
    if(x>0 && y>0 && x<W-1 && y<H-1){
      const diff=d-Math.min(depth[i-1],depth[i+1],depth[i-W],depth[i+W]);
      if(diff>jump)factor*=.58;
    }
    if(factor<1)for(let k=4*i;k<4*i+3;k++)data[k]*=factor;
  }
  ctx.putImageData(image,0,0);
}
