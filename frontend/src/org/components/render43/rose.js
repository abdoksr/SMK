import {roseArch,blindArcades} from "../roseArch";
import {ExtrudeGeometry,Mesh,Shape,Float32BufferAttribute} from "three";

// Applied finish, in front of the existing wall. The arch starts above the lintel.
// Coordinates stay in the original plan until the final THREE conversion.
export function roseReveal(group,material,draw,p,lines,width,floorHeight) {
  const {a,b,z,w,sign,along,origin,kind}=p;
  const cut=lines.map(o=>({start:o.a,span:o.b-o.a,kind:o.kind,z:o.z,height:o.w-o.z,index:o.index}));
  const arch=roseArch(cut[lines.indexOf(p)],cut,width,floorHeight);
  if(!arch)return;
  const {radius,rise,cap,left,right,depth:out}=arch,base=z-arch.base;
  const lo=a-left,hi=b+right;
  draw("render",lo,a,base,w,0,out);
  draw("render",b,hi,base,w,0,out);
  if(kind==="window")draw("render",a,b,base,z,0,out);
  archCap(group,material,{a,w,lo,hi,radius,rise,cap,out,origin,sign,along});
}

export function blindReliefs(group,material,draw,side,model){
  const {along,origin,sign,width,panels}=side;
  if(along&&sign<0)return;
  const mirror=along?sign>0:sign<0;
  const lines=panels.map(p=>({start:mirror?width-p.b:p.a,span:p.b-p.a,kind:p.kind}));
  const limit=model.allowance?.[along?"north":sign>0?"east":"west"]??Infinity;
  for(const band of blindArcades(lines,width,model.crown??model.top)){
    if(band.depth>limit)continue;
    const {span,pad,base,rise,spring,cap,depth}=band;
    const a=mirror?width-band.start-span:band.start,b=a+span;
    const lo=a-pad,hi=b+pad;
    draw("render",lo,a,base,spring,0,depth);
    draw("render",b,hi,base,spring,0,depth);
    if(base>100)draw("render",a,b,base,base+120,0,depth);
    archCap(group,material,{a,w:spring,lo,hi,radius:span/2,rise,cap:cap-spring,out:depth,origin,sign,along});
  }
}

function archCap(group,material,{a,w,lo,hi,radius,rise,cap,out,origin,sign,along}){
  const shape=new Shape();
  shape.moveTo(lo,w);
  shape.lineTo(a,w);
  for(let i=1;i<=32;i++){
    const t=Math.PI*i/32;
    shape.lineTo(a+radius*(1-Math.cos(t)),w+rise*Math.sin(t));
  }
  shape.lineTo(hi,w);
  shape.lineTo(hi,w+cap);
  shape.lineTo(lo,w+cap);
  shape.closePath();
  const mesh=new ExtrudeGeometry(shape,{depth:out,bevelEnabled:false});
  const v=mesh.attributes.position;
  const cols=new Float32Array(v.count*3).fill(1);
  // Flip winding when the projection changes handedness.
  for(let i=0;i<v.count;i++){
    const x=v.getX(i), y=origin+sign*v.getZ(i), h=v.getY(i);
    v.setXYZ(i,(along?x:y)/1000,h/1000,-(along?y:x)/1000);
    mesh.attributes.uv.setXY(i,x/2400,h/2400);
  }
  if((along&&sign===1)||(!along&&sign===-1)){
    const index=[];
    for(let i=0;i<v.count;i+=3)index.push(i,i+2,i+1);
    mesh.setIndex(index);
  }
  mesh.computeVertexNormals();
  mesh.setAttribute("color",new Float32BufferAttribute(cols,3));
  const capMesh=new Mesh(mesh,material);
  capMesh.name="SMK / shell / Arc · parement indicatif";
  capMesh.castShadow=capMesh.receiveShadow=true;
  group.add(capMesh);
}
