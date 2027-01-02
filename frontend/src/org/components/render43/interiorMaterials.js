import * as T from "three";

// A tile is generated locally and deterministically. UVs are given in metre
// units so the same vein, board or zellige remains aligned across thresholds.
const mod=(n,d=1)=>n-d*Math.floor(n/d);
const tau=2*Math.PI;
// Cache the finite set of swatches, never the disposable GPU textures.
const swatchPixels=new Map();
function makePixels(type,size) {
  const pixels=new Uint8Array(size*size*4);
  let seed=73;
  const rand=()=>((seed=seed*16807%2147483647)/2147483647)-.5;
  for(let j=0;j<size;j++)for(let i=0;i<size;i++){
    const u=i/size,v=j/size,x=u*tau,y=v*tau;
    let [r,g,b]=[255,255,255],n=0,a=1;
    if(type==="landscape"){
      // Three layered ochre contours, on a linen ground.
      const ax=(u-.5)*1.526,ay=(v-.5)*1.184+1.475,p=(ax+.665)/1.33;
      [r,g,b]=Math.hypot(ax-.323,ay-1.799)<.156?[189,144,82]:[221,202,176];
      if(p>=0&&p<=1&&ay>.983){
        for(let k=0;k<3;k++){
          const level=[1.467,1.352,1.169][k]+.109*Math.sin(5.34*p+k*1.53)+.061*Math.sin(7.21*p+1.57*k)+.018*Math.sin(19*p+.84*k);
          if(ay<level)[r,g,b]=[[157,72,48],[76,88,68],[54,41,38]][k];
        }
      }
      if(ay>=1.263){
        const radius=Math.hypot(ax+.353,Math.max(0,ay-1.644));
        if(radius<.187&&radius>.127&&Math.abs(Math.sin(radius*195))<.67)[r,g,b]=[242,211,149];
      }
      n=rand()*22;
    }else if(type==="oxblood"){
      // Rotated brickwork. Darker returns and individual glaze shifts remain
      // legible from across the room without tessellating hundreds of tiles.
      const a=(u+v)*4,row=(v-u)*8;
      const q=mod(row),p=mod(a+.5*Math.floor(row));
      const seam=Math.min(q,1-q,p*2,2-p*2);
      const tileTone=mod(Math.floor(mod(row,8))*1.671+Math.floor(mod(a+.5*Math.floor(row),4))*5.29);
      n=28*tileTone+9*rand()+4*Math.cos(4*x+Math.sin(9*y))+6*Math.sin(9*y+16*x)
        +30*Math.exp(-Math.abs(seam-.052)*42);
      [r,g,b]=seam<.023?[119,78,60]:[95,21,19];
    }else if(type==="stucco"){
      n=10*rand()+4*Math.cos(2*x+Math.sin(y*3))+2*Math.sin(y*5+x)+2*Math.cos(x*11-y*7);
      [r,g,b]=[237,216,190];
    }else if(type==="travertine"||type==="alabaster"){
      const vein=y+.32*Math.cos(x+2*y)+.14*Math.sin(x*7-y*4)+.036*Math.cos(x*13+y*8);
      n=13*rand()+5*Math.cos(2*x+Math.sin(y*3))+3*Math.sin(8*vein)+4*Math.cos(vein*19)
        -(rand()>.46?32:0);
      if(type==="alabaster")n+=18*Math.cos(vein*3)+22*Math.pow(Math.cos(x+vein),16);
      [r,g,b]=[224,202,174];
    }else if(type==="voile"){
      const fold=6*x+Math.sin(x+y)*.26;
      n=31*Math.cos(fold)+10*Math.cos(fold*2)+11*rand()-14*(1-v);
      [r,g,b]=[205,186,159];
    }else if(type==="enamel"){
      // A subtly rolled tile edge in the glaze. One UV unit per bejmat.
      const rim=Math.min(u,1-u,3*v,3-3*v);
      n=4*rand()+5*Math.cos(x+Math.sin(4*y))+4*Math.sin(5*x+8*y)
        +2*Math.sin(6*x+19*y)-28*Math.exp(-52*rim);
      [r,g,b]=[242,244,241];
    }else if(type==="breccia"||type==="calacatta"){
      // Folded stone strata with discontinuous light mineral inclusions.
      // All frequencies are integral so each texture tiles seamlessly.
      const crinkle=.23*Math.cos(8*x-y)+.091*Math.cos(10*x+18*y)+.034*Math.cos(34*x-41*y);
      const warp=x+2*y+.82*Math.cos(2*x+2*y)+.55*Math.sin(x+4*y)+crinkle;
      const fault=Math.abs(Math.sin(warp));
      const split=Math.abs(Math.sin(2*x-y+.72*Math.sin(warp)+.64*crinkle));
      const line=Math.exp(-21*fault)+.61*Math.exp(-38*split);
      const stone=Math.cos(warp)+.27*Math.cos(3*x-y+crinkle);
      n=9*rand()+5*Math.cos(8*warp)+3*Math.sin(7*x-y);
      if(type==="breccia"){
        const light=151/(1+Math.exp(-17*(stone-.53)))+67*line;
        [r,g,b]=[40+light,57+.88*light,44+.78*light];
      }else{
        const seam=52*line+14*Math.exp(-4*fault);
        [r,g,b]=[239-.87*seam,227-seam,212-1.11*seam];
      }
    }else if(type==="marble"){
      const vein=Math.sin(2*x+2*y+.66*Math.sin(x+4*y)+.27*Math.cos(8*x-y)+.065*Math.cos(10*x+18*y)+.13*rand());
      n=7*rand()+3*Math.sin(x+y)*Math.cos(3*y) - 25*Math.exp(-Math.abs(vein)*19)
        - 12*Math.exp(-Math.abs(vein)*3) - (i%128===0||j%128===0?38:0);
      [r,g,b]=[228,207,180];
    }else if(type==="zellige"){
      const p=mod(u*4)-.5,q=mod(v*4)-.5;
      const square=Math.max(Math.abs(p),Math.abs(q)),diamond=(Math.abs(p)+Math.abs(q))*.7071;
      const star=Math.min(square,diamond),band=Math.max(square,diamond);
      [r,g,b]=star<.196?[48,84,76]:star<.268?[228,197,135]:band<.40?[56,111,105]:[236,224,193];
      n=17*rand()+5*Math.cos(x*7+y*9);
      if(Math.min(Math.abs(star-.196),Math.abs(star-.268),Math.abs(band-.4),.5-square)<.009)n=-43;
    }else if(type==="oak"||type==="grain"){
      const t=mod(u+.45*Math.floor(v*10));
      const w=type==="grain"?x+.026*Math.cos(y)+.012*Math.sin(y*3+x*3)+.008*Math.cos(y*6):y+.061*Math.cos(x)+.022*Math.sin(x*3+y*3)+.008*Math.cos(x*6);
      n=8*Math.sin(w*44)+4*Math.cos(w*9)+7*Math.sin(w*82+Math.cos(5*x))+13*rand();
      if(type==="oak")n+=mod(Math.floor(v*10)*.631)*25-10-(mod(v*10)<.037||t<.004?60:0);
      [r,g,b]=[222,213,198];
    }else if(type==="rug"){
      const p=Math.abs(mod(u*8)-.5),q=Math.abs(mod(v*6)-.5);
      const border=Math.min(u,1-u,v,1-v);
      const d=Math.abs(p-.107)+Math.abs(q-.107);
      const ink=d<.078||Math.abs(border-.036)<.003||Math.abs(border-.014)<.0015;
      [r,g,b]=ink?[149,108,89]:[227,205,174];
      n=55*rand()+11*Math.sin(141*x)+9*Math.sin(151*y);
    }else if(type==="carpet"){
      const edge=Math.min(u,1-u,v,1-v);
      const corner=mod(Math.floor(u*7)+Math.floor(v*7),2);
      const trim=(edge>.042&&edge<.109)||edge<.017;
      [r,g,b]=trim?(corner?[130,62,52]:[154,94,81]):[227,205,174];
      n=48*rand()+9*Math.sin(107*x)+7*Math.sin(109*y);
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
  return pixels;
}

function tile(type) {
  const size=type==="shadow"?48:type==="cloth"?128:["oxblood","rug","landscape"].includes(type)?512:256;
  if(!swatchPixels.has(type))swatchPixels.set(type,makePixels(type,size));
  const tex=new T.DataTexture(swatchPixels.get(type),size,size);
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
  const linen={ivoire:0xe4ceae,olive:0x788365,rust:0xbe6842,linen:0xe9dcc9}[o.textile]||0xe9dcc9;
  const wood=o.wood==="walnut"?0x865739:0xc38a61;
  const wine=o.bath==="wine";
  const swatches={
    screen:[0xa2d7d0,.118],
    landscape:[0xffffff,.86,"landscape"],metal:[wine?0x282321:0xc19656,.25,null,.7],mortar:[wine?0x9d816d:0x827561,.8],
    vein:[0xffffff,.225,wine?"calacatta":"breccia"],
    wood:[wood,.49,"grain"],oak:[0xffe6c6,.49,"oak"],marble:[0xffffff,.34,"marble"],
    zellige:[0xffffff,.33,"zellige"],cloth:[linen,.91,"cloth"],pillow:[0xf8efd9,.96,"cloth"],
    carpet:[0xffffff,.96,"carpet"],rug:[0xffffff,.95,"rug"], rust:[0x752028,.83,"cloth"],jade:[0x926b4e,.78,"cloth"],
    oxblood:[0xffffff,.446,"oxblood"],stucco:[0xfff9ee,.84,"stucco"],
    travertine:[0xffffff,.51,"travertine"],voile:[0xffffff,.94,"voile"],
    alabaster:[0xfff0e5,.48,"alabaster"],sheer:[0xfff6e7,.91,"cloth"],
    dark:[0x322c27,.6],brass:[0xd6a263,.32,null,.67],cane:[0xc78b54,.61,"grain"],
    milk:[0xf7eedb,.41],ceramic:[0x732b23,.23],leaf:[0x57713e,.7],ivory:[0xfff8ea,.93],
    bulb:[0xfff3d9,.61],mirror:[0xbecac2,.072,null,.83],amber:[0x542415,.165]
  };
  (wine?[0x521b22,0x651e29,0x5b2126,0x541a24,0x451217]:[0x1d4026,0x234a30,0x16371e,0x254828,0x1f3925])
    .forEach((col,i)=>{swatches["glaze"+i]=[col,.135+i*.018,"enamel"];});
  return key=>{
    if(key==="silver")key="mirror";
    if(!mats[key]){
      if(key==="shadow"){
        mats[key]=new T.MeshBasicMaterial({map:tile(key),transparent:true,opacity:.61,depthWrite:false,toneMapped:false});
      }else{
        const [color,roughness,kind,metalness=0]=swatches[key];
        if(kind&&!maps[kind])maps[kind]=tile(kind);
        const properties={color,roughness,metalness,map:kind?maps[kind]:null};
        mats[key]=o.detail&&kind==="enamel"
          ?new T.MeshPhysicalMaterial({...properties,clearcoat:.48,clearcoatRoughness:.12})
          :new T.MeshStandardMaterial(properties);
        if(o.detail&&["cloth","rug","oxblood","travertine","stucco","enamel"].includes(kind)){
          mats[key].bumpMap=maps[kind];
          mats[key].bumpScale=kind==="oxblood"?.025:kind==="enamel"?.00036:.004;
        }
        if(["voile","alabaster","stucco","bulb","oxblood","leaf","rust","cloth","wood"].includes(key))mats[key].side=T.DoubleSide;
        if(key==="metal"||key==="mirror")mats[key].side=T.DoubleSide;
        if(key==="screen"){
          mats[key].transparent=true;
          mats[key].opacity=.15;
          mats[key].depthWrite=false;
        }
        if(key==="sheer"){
          mats[key].transparent=true;
          mats[key].opacity=.41;
          mats[key].depthWrite=false;
          mats[key].emissive.set(0xfff4e6);
          mats[key].emissiveIntensity=o.night?.02:.58;
        }
        if(key==="voile"){
          // A woven, lined drape is opaque so front and back folds do not
          // interleave with the separately sorted glazing in the GLB.
          mats[key].emissive.set(0xffd4ad);
          mats[key].emissiveIntensity=o.night?.02:.105;
        }
        if(key==="alabaster"){
          mats[key].emissive.set(0xffb55d);
          mats[key].emissiveMap=maps.alabaster;
          mats[key].emissiveIntensity=o.night?2.9:.93;
        }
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
