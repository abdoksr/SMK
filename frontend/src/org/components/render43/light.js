import * as T from "three";

// Artistic sun study, not a site-specific solar calculation. Degrees clockwise from north.
const skies={
  dawn:  ["#fbe1bf","#8eb1cd","#527497","#ffd09a",2.55,1.66,23,66,1.00],
  noon:  ["#e2eced","#7db3dc","#396aab","#fff1d2",3.05,1.83,55,147,.95],
  honey: ["#faeee0","#a3c4d6","#537294","#ffd6a9",3.94,1.08,28,305,.96],
  dusk:  ["#ffcea8","#6b80a8","#374464","#ffb371",1.25,1.10,10,277,.98],
  night: ["#6b80a5","#253960","#101634","#a7c7ff",.52,.62,41,302,.92]
};
export const defaultAzimuth=k=>skies[k][7];
export function sunPosition(time,azimuth){
  const rad=Math.PI/180, h=skies[time][6]*rad, a=azimuth*rad;
  return new T.Vector3(Math.cos(h)*Math.sin(a),Math.sin(h),-Math.cos(h)*Math.cos(a));
}

const skyVertex=`
  varying vec3 ray;
  void main(){
    ray=position;
    vec4 projected=projectionMatrix*mat4(mat3(viewMatrix))*vec4(position,1.);
    gl_Position=projected.xyww;
  }`;
const skyFragment=`
varying vec3 ray;
uniform vec3 horizon, middle, high, sun, beam;
uniform float daylight;
float hash(vec2 p){vec3 a=fract(vec3(p.xyx)*.1031);a+=dot(a,a.yzx+33.33);return fract((a.x+a.y)*a.z);}
float noise(vec2 p){
 vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
void main(){
 vec3 d=normalize(ray);float elevation=max(d.y,0.);
 vec3 sky=mix(horizon,middle,smoothstep(.0,.45,elevation));
 sky=mix(sky,high,smoothstep(.3,1.,elevation));
 vec2 p=d.xz/(elevation+.075)*vec2(1.7,3.8);
 float cloud=noise(p)*.52+noise(p*2.15)*.27+noise(p*4.44)*.14+noise(p*9.15)*.07;
 float haze=smoothstep(.45,.83,cloud)*smoothstep(.0,.13,elevation);
 sky=mix(sky,horizon*1.13,haze*.52);
 float cs=max(dot(d,sun),0.);
 sky+=beam*daylight*(.27*pow(cs,12.)+.48*pow(cs,170.)+6.*smoothstep(.99989,.99998,cs));
 gl_FragColor=vec4(sky,1.);
 #include <tonemapping_fragment>
 #include <colorspace_fragment>
}`;

// A small equirectangular illumination map. No panorama download or tracking.
function makeEnvironment(low,mid,high,sun,beam,daylight) {
  const w=128,h=64, pixels=new Uint16Array(w*h*4);
  const c=new T.Color(), unit=new T.Vector3(),ground=low.clone().multiplyScalar(.28);
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){
    const alt=((j+.5)/h-.5)*Math.PI, a=((i+.5)/w-.5)*Math.PI*2;
    unit.set(Math.cos(alt)*Math.cos(a),Math.sin(alt),Math.cos(alt)*Math.sin(a));
    const t=unit.y;
    if(t<0)c.copy(ground).lerp(low,Math.exp(t*14)*.45);
    else if(t<.35)c.copy(low).lerp(mid,t/.35);
    else c.copy(mid).lerp(high,(t-.35)/.65);
    const glint=daylight*Math.pow(Math.max(0,unit.dot(sun)),160)*6, k=(j*w+i)*4;
    pixels[k]=T.DataUtils.toHalfFloat(c.r+beam.r*glint);
    pixels[k+1]=T.DataUtils.toHalfFloat(c.g+beam.g*glint);
    pixels[k+2]=T.DataUtils.toHalfFloat(c.b+beam.b*glint);
    pixels[k+3]=T.DataUtils.toHalfFloat(1);
  }
  const map=new T.DataTexture(pixels,w,h,T.RGBAFormat,T.HalfFloatType);
  map.mapping=T.EquirectangularReflectionMapping;
  map.needsUpdate=true;
  return map;
}

export function illuminate(group,model,o,scene,renderer,small) {
  const [low,mid,high,beam,power,ambient,, ,exposure]=skies[o.time];
  const sun=sunPosition(o.time,o.azimuth);
  const center=new T.Vector3(model.W/2000,model.top/2500,-model.D/2000);
  const exterior=!o.interior;
  const vec=[low,mid,high,beam].map(x=>new T.Color(x));
  const daylight=o.night?.04:1;
  scene.environment=makeEnvironment(...vec.slice(0,3),sun,vec[3],daylight);
  scene.environmentIntensity=exterior?.58:.305;
  scene.fog=new T.FogExp2(low,o.garden==="none"?.002:.0073);
  const dome=new T.Mesh(new T.SphereGeometry(1,32,16),new T.ShaderMaterial({
    uniforms:{horizon:{value:vec[0]},middle:{value:vec[1]},high:{value:vec[2]},
      beam:{value:vec[3]},sun:{value:sun},daylight:{value:daylight}},
    vertexShader:skyVertex,fragmentShader:skyFragment,side:T.BackSide,depthWrite:false
  }));
  dome.frustumCulled=false;dome.renderOrder=-5;
  const light=new T.DirectionalLight(beam,power);
  const radius=Math.max(11,Math.hypot(model.W,model.D,model.top)/1600+2.6);
  light.position.copy(center).addScaledVector(sun,radius*2.6);
  light.target.position.copy(center);
  light.castShadow=true;
  const size=small?1024:2048;
  light.shadow.mapSize.set(size,size);
  Object.assign(light.shadow.camera,{left:-radius,right:radius,top:radius,bottom:-radius,near:.1,far:radius*5});
  light.shadow.camera.updateProjectionMatrix();
  light.shadow.bias=-.00016;light.shadow.normalBias=.018;light.shadow.radius=2;
  const hemi=new T.HemisphereLight(o.night?"#a8bdea":"#e7f1ff",o.night?"#c59f8b":"#e2bfa3",ambient*(exterior?1:.43));
  renderer.toneMappingExposure=exposure*o.exposure*(exterior?1:1.01);
  group.add(dome,light,light.target,hemi);
}
