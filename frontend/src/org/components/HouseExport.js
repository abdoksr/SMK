import { Color, Matrix4, Mesh } from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { makeHouse, disposeTree } from "./HouseGeometry";

// Some editors ignore instanced colours. Expand these few furnishings into
// ordinary nodes, sharing geometries and materials so each item remains editable.
function expandInstances(group) {
  const instances=[], palette=new Map();
  group.traverse(o=>{if(o.isInstancedMesh) instances.push(o);});
  const tint=new Color(), transform=new Matrix4();
  for(const batch of instances) {
    for(let i=0;i<batch.count;i++) {
      batch.getColorAt(i,tint);
      let mat=palette.get(tint.getHex());
      if(!mat) {
        mat=batch.material.clone();
        mat.color.copy(tint);
        palette.set(tint.getHex(),mat);
      }
      const part=new Mesh(batch.geometry,mat);
      batch.getMatrixAt(i,transform);
      transform.decompose(part.position,part.quaternion,part.scale);
      batch.parent.add(part);
    }
    batch.removeFromParent();
    batch.material.dispose();
    batch.dispose();
  }
}

// Export the whole building in metres relative to its original zero, with no
// display-only clipping, lowered walls, camera, shadows or exploded spacing.
export async function buildingGLB(model,furniture) {
  const {root}=makeHouse(model,"building",false,furniture);
  try {
    const levels=root.children[0];
    levels.position.set(0,0,0);
    root.name="SMK · P14";
    expandInstances(root);
    root.updateMatrixWorld(true);
    const bytes=await new GLTFExporter().parseAsync(root,{binary:true});
    return new Blob([bytes],{type:"model/gltf-binary"});
  } finally {
    disposeTree(root);
  }
}
