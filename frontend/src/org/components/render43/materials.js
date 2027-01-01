import { DataTexture, MeshStandardMaterial, RepeatWrapping, LinearFilter,
  LinearMipmapLinearFilter, SRGBColorSpace } from "three";

// Deterministic patterns. Only CPU pixels are shared across studies, never a
// GPU allocation. A viewport owns (and disposes) its own material/texture set.
const tiles=new Map();
const TAU=Math.PI*2;
function field(seed) {
  let s=seed;
  const random=()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296-.5;};
  const source=Float32Array.from({length:256*256},random);
  return function noise(u,v,n,m=n) {
    const x=(u-Math.floor(u))*n,y=(v-Math.floor(v))*m;
    const i=Math.floor(x),j=Math.floor(y);
    const a=source[i+j*256],b=source[(i+1)%n+j*256];
    const c=source[i+((j+1)%m)*256],d=source[(i+1)%n+((j+1)%m)*256];
    return (a+(b-a)*(x-i))*(1-y+j)+(c+(d-c)*(x-i))*(y-j);
  };
}

function pixels(name) {
  if(tiles.has(name))return tiles.get(name);
  const N=256, data=new Uint8Array(N*N*4),noise=field(3694);
  for(let j=0;j<N;j++)for(let i=0;i<N;i++){
    const u=i/N,v=j/N,grain=noise(u,v,N);
    let r,g,b;
    if(name==="zellige"){
      // Eight-pointed ceramic rosettes with ivory grout and ochre centres.
      const x=Math.abs(u-.5),y=Math.abs(v-.5),a=Math.max(x,y),c=(x+y)/Math.SQRT2;
      const d=Math.min(a,c),k=Math.max(a,c),light=grain*8+noise(u,v,8)*24;
      const line=Math.min(Math.abs(d-.29),Math.abs(k-.15),Math.abs(k-.38),.5-a);
      const palette=line<.011 ? [232,217,181] : k<.15 ? [195,139,70] :
        d<.29 ? [24,78,79] : k<.38 ? [202,188,153] : [46,117,112];
      [r,g,b]=palette.map(t=>t+light);
    }else{
      let light;
      if(name==="cedar"){
        const bend=u+.03*noise(u,v,4,2)+.009*noise(u,v,15,3);
        light=196+noise(bend,v,54,4)*62+noise(bend,v,134,3)*52+
          9*Math.sin(bend*TAU*64)+grain*15;
      }else if(name==="travertine"){
        const vein=v+.02*noise(u,v,3,7)+.007*noise(u,v,6,9);
        light=226+noise(u,v,4)*18+noise(u,vein,3,65)*24+noise(u,vein,8,180)*14+
          grain*12-(noise(u,v,74,164)>.33?35:0);
      }else{
        // Hand-floated mineral finish, from soft trowel marks to fine pinholes.
        const bend=u+.034*noise(u,v,9,3);
        light=234+noise(bend,v,7,3)*14+noise(u,v,27,17)*9+grain*24
          +noise(bend,v,92,8)*6-(grain>.459?26:0);
      }
      r=light;g=light;b=light;
    }
    const offset=4*(i+j*N);
    data[offset]=Math.min(255,r);
    data[offset+1]=Math.min(255,g);
    data[offset+2]=Math.min(255,b);
    data[offset+3]=255;
  }
  tiles.set(name,data);
  return data;
}

function pattern(name,width,height=width) {
  const texture=new DataTexture(pixels(name),256,256);
  texture.wrapS=texture.wrapT=RepeatWrapping;
  texture.magFilter=LinearFilter;
  texture.minFilter=LinearMipmapLinearFilter;
  texture.generateMipmaps=true;
  texture.anisotropy=4;
  texture.repeat.set(1/width,1/height);
  texture.colorSpace=SRGBColorSpace;
  texture.name="SMK / "+name;
  texture.needsUpdate=true;
  return texture;
}

export function finishes({facade,wood,trim,night,interior,detail}) {
  const plaster=pattern("plaster",2.4),timber=pattern("cedar",1.25,2.7);
  const stone=pattern("travertine",1.65,1.08),ceramic=pattern("zellige",.225);
  const make=(color,roughness,props)=>new MeshStandardMaterial({
    color,roughness,vertexColors:true,...props
  });
  const relief=(map,scale)=>detail?{map,bumpMap:map,bumpScale:scale}:{map};
  const lime=facade==="rose"?0xce7864:facade==="ivory"?0xfff9e9:facade==="clay"?0xd48661:0xffdbb4;
  const dark=trim==="black"?0x2a2a27:0x664630;
  return {
    render:make(lime,.91,relief(plaster,.013)),
    inside:make(0xfff9eb,.88,relief(plaster,.008)),
    ceiling:make(0xfaf2e4,.91),
    limestone:make(0xffedcf,.73,relief(stone,.022)),
    base:make(0xbf9e7f,.76,relief(stone,.017)),
    wood:make(wood==="walnut"?0x845134:0xc78750,.53,relief(timber,.016)),
    recess:make(0x342723,.85),
    zellige:make(0xffffff,.29,relief(ceramic,.015)),
    rim:make(dark,.4,{metalness:.46}),
    brass:make(0xc49356,.26,{metalness:.64}),
    light:make(0xffdaac,.4,{emissive:0xffab5d,emissiveIntensity:night?3:.1}),
    glazing:make(night?0xe4ae75:0x3e6475,.105,{
      transparent:true,depthWrite:false,opacity:interior?.15:night?.23:.82,
      metalness:night?.08:.51,envMapIntensity:interior?.52:.94
    }),
    voile:make(night?0xe4b786:0xc9bca6,.94,{
      emissive:night?0xffab5b:0x000000,emissiveIntensity:night?1.18:0
    }),
  };
}
