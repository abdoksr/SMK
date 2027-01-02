import {gardenEntrance,poolFits} from "./garden";
import {PerspectiveCamera,Vector3} from "three";
import {pose} from "./engine";
import {sunPosition} from "./light";
import {restore} from "./memory";

// XYZ plan coordinates in metres. Restrict the handoff to a single storey
// plus the soffit above. No client name, address, URLs, or free text.
const xyz=v=>[v.x,-v.z,v.y];
const supported=new Set(["bed","sofa","counter","table","wardrobe","storage","desk","chair","dining_table","dining_chair","basin","shower","toilet"]);
export function cyclesView(view,model){
  return !!view.eye&&model.floors.some((f,i)=>f.objects?.some(o=>
    ["bed","sofa","basin"].includes(o.kind)&&(view.room||view.id)==="room-"+i+"-"+o.cell));
}
function rect(p){
  const x=p.map(q=>q[0]),y=p.map(q=>q[1]);
  if(p.length!==4||new Set(x).size!==2||new Set(y).size!==2)throw Error("shape");
  return [Math.min(...x),Math.min(...y),Math.max(...x),Math.max(...y)].map(v=>v/1000);
}
export function specification(model,view,style){
  if(!cyclesView(view,model)||view.id!==style.view)throw Error("room");
  const cfg=restore(JSON.stringify({format:"SMK-CAMERA-43",style}),[view]);
  const [,level,focus]=view.id.split("-").map(Number);
  const storey=model.floors[level],z=level*model.H;
  const camera=new PerspectiveCamera();
  pose(camera,model,view,cfg);
  const parts=model.parts.filter(p=>p.index===level||(p.index===level+1&&p.kind==="slab"))
    .filter(p=>["wall","slab","partition","door","window","stair","roof"].includes(p.kind))
    .map(p=>[p.kind==="roof"?"slab":p.kind,...[p.x,p.y,p.z-z,p.u,p.v,p.w-z].map(v=>v/1000)]);
  // Keep the actual walls of an adjoining L-shaped washroom in parts.
  // Its non-rectangular floor cannot be an interior fit-out rectangle.
  const rooms=storey.cells.filter(c=>c.number===focus||(!(c.role==="bath"&&c.polygon?.length===6)&&
      storey.objects.some(o=>o.cell===c.number&&supported.has(o.kind))))
    .map(c=>({id:+c.number,bounds:rect(c.polygon),items:storey.objects
      .filter(o=>o.cell===c.number&&supported.has(o.kind)).map(o=>[o.kind,...rect(o.polygon)])}));
  const eye=xyz(camera.position);
  eye[2]-=z/1000;
  const result={format:"SMK-CYCLES-44",focus,parts,rooms,width:model.W/1000,depth:model.D/1000,
    height:(model.H-200)/1000,elevation:z/1000,eye,ray:xyz(camera.getWorldDirection(new Vector3())),
    fov:camera.fov,shift:camera.projectionMatrix.elements[9],sun:xyz(sunPosition(cfg.time,cfg.azimuth)),style:cfg};
  if(view.cutNear)Object.assign(result,{cutNear:camera.near,pan:camera.projectionMatrix.elements[8]});
  if(!rooms.some(r=>r.id===focus)||JSON.stringify(result).includes("null"))throw Error("geometry");
  return result;
}

