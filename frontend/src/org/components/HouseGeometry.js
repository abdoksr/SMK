import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { furnish } from "./StudyFurniture";

// P14 receives measured solids in global millimetres. Convert to metres once.
// Finishes are only applied to this view, never to the source or IFC geometry.
const ring = path => new T.Shape(path.map(([x,y]) => new T.Vector2(x/1000,y/1000)));
const normal = colour => new T.MeshStandardMaterial({color:colour,roughness:0.87,side:T.DoubleSide});

function flooring(wood, base, grout, step) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 512;
  const c = canvas.getContext("2d");
  c.fillStyle = base; c.fillRect(0,0,512,512);
  c.strokeStyle = grout; c.lineWidth = 1.6;
  let seed = 53;
  const random = () => ((seed = 16807*seed%2147483647)/2147483647);
  for (let y=0;y<512;y+=wood?32:128) {
    for (let x=wood ? -(y/32%4)*64 : 0;x<512;x+=wood?256:128) {
      const w=wood?256:128,h=wood?32:128;
      c.fillStyle = 'rgba(100,57,32,'+random()*(wood?0.13:0.055)+')';
      c.fillRect(x,y,w,h); c.strokeRect(x,y,w,h);
    }
  }
  for (let i=0;i<3000;i++) {
    c.fillStyle = 'rgba(90,55,24,'+random()*0.045+')';
    c.fillRect(random()*512,random()*512,wood?random()*45:2,1);
  }
  const texture = new T.CanvasTexture(canvas);
  texture.wrapS = texture.wrapT = T.RepeatWrapping;
  texture.repeat.set(1/step,1/step);
  texture.colorSpace = T.SRGBColorSpace;
  const material = normal(0xffffff);
  material.map = texture;
  return material;
}

function floorMaterials() {
  return {
    oak:flooring(true,"#e8c497","#ca9e70",2.6),
    stone:flooring(false,"#ede0cc","#d3c3ae",2.4),
    bath:flooring(false,"#a4c1b9","#76968b",1.2),
    outdoor:flooring(false,"#dcb18e","#ad8160",2)
  };
}

