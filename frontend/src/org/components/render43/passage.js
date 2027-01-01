// Plan space in millimetres. Four-connected, no corner cutting. A sample is
// the centre of an axis-aligned square. Dilating each rectangle by half its
// side is exact for this probe. Open doors are reduced to their clear width.
const step=50;
export const probes=[600,750,900];
function inside(x,y,poly){
  let test=false;
  for(let i=0,j=poly.length-1;i<poly.length;j=i++){
    const [a,b]=poly[i],[c,d]=poly[j];
    if((b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a)test=!test;
  }
  return test;
}
function bounds(points){
  const x=points.map(p=>p[0]),y=points.map(p=>p[1]);
  return [Math.min(...x),Math.min(...y),Math.max(...x),Math.max(...y)];
}
export function passage(model,index,width=600,furnished=true){
  const floor=model.floors[index],stairs=floor?.level?.stairs;
  const {W,D,H,T}=model;
  const cols=Math.floor(W/step)+1,rows=Math.floor(D/step)+1,len=rows*cols;
  if(!floor?.cells?.length||!floor.openings||!stairs?.box||!probes.includes(width)||
    !Number.isSafeInteger(len)||len>500000||!T)return null;
  const half=width/2,free=new Uint8Array(len).fill(1);
  function block(x,y,u,v){
    const l=Math.max(0,Math.floor((x-half)/step)+1),r=Math.min(cols,Math.ceil((u+half)/step));
    const a=Math.max(0,Math.floor((y-half)/step)+1),b=Math.min(rows,Math.ceil((v+half)/step));
    if(r>l)for(let j=a;j<b;j++)free.fill(0,j*cols+l,j*cols+r);
  }
  block(0,0,W,T);block(0,D-T,W,D);block(0,0,T,D);block(W-T,0,W,D);
  block(...stairs.box);
  for(const p of model.parts){
    if(p.index===index&&["wall","partition","window"].includes(p.kind)&&p.z<index*H+1800&&p.w>index*H)
      block(p.x,p.y,p.u,p.v);
  }
  for(const o of floor.objects||[])if(furnished||o.kind==="guardrail")block(...bounds(o.polygon));
  let origin;
  for(const o of floor.openings){
    if(o.kind!=="door")continue;
    if(!Array.isArray(o.box)||!Number.isFinite(o.clear))return null;
    const [x,y,u,v]=o.box,along=u-x>v-y;
    const pad=Math.max(0,(Math.max(u-x,v-y)-o.clear)/2);
    if(pad&&along){block(x,y,x+pad,v);block(u-pad,y,u,v);}
    if(pad&&!along){block(x,y,u,y+pad);block(x,v-pad,u,v);}
    if(index===0&&(o.a===0||o.b===0)){
      if(o.clear<width)return null;
      const d=T+half;
      origin=along?[(x+u)/2,y<T?d:D-d]:[x<T?d:W-d,(y+v)/2];
    }
  }
  if(index){
    const landing=floor.cells.find(c=>c.number===floor.level.landing_cell);
    if(!landing)return null;
    const [x,y,u,v]=stairs.box;
    const [l,b,r,t]=bounds(landing.polygon);
    const mid=(x+u)/2;
    origin=[Math.max(l+half,Math.min(r-half,mid)),Math.abs(t-y)<Math.abs(b-v)?t-half:b+half];
  }
  if(!origin)return null;
  const at=i=>[(i%cols)*step,Math.floor(i/cols)*step];
  let seed=-1,best=Infinity;
  for(let i=0;i<len;i++){
    if(!free[i])continue;
    const [x,y]=at(i),d=(x-origin[0])**2+(y-origin[1])**2;
    if(d<best&&d<=step*step*2){best=d;seed=i;}
  }
  if(seed===-1)return null;
  const queue=new Int32Array(len),parent=new Int32Array(len).fill(-1);
  let count=1;
  queue[0]=seed;parent[seed]=seed;
  for(let k=0;k<count;k++){
    const i=queue[k];
    for(const n of [i-1,i+1,i-cols,i+cols]){
      if(!free[n]||parent[n]!==-1)continue;
      queue[count++]=n;parent[n]=i;
    }
  }
  const spans=[];
  for(let row=0;row<rows;row++){
    const stop=(row+1)*cols;
    let i=row*cols;
    while(i<stop){
      if(parent[i]<0){i++;continue;}
      const a=i;
      while(i<stop&&parent[i]>=0)i++;
      spans.push([...at(a), (i-a)*step]);
    }
  }
  // Mark the closest sampled position to each room label. No personal
  // room names, addresses or project identifiers are exported.
  const spaces=floor.cells.filter(c=>c.role!=="stairs").map(c=>{
    const [l,b,r,t]=bounds(c.polygon);
    const [a,d]=c.label||[(l+r)/2,(b+t)/2];
    let last=-1,score=Infinity;
    for(let i=0;i<count;i++){
      const n=queue[i],[x,y]=at(n);
      const dist=(x-a)**2+(y-d)**2;
      if(x>l&&x<r&&y>b&&y<t&&dist<score&&inside(x,y,c.polygon)){score=dist;last=n;}
    }
    const route=[];
    for(let i=last;i!==-1;i=parent[i]){
      route.push(at(i));
      if(i===seed)break;
    }
    return {number:c.number,route:route.reverse(),length:last===-1?null:(route.length-1)*step};
  });
  return {step,width,origin:at(seed),spans,spaces,centres:count};
}
