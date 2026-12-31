import * as T from "three";

// Batch by material rather than draw each cushion seam / pendant rib
// separately. Helpers' local +Z always points towards the front of the item.
function rounded(w,h,d,r) {
  const geo=new T.BoxGeometry(w,h,d,5,5,5);
  const a=geo.attributes.position,n=geo.attributes.normal;
  const radius=Math.min(w*.45,h*.45,d*.45,r);
  const pos=new T.Vector3(),normal=new T.Vector3(),corner=new T.Vector3();
  const half=[w/2,h/2,d/2];
  for(let i=0;i<a.count;i++){
    pos.fromBufferAttribute(a,i);
    half.forEach((v,j)=>{
      const x=pos.getComponent(j);
      const q=Math.round((x/v+1)*2.5);
      const inset=q<=2?q:5-q;
      const sign=x>=0?1:-1;
      corner.setComponent(j,sign*(v-radius));
      normal.setComponent(j,sign*(1-inset/2));
    });
    normal.normalize();
    pos.copy(corner).addScaledVector(normal,radius);
    n.setXYZ(i,normal.x,normal.y,normal.z);
    a.setXYZ(i,pos.x,pos.y,pos.z);
  }
  return geo;
}

export function fittings(group,material) {
  const batches=new Map();
  const cube=new T.BoxGeometry(),plane=new T.PlaneGeometry();
  const globe=new T.SphereGeometry(1,14,9);
  const matrix=new T.Matrix4(),rotation=new T.Quaternion(),offset=new T.Vector3(),scale=new T.Vector3();
  const p=new T.Vector3(),norm=new T.Matrix3(),frame=new T.Matrix4();
  function add(key,shape,x,y,z,w=1,h=1,d=1,rx=0,ry=0,rz=0,tile=0) {
    if(!(w>0&&h>0&&d>0))return;
    if(!batches.has(key))batches.set(key,{positions:[],normals:[],uvs:[],indices:[]});
    const {positions,normals,uvs,indices}=batches.get(key);
    const start=positions.length/3, a=shape.attributes;
    rotation.setFromEuler(new T.Euler(rx,ry,rz));
    matrix.compose(offset.set(x,y,z),rotation,scale.set(w,h,d)).premultiply(frame);
    norm.getNormalMatrix(matrix);
    for(let i=0;i<a.position.count;i++){
      p.fromBufferAttribute(a.position,i).applyMatrix4(matrix);
      positions.push(p.x,p.y,p.z);
      if(tile)uvs.push(p.x/tile,-p.z/tile);
      else uvs.push(a.uv.getX(i),a.uv.getY(i));
      p.fromBufferAttribute(a.normal,i).applyMatrix3(norm).normalize();
      normals.push(p.x,p.y,p.z);
    }
    for(const i of shape.index.array)indices.push(i+start);
  }
  function finish(){
    for(const [key,b] of batches){
      const shape=new T.BufferGeometry();
      shape.setAttribute("position",new T.Float32BufferAttribute(b.positions,3));
      shape.setAttribute("normal",new T.Float32BufferAttribute(b.normals,3));
      shape.setAttribute("uv",new T.Float32BufferAttribute(b.uvs,2));
      shape.setIndex(b.indices);
      const mesh=new T.Mesh(shape,material(key));
      mesh.name="SMK / interior / "+key;
      mesh.castShadow=!["shadow","bulb"].includes(key);
      mesh.receiveShadow=key!=="shadow";
      group.add(mesh);
    }
  }
  return {
    finish,
    face(x=0,y=0,z=0,az=0){frame.makeRotationY(az).setPosition(x,y,z);},
    box:(key,x,y,z,w,h,d,...rot)=>add(key,cube,x,y,z,w,h,d,...rot),
    soft:(key,x,y,z,w,h,d,r,...rot)=>add(key,rounded(w,h,d,r),x,y,z,1,1,1,...rot),
    sphere:(key,x,y,z,w,h,d,...rot)=>add(key,globe,x,y,z,w,h,d,...rot),
    cone:(key,x,y,z,top,bottom,h,...rot)=>add(key,new T.CylinderGeometry(top,bottom,h,24),x,y,z,1,1,1,...rot),
    floor:(key,x,y,z,w,d,tile)=>add(key,plane,x,y,z,w,d,1,-Math.PI/2,0,0,tile)
  };
}
