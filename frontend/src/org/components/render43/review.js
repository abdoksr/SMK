// P54: coarse, two-way luminance-edge comparison. An alert is not a diagnosis.
// Require an additional user review even for a perfect edge match.
const w=320,h=200;
function edges(rgba){
  const y=new Float32Array(w*h),strength=new Float32Array(w*h);
  let total=0;
  for(let i=0;i<y.length;i++)y[i]=.2126*rgba[4*i]+.7152*rgba[4*i+1]+.0722*rgba[4*i+2];
  for(let j=2;j<h-2;j++)for(let i=2;i<w-2;i++){
    const p=j*w+i;
    const gx=y[p+1]-y[p-1], gy=y[p+w]-y[p-w];
    const g=Math.hypot(gx,gy);
    if(g>25){
      strength[p]=Math.min(120,g);
      total++;
    }
  }
  return {strength,total};
}
// 8 × 5 zones of 40 px. Count support separately in each direction so
// a missing opening is not diluted by a detailed lawn or skyline.
function unilateral(a,b){
  const tiles=Array.from({length:40},()=>({sum:0,miss:0,count:0}));
  let sum=0,miss=0;
  for(let p=0;p<a.length;p++)if(a[p]){
    let found=false;
    for(let i=-2;i<=2&&!found;i++)for(let j=-2;j<=2;j++){
      if(b[p+i*w+j]>=a[p]*.32){found=true;break;}
    }
    const cell=tiles[Math.floor(p/(w*40))*8+Math.floor(p%w/40)];
    cell.sum+=a[p];cell.count++;
    sum+=a[p];if(!found){miss+=a[p];cell.miss+=a[p];}
  }
  return {ratio:sum?miss/sum:1,tiles:tiles.map(t=>t.count>=68?t.miss/t.sum:0)};
}
export function compareEdges(reference,candidate){
  if(reference?.length!==4*w*h||candidate?.length!==4*w*h)throw Error("image");
  const a=edges(reference),b=edges(candidate);
  const m=unilateral(a.strength,b.strength),n=unilateral(b.strength,a.strength);
  const missing=m.ratio,added=n.ratio,zones=[];
  m.tiles.forEach((v,i)=>{
    const score=Math.max(v,n.tiles[i]);
    if(score>.66)zones.push({x:i%8,y:Math.floor(i/8),loss:v>=n.tiles[i],delta:Math.round(score*100)});
  });
  const enough=Math.min(a.total,b.total)>=140;
  return {enough,zones,missing:Math.round(100*missing),added:Math.round(100*added),
    pass:enough&&!zones.length&&missing<=.20&&added<=.24};
}
export function sameCamera(a,b){
  return !!a&&!!b&&["view","turn","tilt","zoom","furnished","facade","garden","detail","pool","cut","probe","roomNo"].every(k=>a[k]===b[k]);
}
async function pixels(url){
  if(!url.startsWith("data:image/jpeg;base64,"))throw Error("image");
  const img=new Image();
  img.src=url;await img.decode();
  const c=document.createElement("canvas");
  c.width=w;c.height=h;
  const ctx=c.getContext("2d");ctx.imageSmoothingQuality="high";
  ctx.drawImage(img,0,0,w,h);
  return ctx.getImageData(0,0,w,h).data;
}
export async function inspectPair(raw,next){
  return compareEdges(await pixels(raw),await pixels(next));
}
