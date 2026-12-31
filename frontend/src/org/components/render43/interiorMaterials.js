import * as T from "three";

// A tile is generated locally and deterministically. UVs are given in metre
// units so the same vein, board or zellige remains aligned across thresholds.
const mod=(n,d=1)=>n-d*Math.floor(n/d);
const tau=2*Math.PI;
function tile(type) {
  const size=type==="shadow"?48:type==="cloth"?96:256;
  const pixels=new Uint8Array(size*size*4);
  let seed=73;
  const rand=()=>((seed=seed*16807%2147483647)/2147483647)-.5;
  for(let j=0;j<size;j++)for(let i=0;i<size;i++){
    const u=i/size,v=j/size,x=u*tau,y=v*tau;
    let [r,g,b]=[255,255,255],n=0,a=1;
    if(type==="marble"){
      const vein=Math.sin(2*x+2*y+.66*Math.sin(x+4*y)+.27*Math.cos(8*x-y)+.065*Math.cos(10*x+18*y)+.13*rand());
      n=7*rand()+3*Math.sin(x+y)*Math.cos(3*y) - 25*Math.exp(-Math.abs(vein)*19)
        - 12*Math.exp(-Math.abs(vein)*3) - (i%128===0||j%128===0?38:0);
      [r,g,b]=[235,228,215];
    }else if(type==="zellige"){
      const p=mod(u*4)-.5,q=mod(v*4)-.5;
      const square=Math.max(Math.abs(p),Math.abs(q)),diamond=(Math.abs(p)+Math.abs(q))*.7071;
      const star=Math.min(square,diamond),band=Math.max(square,diamond);
      [r,g,b]=star<.196?[48,84,76]:star<.268?[228,197,135]:band<.40?[56,111,105]:[236,224,193];
      n=17*rand()+5*Math.cos(x*7+y*9);
      if(Math.min(Math.abs(star-.196),Math.abs(star-.268),Math.abs(band-.4),.5-square)<.009)n=-43;
    }else if(type==="oak"||type==="grain"){
      const t=mod(u+.45*Math.floor(v*10));
      const w=y+.061*Math.cos(x)+.022*Math.sin(x*3+y*3)+.008*Math.cos(x*6);
      n=8*Math.sin(w*44)+4*Math.cos(w*9)+7*Math.sin(w*82+Math.cos(5*x))+13*rand();
      if(type==="oak")n+=mod(Math.floor(v*10)*.631)*25-10-(mod(v*10)<.037||t<.004?60:0);
      [r,g,b]=[222,213,198];
    }else if(type==="rug"){
      const p=mod(u*3)-.5,q=mod(v*2)-.5;
      const d=Math.abs(p)+Math.abs(q);
      const ink=Math.abs(d-.5)<.013||Math.abs(d-.41)<.01||Math.abs(d-.15)<.02||d<.045;
      [r,g,b]=ink?[99,73,55]:[231,214,188];
      n=32*rand();
    }else if(type==="cloth"){
      [r,g,b]=[241,238,231];
      n=30*rand()+((i%2)+(j%2)-1)*9;
    }else if(type==="shadow"){
      [r,g,b]=[41,25,15];
      a=Math.max(0,1-Math.pow(Math.abs(2*u-1),3)-Math.pow(Math.abs(2*v-1),3))**2;
    }
    const idx=4*(i+j*size);
    [r,g,b].forEach((value,k)=>{pixels[idx+k]=Math.min(255,Math.max(0,value+n));});
    pixels[idx+3]=Math.round(255*a);
  }
  const tex=new T.DataTexture(pixels,size,size);
  tex.colorSpace=T.SRGBColorSpace;
  tex.wrapS=tex.wrapT=type==="shadow"?T.ClampToEdgeWrapping:T.RepeatWrapping;
  tex.magFilter=T.LinearFilter;
  tex.minFilter=T.LinearMipmapLinearFilter;
  tex.generateMipmaps=true;
  tex.needsUpdate=true;
  return tex;
}

export function interiorMaterials(o) {
  const mats={},maps={};
  const linen={olive:0x788365,rust:0xbe6842,linen:0xe9dcc9}[o.textile]||0xe9dcc9;
  const wood=o.wood==="walnut"?0x885738:0xc38a61;
  const swatches={
    wood:[wood,.49,"grain"],oak:[0xffe6c6,.49,"oak"],marble:[0xffffff,.34,"marble"],
    zellige:[0xffffff,.33,"zellige"],cloth:[linen,.91,"cloth"],pillow:[0xf8efd9,.96,"cloth"],
    rug:[0xffffff,.95,"rug"], rust:[0xab4927,.83,"cloth"],jade:[0x436358,.78,"cloth"],
    dark:[0x322c27,.6],brass:[0xd6a263,.32,null,.67],cane:[0xc78b54,.61,"grain"],
    milk:[0xf7eedb,.41],ceramic:[0xc6714b,.43],leaf:[0x57713e,.7],ivory:[0xfff8ea,.93],
    bulb:[0xfff3d9,.61],mirror:[0xced5d1,.26,null,.62]
  };
  return key=>{
    if(!mats[key]){
      if(key==="shadow"){
        mats[key]=new T.MeshBasicMaterial({map:tile(key),transparent:true,opacity:.43,depthWrite:false,toneMapped:false});
      }else{
        const [color,roughness,kind,metalness=0]=swatches[key];
        if(kind&&!maps[kind])maps[kind]=tile(kind);
        mats[key]=new T.MeshStandardMaterial({color,roughness,metalness,map:kind?maps[kind]:null});
        if(key==="bulb"){
          mats[key].emissive.set(0xffbb5c);
          mats[key].emissiveIntensity=o.night?2.3:.58;
        }
      }
      mats[key].name="SMK · "+key;
    }
    return mats[key];
  };
}