export async function cyclesArchive(model,view,style,fr,signal){
  const spec=specification(model,view,style);
  const {zipSync,strToU8}=await import("three/examples/jsm/libs/fflate.module.js");
  const files={"scene.json":strToU8(JSON.stringify(spec))};
  await Promise.all(["studio.py","textiles.py"].map(async key=>{
    const r=await fetch("/smk44/"+key,{signal,credentials:"omit"});
    const code=await r.text();
    if(!r.ok||!code.includes("import bpy")||/^\s*</.test(code))throw Error("template");
    files[key]=strToU8(code);
  }));
  const cmd="blender --background --factory-startup --python-exit-code 1 --python studio.py";
  const guide=fr?
    `SMK   /   Intérieurs P95

Décompressez le dossier sur un ordinateur équipé de Blender 4.3. Ouvrez un terminal dans ce dossier et exécutez
${cmd}

Si la commande blender est inconnue, indiquez le chemin complet de l’application. Sous Windows, dans PowerShell, vous pouvez utiliser
& "C:\\Program Files\\Blender Foundation\\Blender 4.3\\blender.exe" --background --factory-startup --python-exit-code 1 --python studio.py

Le calcul local crée SMK.blend et SMK.png. Pour une épreuve rapide, ajoutez « -- 640 12 » à la commande. Déplacez les résultats avant de relancer le calcul. Le fichier .blend reste éditable.

La maquette reprend l’étage et la caméra de l'étude. Habillage, rideaux, objets et paysage sont indicatifs. Vérifiez chaque dégagement avant présentation. Le fichier contient le plan. Conservez-le en privé. N’exécutez que les scripts de votre propre export SMK.
`:
    `SMK   /   Interiors P95

Extract to a PC with Blender 4.3. Open a terminal there and run
${cmd}

Use the full path to Blender if required. Append " -- 640 12" for a proof. The script writes SMK.blend and SMK.png locally. Move previous results before running again. Finishes, furniture and surroundings are illustrative. Check clearances before presentation. Keep this plan private. Only run scripts from your own SMK export.
`;
  files["LISEZ-MOI.txt"]=strToU8("\uFEFF"+guide);
  return new Blob([zipSync(files,{level:5})],{type:"application/zip"});
}

// The GLB carries the live meshes. Reconstruct the camera shift glTF cannot store.
export function exteriorSpec(model,view,style){
  if(view.study||view.eye||view.id!==style.view)throw Error("exterior");
  const cfg=restore(JSON.stringify({format:"SMK-CAMERA-43",style}),[view]);
  const camera=new PerspectiveCamera();
  pose(camera,model,view,cfg);
  return {format:"SMK-EXTERIEUR-55",width:model.W/1000,depth:model.D/1000,
    entry:gardenEntrance(model),garden:cfg.garden,facade:cfg.facade,
    pool:!!cfg.pool&&poolFits(model)&&cfg.garden!=="none",eye:xyz(camera.position),fov:camera.fov,
    ray:xyz(camera.getWorldDirection(new Vector3())),shift:camera.projectionMatrix.elements[9],
    sun:xyz(sunPosition(cfg.time,cfg.azimuth)),exposure:cfg.exposure,time:cfg.time};
}

export async function exteriorArchive(studio,model,view,style,fr,signal){
  const cfg=exteriorSpec(model,view,style);
  const {zipSync,strToU8}=await import("three/examples/jsm/libs/fflate.module.js");
  const r=await fetch("/smk55/exterieur.py",{signal,credentials:"omit"});
  const script=await r.text();
  if(!r.ok||!script.includes("import bpy")||/^\s*</.test(script))throw Error("script");
  studio.draw(style,640,0,false);
  const data=await studio.exportScene();
  const guide=fr?"Perspective d’intention. Conservez ce dossier privé. Décompressez dans un dossier vide puis ouvrez le terminal dans ce dossier. Lancez uniquement le script issu de votre application. Blender 4.3 crée Facade.blend et Facade.png. Paysage et enduits illustratifs.":"Concept study. Keep private. Extract into an empty folder and run only a trusted export from this app in Blender 4.3. Creates Facade.png and Facade.blend. Illustrative planting and finishes.";
  return new Blob([zipSync({"exterieur.py":strToU8(script),"SMK.glb":new Uint8Array(await data.arrayBuffer()),
    "cadrage.json":strToU8(JSON.stringify(cfg)),"LISEZ-MOI.txt":strToU8(guide+"\n\nblender --background --factory-startup --python-exit-code 1 --python exterieur.py -- 1280 32\n")},{level:2})],{type:"application/zip"});
}