function makeStorey(floor, cut, isolated, furniture, mats) {
  const group = new T.Group(), batches = new Map();
  group.name = floor.label;
  const pitch = floor.height_mm/1000;
  const ceiling = cut ? 1.22 : pitch;
  // Batch opaque solids by finish, leaving glazing independent.
  function add(geometry, mat) {
    if (!batches.has(mat)) batches.set(mat,[]);
    batches.get(mat).push(geometry);
  }
  function rect(x,y,z,w,d,h,material) {
    if (h<=0 || w<=0 || d<=0) return;
    const g=new T.BoxGeometry(w,d,h).toNonIndexed();
    add(g.translate(x+w/2,y+d/2,z+h/2),material);
  }
  function horizontal(polygon, height, mat) {
    const g=new T.ShapeGeometry(ring(polygon)).toNonIndexed();
    add(g.translate(0,0,height),mat);
  }
  function joinery(e,z,h,fullHeight) {
    const pts=e.polygon, xs=pts.map(p=>p[0]/1000),ys=pts.map(p=>p[1]/1000);
    const x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,d=Math.max(...ys)-y;
    const alongX=w>d, L=Math.max(w,d), depth=Math.min(w,d);
    function piece(a,b,length,thick,start,rise,mat) {
      const height=Math.min(h-start,rise);
      if (alongX) rect(x+a,y+depth/2+b-thick/2,z+start,length,thick,height,mat);
      else rect(x+depth/2+b-thick/2,y+a,z+start,thick,length,height,mat);
    }
    const window=e.kind==="window", frame=window?mats.iron:mats.wood;
    piece(0,0,.05,.1,0,h,frame);
    piece(L-.05,0,.05,.1,0,h,frame);
    piece(.05,0,L-.1,.1,fullHeight-.052,.052,frame);
    if (window) {
      piece(0,0,L,.11,0,.048,frame);
      piece(.05,0,L-.10,.012,.048,fullHeight-.1,mats.glass);
      const divisions=Math.ceil(L/.82);
      for(let j=1;j<divisions;j++) piece(j*L/divisions-.019,0,.038,.075,0,h,frame);
      piece(-.036,0,L+.072,.19,-.044,.044,mats.sill);
      // Slim recessed reveal and transom use the width of the actual bay.
      for(const side of [-1,1]) {
        piece(0,side*.069,.028,.055,0,h,mats.wood);
        piece(L-.028,side*.069,.028,.055,0,h,mats.wood);
        piece(0,side*.069,L,.055,fullHeight-.03,.03,mats.wood);
      }
      if(L>1) piece(.05,0,L-.10,.048,fullHeight*.76,.026,mats.iron);
    } else {
      piece(.05,0,L-.10,.045,0,fullHeight-.055,mats.door);
      const count=Math.round(L/.13);
      for (let j=1;j<count;j++) piece(j*L/count,0,.009,.048,0,fullHeight-.055,mats.wood);
      piece(L-.175,0,.034,.128,.91,.19,mats.iron);
      for(const sign of [-1,1]) piece(L-.28,sign*.065,.14,.02,1,.022,mats.brass);
    }
  }
  for(const e of floor.elements) {
    const z=(e.z-floor.elevation_mm)/1000, h=e.height/1000;
    const trim=["wall","partition","door","window","parapet"].includes(e.kind);
    const visible=trim ? Math.min(h,ceiling-z) : h;
    if (visible<=0 || (e.kind==="roof" && isolated)) continue;
    if (e.kind==="door" || e.kind==="window") {
      joinery(e,z,visible,h);
      continue;
    }
    const g=new T.ExtrudeGeometry(ring(e.polygon),{depth:visible,bevelEnabled:false});
    add(g.translate(0,0,z),mats[e.kind]);
    if (visible<h) horizontal(e.polygon,z+visible+.001,mats.cut);
    if (e.kind==="court") horizontal(e.polygon,z+visible+.001,mats.outdoor);
    if (e.kind==="stair"||e.kind==="landing") horizontal(e.polygon,z+visible+.002,mats.tread);
    if (e.kind==="parapet") horizontal(e.polygon,z+visible+.002,mats.sill);
  }
  for(const cell of floor.cells) {
    if (cell.role==="stairs") continue;
    let mat=mats.oak;
    if (["storage","entry","corridor","kitchen","shop"].includes(cell.role)) mat=mats.stone;
    if (["wc","laundry"].includes(cell.role)) mat=mats.bath;
    if (cell.role==="terrace") mat=mats.outdoor;
    horizontal(cell.polygon,.002,mat);
  }
  for(const [mat, geometries] of batches) {
    const surface=new T.Mesh(mergeGeometries(geometries),mat);
    surface.castShadow=mat!==mats.glass;
    surface.receiveShadow=true;
    group.add(surface);
    for(const g of geometries) g.dispose();
  }
  group.add(furnish(floor.objects.filter(o=>furniture || o.kind==="guardrail"),floor.cells,floor));
  return group;
}

export function makeHouse(data, view, lowWalls, furniture) {
  const isolated=Number.isInteger(view), exploded=view==="exploded";
  const root=new T.Group(), storeys=new T.Group();
  const mats={
    ...floorMaterials(),
    wall:normal("#fcf4e6"),partition:normal("#f8f1e7"),slab:normal("#d6c1a9"),
    roof:normal("#e8d6bf"),parapet:normal("#f5edde"),court:normal("#c7b295"),
    stair:normal("#af906f"),landing:normal("#d1bba0"),tread:normal("#deaa76"),
    door:normal("#b27546"),wood:normal("#6e412c"),iron:normal("#233f43"),
    sill:normal("#dbc3a2"),brass:normal("#deb175"),cut:normal("#796354"),
    glass:new T.MeshStandardMaterial({color:"#50848e",roughness:.23,transparent:true,opacity:.64,
      depthWrite:false,side:T.DoubleSide})
  };
  data.floors.forEach((f,i)=>{
    if (isolated && i!==view) return;
    const floor=makeStorey(f,isolated&&lowWalls,isolated,furniture,mats);
    floor.position.z=isolated?0:f.elevation_mm/1000+(exploded?i*2.45:0);
    storeys.add(floor);
  });
  const bounds=new T.Box3().setFromObject(storeys);
  const centre=bounds.getCenter(new T.Vector3()),size=bounds.getSize(new T.Vector3());
  storeys.position.copy(centre).negate();
  root.add(storeys);
  root.rotation.x=-Math.PI/2;
  root.updateMatrixWorld();
  return {root,size,centre};
}

export function disposeTree(root) {
  const materials=new Set(), geometries=new Set();
  root.traverse(node=>{
    if(node.isInstancedMesh) node.dispose();
    if(node.geometry) geometries.add(node.geometry);
    if(node.material) materials.add(node.material);
  });
  geometries.forEach(g=>g.dispose());
  materials.forEach(m=>{m.map?.dispose();m.dispose();});
}
