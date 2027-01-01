import {BufferGeometry, DataTexture, DirectionalLight, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, PerspectiveCamera, PointLight, Scene, Vector3} from "three";
import {GLTFExporter} from "three/examples/jsm/exporters/GLTFExporter.js";

// Snapshot only the renderable study. Never serialise the live scene graph,
// object names supplied by a project, its metadata or a link to an asset.
function snapshot(scene,camera) {
  const out=new Scene(),textures=new Map();
  out.name="SMK";
  function texture(map){
    if(!map)return null;
    if(textures.has(map))return textures.get(map);
    if(!map.isDataTexture||!(map.image.data instanceof Uint8Array))throw Error("texture");
    const {data,width,height}=map.image;
    const t=new DataTexture(data,width,height,map.format,map.type);
    for(const k of ["colorSpace","wrapS","wrapT","magFilter","minFilter","flipY","rotation"])t[k]=map[k];
    t.offset.copy(map.offset);
    t.repeat.copy(map.repeat);
    textures.set(map,t);
    return t;
  }
  function material(m,name){
    const params={color:m.color,map:texture(m.map),side:m.side,vertexColors:m.vertexColors,
      transparent:m.transparent,opacity:m.opacity,alphaTest:m.alphaTest,name};
    if(m.isMeshBasicMaterial)return new MeshBasicMaterial(params);
    return new MeshStandardMaterial({...params,emissive:m.emissive,emissiveIntensity:m.emissiveIntensity,
      roughness:m.roughness,metalness:m.metalness});
  }
  function geometry(src){
    const g=new BufferGeometry();
    for(const key of ["position","normal","uv","color"]){
      let a=src.getAttribute(key);
      if(!a)continue;
      if(key==="color"&&a.array.some(c=>c<0||c>1)){
        // glTF vertex colours are normalised. Some stylised highlights
        // exceed diffuse white in the viewer. Keep the live buffers intact.
        a=a.clone();
        for(let i=0;i<a.array.length;i++)a.array[i]=Math.max(0,Math.min(1,a.array[i]));
      }
      g.setAttribute(key,a);
    }
    if(src.index)g.setIndex(src.index);
    return g;
  }
  scene.updateMatrixWorld(true);
  let count=0;
  scene.traverseVisible(node=>{
    if(node.name==="SMK / study / paper")return;
    if(node.isMesh&&(node.material?.isMeshStandardMaterial||node.material?.isMeshBasicMaterial)){
      if(!node.material.visible)return;
      const family=node.name.startsWith("SMK / shell /")?"Envelope":
        node.name.startsWith("SMK / interior /")?"Interior":
        node.name==="Jardin"?"Plants":node.name==="SMK Deck"?"Deck":node.name==="SMK Basin"?"Basin":"Site";
      const name="SMK "+family+" "+(++count);
      const item=new Mesh(geometry(node.geometry),material(node.material,name));
      item.name=name;
      node.matrixWorld.decompose(item.position,item.quaternion,item.scale);
      out.add(item);
    }else if(node.isDirectionalLight){
      const sun=new DirectionalLight(node.color,node.intensity);
      node.getWorldPosition(sun.position);
      sun.lookAt(node.target.getWorldPosition(new Vector3()));
      sun.target.position.set(0,0,-1);
      sun.add(sun.target);
      out.add(sun);
    }else if(node.isPointLight){
      const lamp=new PointLight(node.color,node.intensity,node.distance);
      node.getWorldPosition(lamp.position);
      out.add(lamp);
    }
  });
  if(!count)throw Error("scene");
  const lens=new PerspectiveCamera(camera.getEffectiveFOV(),camera.aspect,camera.near,camera.far);
  camera.getWorldPosition(lens.position);
  camera.getWorldQuaternion(lens.quaternion);
  // glTF has no vertical sensor shift. Preserve the central viewing ray by
  // tilting only the export camera. The two-point perspective is approximate.
  const p=camera.projectionMatrix.elements;
  lens.rotateX(Math.atan(p[9]/p[5]));
  lens.name="SMK";
  out.add(lens);
  return out;
}

// Local single-file export. Procedural sky, environment illumination, bump
// layers and screen-space shadows are viewport effects, not glTF assets.
export async function glb(scene,camera){
  const copy=snapshot(scene,camera);
  const bytes=await new GLTFExporter().parseAsync(copy,{binary:true,includeCustomExtensions:false});
  return new Blob([bytes],{type:"model/gltf-binary"});
}
