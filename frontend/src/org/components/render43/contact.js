import * as T from "three";

// Depth-aware contact shading on stationary views. The camera inverse includes
// vertical lens shift. Only nearby surfaces in the visible half-space contribute.
const vertexShader=`
varying vec2 coord;
void main(){
  coord=uv;
  gl_Position=vec4(position.xy,0.,1.);
}`;
const fragmentShader=`
uniform sampler2D col,depth;
uniform mat4 inv;
uniform vec2 size;
uniform float span;
varying vec2 coord;
vec3 positionAt(vec2 uv) {
  vec4 p=inv*vec4(uv*2.-1.,texture2D(depth,uv).r*2.-1.,1.);
  return p.xyz/p.w;
}
void main() {
  vec3 c=texture2D(col,coord).rgb;
  vec3 p=positionAt(coord);
  vec3 n=normalize(cross(dFdx(p),dFdy(p)));
  vec2 stepSize=vec2(size.y/size.x,1.)*clamp(span/(-p.z),.003,.094);
  float occlusion=0.;
  float pattern=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
  float angle=pattern*6.2831853;
  if(p.z > -60.) {
    for(int i=0;i<16;i++){
      float r=(float(i)+.75)/16.;
      vec2 uv=coord+vec2(cos(angle),sin(angle))*stepSize*(.038+r*r);
      vec3 v=positionAt(uv)-p;
      float d=max(.0001,length(v));
      occlusion+=max(0.,dot(n,v/d)-.085)*(1.-smoothstep(.0,span*1.65,d));
      angle+=2.39996;
    }
  }
  float shade=clamp(1.-occlusion*.135,.48,1.);
  vec2 offset=coord-.5;
  float corner=1.-.38*dot(offset,offset);
  gl_FragColor=vec4(c*shade*corner,1.);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
export function contactPass(renderer,camera){
  if(!renderer.extensions.has("EXT_color_buffer_float"))return null;
  const target=new T.WebGLRenderTarget(1,1,{
    type:T.HalfFloatType,samples:Math.min(4,renderer.capabilities.maxSamples),
    depthTexture:new T.DepthTexture(1,1,T.UnsignedIntType)
  });
  const scene=new T.Scene(),eye=new T.OrthographicCamera(-1,1,1,-1,0,1);
  const uniforms={col:{value:target.texture},depth:{value:target.depthTexture},
    inv:{value:camera.projectionMatrixInverse},size:{value:new T.Vector2()},span:{value:.65}};
  const mat=new T.ShaderMaterial({uniforms,vertexShader,fragmentShader,depthTest:false,depthWrite:false});
  const quad=new T.PlaneGeometry(2,2);
  scene.add(new T.Mesh(quad,mat));
  return {
    render(world,inside){
      const size=renderer.getDrawingBufferSize(uniforms.size.value);
      target.setSize(size.x,size.y);
      uniforms.span.value=inside?.43:1.04;
      renderer.setRenderTarget(target);
      try{renderer.render(world,camera);}finally{renderer.setRenderTarget(null);}
      renderer.render(scene,eye);
    },
    dispose(){target.dispose();mat.dispose();quad.dispose();}
  };
}
