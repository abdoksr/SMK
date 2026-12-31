// The browser's lossy WebP encoder produces independently decodable VP8 frames.
// Fixed timestamps let a slow phone finish a smooth 5 s shot without dropping frames.
function bytes(n,width=1){
  const out=new Uint8Array(width);
  for(let i=width-1;i>=0;i--){out[i]=n%256;n=Math.floor(n/256);}
  return out;
}
function length(n){
  for(let w=1;w<=4;w++)if(n<2**(7*w)-1)return bytes(2**(7*w)+n,w);
  throw Error("size");
}
function item(id,...body){
  const payload=new Blob(body);
  return new Blob([bytes(id,Math.ceil(Math.log2(id+1)/8)),length(payload.size),payload]);
}
export function webm(frames,width,height,rate){
  if(!frames.length||frames.length/rate>25||!rate)throw Error("duration");
  const duration=new DataView(new ArrayBuffer(8));
  duration.setFloat64(0,1000*frames.length/rate);
  const header=item(0x1a45dfa3,item(0x4286,bytes(1)),item(0x42f7,bytes(1)),
    item(0x42f2,bytes(4)),item(0x42f3,bytes(8)),item(0x4282,"webm"),item(0x4287,bytes(2)),item(0x4285,bytes(2)));
  const info=item(0x1549a966,item(0x2ad7b1,bytes(1000000,3)),item(0x4d80,"SMK"),item(0x5741,"SMK"),item(0x4489,duration.buffer));
  const track=item(0x1654ae6b,item(0xae,item(0xd7,bytes(1)),item(0x73c5,bytes(1)),item(0x83,bytes(1)),
    item(0x86,"V_VP8"),item(0x23e383,bytes(Math.round(1e9/rate),4)),
    item(0xe0,item(0xb0,bytes(width,2)),item(0xba,bytes(height,2)))));
  const clusters=[],cues=[];
  let offset=info.size+track.size;
  for(let base=0;base<frames.length;base+=rate){
    const t=Math.round(base*1000/rate);
    const blocks=frames.slice(base,base+rate).map((buffer,i)=>item(0xa3,bytes(129),
      bytes(Math.round(1000*i/rate),2),bytes(128),buffer));
    const cluster=item(0x1f43b675,item(0xe7,bytes(t,2)),...blocks);
    clusters.push(cluster);
    cues.push(item(0xbb,item(0xb3,bytes(t,2)),item(0xb7,item(0xf7,bytes(1)),item(0xf1,bytes(offset,4)))));
    offset+=cluster.size;
  }
  return new Blob([header,item(0x18538067,info,track,...clusters,item(0x1c53bb6b,...cues))],{type:"video/webm"});
}

export function vp8(data){
  const read=(offset)=>String.fromCharCode(...data.subarray(offset,offset+4));
  if(read(0)!=="RIFF"||read(8)!=="WEBP")throw Error("codec");
  for(let pos=12;pos+8<data.length;){
    const length=new DataView(data.buffer,data.byteOffset+pos+4,4).getUint32(0,true);
    if(pos+8+length>data.length)throw Error("size");
    if(read(pos)==="VP8 "&&length>10)return data.subarray(pos+8,pos+8+length);
    pos+=8+length+(length%2);
  }
  throw Error("codec");
}

export const frameBlob=(surface,type,quality)=>new Promise((resolve,reject)=>
  surface.toBlob(blob=>blob?.size?resolve(blob):reject(Error("image")),type,quality));

export async function orbit(studio,surface,options,signal,progress,small){
  const width=small?640:960,fps=15,count=5*fps,frames=[];
  for(let i=0;i<count;i++){
    if(signal.aborted)return null;
    const t=(1-Math.cos(i*Math.PI/(count-1)))/2;
    studio.draw(options,width,(t-.5)*(options.view.startsWith("room-")?32:38),false);
    const blob=await frameBlob(surface,"image/webp",.9);
    frames.push(vp8(new Uint8Array(await blob.arrayBuffer())));
    if(signal.aborted)return null;
    progress(Math.round(100*(i+1)/count));
    await new Promise(resolve=>setTimeout(resolve,5));
  }
  return signal.aborted?null:webm(frames,width,width*.625,fps);
}
