import {
  DoubleSide, HalfFloatType, Matrix4, PerspectiveCamera, Plane,
  ShaderMaterial, Vector3, Vector4, WebGLRenderTarget
} from "three";

// Reflect the eye, forward and up axes in a world-space plane. Replace the
// near plane with the surface itself to exclude everything behind it. The
// original sensor shift is retained, including in the reflected pool image.
export function reflectLens(source,normal,point,virtual){
  const plane=new Plane().setFromNormalAndCoplanarPoint(normal,point);
  const distance=plane.distanceToPoint(source.position);
  if(distance<.025)return false;
  source.updateMatrixWorld();
  const look=source.getWorldDirection(new Vector3()).reflect(normal);
  virtual.position.copy(source.position).addScaledVector(normal,-2*distance);
  virtual.up.set(0,1,0).transformDirection(source.matrixWorld).reflect(normal);
  virtual.lookAt(look.add(virtual.position));
  virtual.updateMatrixWorld();
  const projection=virtual.projectionMatrix.copy(source.projectionMatrix);
  // A reflection flips handedness. The virtual camera's right vector flips
  // too, so mirror the horizontal lens offset.
  projection.elements[8]*=-1;
  plane.applyMatrix4(virtual.matrixWorldInverse);
  const clip=new Vector4(...plane.normal.toArray(),plane.constant-.002);
  const corner=new Vector4(Math.sign(clip.x)||1,Math.sign(clip.y)||1,1,1)
    .applyMatrix4(virtual.projectionMatrixInverse.copy(projection).invert());
  const scale=clip.dot(corner);
  if(scale<=.00001)return false;
  clip.multiplyScalar(2/scale);
  const e=projection.elements;
  e[2]=clip.x;e[6]=clip.y;e[10]=clip.z+1;e[14]=clip.w;
  virtual.projectionMatrixInverse.copy(projection).invert();
  return true;
}

export function reflectingSurface(mesh,water){
  if(water)return {normal:new Vector3(0,1,0),point:mesh.position.clone()};
  const g=mesh.geometry;
  if(!g.boundingBox)g.computeBoundingBox();
  const size=g.boundingBox.getSize(new Vector3());
  // An interior material can be batched. Only reflect a single flat plane.
  if(Math.min(size.x,size.z)>.001)return null;
  const point=g.boundingBox.getCenter(new Vector3());
  const normal=size.x<size.z?new Vector3(1,0,0):new Vector3(0,0,1);
  return {point,normal};
}

const vertexShader=`
uniform mat4 reflected;
varying vec4 tex;
varying vec3 sight;
varying vec2 tile;
void main(){
  vec4 p=modelMatrix*vec4(position,1.);
  tex=reflected*p;
  sight=cameraPosition-p.xyz;
  tile=uv*vec2(2.,4.);
  gl_Position=projectionMatrix*viewMatrix*p;
}`;
const fragmentShader=`
uniform sampler2D capture;
uniform sampler2D base;
uniform bool water;
uniform float gain;
varying vec4 tex;
varying vec3 sight;
varying vec2 tile;
void main(){
  vec2 q=tex.xy/tex.w*.5+.5;
  vec3 radiance;
  if(water){
    float slope=1.-abs(normalize(sight).y);
    vec3 caustic=texture2D(base,tile).rgb;
    float wave=sin(43.*tile.x+7.*sin(tile.y*16.));
    vec2 ripple=vec2(wave,caustic.b*5.-1.4)*.0028;
    vec3 reflectedLight=texture2D(capture,q+ripple).rgb;
    radiance=mix(caustic*gain,reflectedLight*vec3(.75,.95,1.),.14+.74*pow(slope,3.));
  } else {
    radiance=texture2D(capture,q).rgb*vec3(.89,.928,.904);
  }
  gl_FragColor=vec4(radiance,1.);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

// At most one extra, bounded pass for a stationary view. The transient
// shader never reaches the GLB exporter or remains attached during motion.
export function reflectionPass(renderer,small){
  const capture=new WebGLRenderTarget(1,1,{type:HalfFloatType});
  const virtual=new PerspectiveCamera();
  const uniforms={capture:{value:capture.texture},base:{value:null},
    water:{value:false},gain:{value:1},reflected:{value:new Matrix4()}};
  const shader=new ShaderMaterial({vertexShader,fragmentShader,uniforms,side:DoubleSide});
  return {
    prepare(scene,camera,mesh,water,width,night){
      const surface=reflectingSurface(mesh,water);
      if(!surface)return;
      const {normal,point}=surface;
      if(!water&&normal.dot(camera.position.clone().sub(point))<0)normal.negate();
      if(!reflectLens(camera,normal,point,virtual))return;
      const w=Math.min(width,small?512:1024);
      capture.setSize(w,Math.round(w*.625));
      const previous=renderer.getRenderTarget(),original=mesh.material;
      mesh.visible=false;
      try{
        renderer.setRenderTarget(capture);
        renderer.render(scene,virtual);
      }finally{
        renderer.setRenderTarget(previous);
        mesh.visible=true;
      }
      uniforms.reflected.value.multiplyMatrices(virtual.projectionMatrix,virtual.matrixWorldInverse);
      uniforms.water.value=water;
      uniforms.base.value=original.map;
      uniforms.gain.value=night?.28:.68;
      mesh.material=shader;
      return ()=>{mesh.material=original;uniforms.base.value=null;};
    },
    dispose(){capture.dispose();shader.dispose();}
  };
}
