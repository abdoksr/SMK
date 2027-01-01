import {palette} from "./directions";

// Keep only finish identifiers. No filename, project, raw colours or lens.
const keys=["facade","trim","wood","floor","textile","bath"];
export function finishesOf(style){
  const copy={};
  for(const key of keys){
    if(!palette[key].some(([value])=>value===style?.[key]))throw Error("finish");
    copy[key]=style[key];
  }
  return copy;
}
export function readFinishes(text){
  if(typeof text!=="string"||text.length>2048)throw Error("size");
  const file=JSON.parse(text);
  if(file?.format!=="SMK-FINITIONS-65")throw Error("format");
  return finishesOf(file.values);
}
export function writeFinishes(style){
  return JSON.stringify({format:"SMK-FINITIONS-65",values:finishesOf(style)});
}
const distance=(p,q)=>(p[0]-q[0])**2+1.5*(p[1]-q[1])**2+(p[2]-q[2])**2;
// Deterministic k-means on the small canvas. Farthest-first seeding keeps
// deep accents visible even on photographs with extensive pale backgrounds.
export function swatches(rgba) {
  const pixels=[];
  for(let i=0;i<rgba.length;i+=4)if(rgba[i+3]>=150)pixels.push([rgba[i],rgba[i+1],rgba[i+2]]);
  if(!pixels.length)throw Error("empty");
  let centers=[pixels[0]];
  while(centers.length<5){
    let far=30,point;
    for(const p of pixels){
      const diff=Math.min(...centers.map(c=>distance(c,p)));
      if(diff>far){far=diff;point=p;}
    }
    if(!point)break;
    centers.push(point);
  }
  let bins;
  for(let k=0;k<8;k++){
    bins=centers.map(()=>[0,0,0,0]);
    for(const p of pixels){
      let j=0;
      for(let i=1;i<centers.length;i++)if(distance(centers[i],p)<distance(centers[j],p))j=i;
      const b=bins[j];
      b[0]+=p[0];b[1]+=p[1];b[2]+=p[2];b[3]++;
    }
    centers=bins.map((b,i)=>b[3]?b.slice(0,3).map(n=>n/b[3]):centers[i]);
  }
  return centers.map((color,i)=>({rgb:color.map(Math.round),weight:bins[i][3]/pixels.length}))
    .filter(b=>b.weight>0).sort((a,b)=>b.weight-a.weight);
}
export function suggest(colors){
  let red=0,green=0,clay=0,white=0;
  for(const {rgb:[r,g,b],weight} of colors){
    if(g>b+5&&g>=r*.88&&Math.max(r,g)-b>9&&g<158)green+=weight;
    if(r>g+15&&r>b+8&&g<b+14&&r<166)red+=weight;
    if(r>g+32&&g>b+6&&r>145)clay+=weight;
    if(Math.min(r,g,b)>184)white+=weight;
  }
  if(Math.max(red,green)>.085)return red>green?
    {bath:"wine",trim:"black",floor:"marble",textile:"ivoire"}:
    {bath:"jade",trim:"bronze",floor:"marble",textile:"olive"};
  if(clay>.1)return {facade:"rose",wood:"cedar",trim:"bronze",textile:"rust"};
  return {facade:white>.38?"ivory":"sand",textile:"linen",wood:"walnut"};
}
export async function sampleFile(file){
  if(!file||file.size>10*1024*1024||!["image/png","image/jpeg","image/webp"].includes(file.type))throw Error("format");
  const url=URL.createObjectURL(file);
  try{
    const img=new Image();
    img.src=url;await img.decode();
    if(img.naturalWidth*img.naturalHeight>25000000)throw Error("size");
    const canvas=document.createElement("canvas");
    canvas.width=72;canvas.height=72;
    const ctx=canvas.getContext("2d");ctx.imageSmoothingQuality="high";
    ctx.drawImage(img,0,0,72,72);
    return swatches(ctx.getImageData(0,0,72,72).data);
  }finally{URL.revokeObjectURL(url);}
}
