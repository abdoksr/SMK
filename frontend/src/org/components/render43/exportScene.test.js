import {BoxGeometry,DataTexture,Mesh,MeshStandardMaterial,PerspectiveCamera,Scene,ShaderMaterial} from "three";
import {glb} from "./exportScene";

// Verify the privacy boundary before serialisation. The binary writer needs
// browser canvas APIs and is exercised separately in the WebGL export check.
const mockEncode=jest.fn(async()=>new ArrayBuffer(16));
jest.mock("three/examples/jsm/exporters/GLTFExporter.js",()=>({
  GLTFExporter:class {parseAsync(...args){return mockEncode(...args);}}
}));

test("the snapshot omits project metadata and the shader dome and keeps the original camera unchanged",async()=>{
  const scene=new Scene(),camera=new PerspectiveCamera(38,1.6,.03,600);
  camera.projectionMatrix.elements[9]=.19;
  const map=new DataTexture(new Uint8Array([0,44,55,255]),1,1);
  map.repeat.set(2,7);
  const object=new Mesh(new BoxGeometry(),new MeshStandardMaterial({map}));
  object.position.set(1,2,-3);
  scene.add(object,new Mesh(new BoxGeometry(),new ShaderMaterial()));
  for(const item of [camera,scene,object,object.geometry,object.material,map]){
    item.name="Private project";
    item.userData.hidden="Private metadata";
  }
  const bytes=await glb(scene,camera);
  expect(bytes.type).toBe("model/gltf-binary");
  const [snapshot,options]=mockEncode.mock.calls[0];
  expect(options.binary).toBe(true);
  expect(snapshot.children).toHaveLength(2);
  const [mesh,view]=snapshot.children;
  expect(mesh.position.toArray()).toEqual([1,2,-3]);
  expect(mesh.material.map.repeat.toArray()).toEqual([2,7]);
  expect(view.isPerspectiveCamera).toBe(true);
  expect(view.rotation.x).toBeGreaterThan(0);
  expect(camera.rotation.x).toBe(0);
  for(const item of [view,snapshot,mesh,mesh.geometry,mesh.material,mesh.material.map]){
    expect(item.name).not.toContain("Private");
    expect(item.userData).toEqual({});
  }
  expect(object.userData.hidden).toEqual("Private metadata");
});

test("disallow external textures and exports without a visible model",async()=>{
  const scene=new Scene(),camera=new PerspectiveCamera();
  await expect(glb(scene,camera)).rejects.toThrow("scene");
  scene.add(new Mesh(new BoxGeometry(),new MeshStandardMaterial({map:{image:{src:"outside"}}})));
  await expect(glb(scene,camera)).rejects.toThrow("texture");
});
