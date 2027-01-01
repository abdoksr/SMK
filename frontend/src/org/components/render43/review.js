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
function unilateral(a,b){
  let sum=0,miss=0;
  for(let p=0;p<a.length;p++)if(a[p]){
    let found=false;
    for(let i=-2;i<=2&&!found;i++)for(let j=-2;j<=2;j++){
      if(b[p+i*w+j]>=a[p]*.32){found=true;break;}
    }
    sum+=a[p];if(!found)miss+=a[p];
  }
  return sum?miss/sum:1;
}
export function compareEdges(reference,candidate){
  if(reference?.length!==4*w*h||candidate?.length!==4*w*h)throw Error("image");
  const a=edges(reference),b=edges(candidate);
  const missing=unilateral(a.strength,b.strength),added=unilateral(b.strength,a.strength);
  const enough=Math.min(a.total,b.total)>=140;
  return {enough,missing:Math.round(100*missing),added:Math.round(100*added),
    pass:enough&&missing<=.20&&added<=.24};
}
export function sameCamera(a,b){
  return !!a&&!!b&&["view","turn","tilt","zoom","furnished","facade","garden","detail"].every(k=>a[k]===b[k]);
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
