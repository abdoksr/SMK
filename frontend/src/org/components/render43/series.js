import {restore} from "./memory";
import {describe} from "./directions";
import {cyclesView,exteriorSpec,specification} from "./cycles";
import {poolFits} from "./garden";

export const profiles=[
  ["proof","Épreuve · 640 × 400","Proof · 640 × 400"],
  ["review","Présentation · 1 280 × 800","Presentation · 1280 × 800"],
  ["print","Haute définition · 1 920 × 1 200","High resolution · 1920 × 1200"]
];

// Images, AI edits and project metadata do not enter the render job.
export function seriesViews(model,views,shots){
  return shots.flatMap(shot=>{
    if(shot.external||shot.ai)return [];
    const view=views.find(v=>v.id===shot.style?.view);
    if(!view||view.study|| (view.eye&&(!cyclesView(view,model)||!shot.style.furnished)))return [];
    const style=restore(JSON.stringify({format:"SMK-CAMERA-43",style:shot.style}),[view]);
    if(style.pool&&!poolFits(model))return [];
    return [{view,style}];
  });
}
async function script(url,signal){
  const res=await fetch(url,{signal,credentials:"omit"});
  const code=await res.text();
  if(!res.ok||!code.includes("import bpy")||/^\s*</.test(code))throw Error("template");
  return code;
}
export async function seriesPackage(studio,model,views,shots,profile,fr,signal,progress){
  const rows=seriesViews(model,views,shots);
  if(!rows.length||rows.length>6||!profiles.some(([key])=>key===profile))throw Error("series");
  const {zipSync,strToU8}=await import("three/examples/jsm/libs/fflate.module.js");
  const runner=await script("/smk75/serie.py",signal);
  if(!runner.includes("SMK-SERIE-75"))throw Error("runner");
  const files={"serie.py":strToU8(runner)},jobs=[],scripts=new Map();
  async function include(dir,src,name){
    if(!scripts.has(src))scripts.set(src,strToU8(await script(src,signal)));
    files[dir+name]=scripts.get(src);
  }
  let memory=0;
  for(let i=0;i<rows.length;i++){
    const {view,style}=rows[i],dir=String(i+1).padStart(2,"0")+"/";
    if(signal.aborted)throw Error("aborted");
    if(view.eye){
      files[dir+"scene.json"]=strToU8(JSON.stringify(specification(model,view,style)));
      await include(dir,"/smk44/studio.py","studio.py");
      await include(dir,"/smk44/textiles.py","textiles.py");
    }else{
      const data=exteriorSpec(model,view,style);
      files[dir+"cadrage.json"]=strToU8(JSON.stringify(data));
      await include(dir,"/smk55/exterieur.py","exterieur.py");
      if(signal.aborted)throw Error("aborted");
      studio.draw(style,480,0,false);
      const blob=await studio.exportScene();
      memory+=blob.size;
      if(memory>64*1024*1024)throw Error("memory");
      files[dir+"SMK.glb"]=new Uint8Array(await blob.arrayBuffer());
    }
    jobs.push({kind:view.eye?"inside":"outside",mood:describe(style,fr)});
    progress(Math.round(96*(i+1)/rows.length));
    await new Promise(resolve=>setTimeout(resolve,16));
  }
  if(signal.aborted)throw Error("aborted");
  const plan={format:"SMK-SERIE-75",lang:fr?"fr":"en",profile,jobs};
  files["serie.json"]=strToU8(JSON.stringify(plan,null,2));
  const command="blender -b --factory-startup --threads 2 --python-exit-code 1 --python serie.py";
  const guide=fr?
    "Série SMK · Conservez les données du plan en privé. Utilisez uniquement votre propre export. Décompressez dans un dossier vide, ouvrez le terminal dans ce dossier puis exécutez avec Blender 4.3.\n\n"+command+
    "\n\nLes vues seront calculées sur cet ordinateur, l’une après l’autre. Ouvrez SMK-"+profile+"/index.html pour examiner les PNG. Les fichiers .blend et les journaux sont numérotés. La même commande reprend les vues manquantes. Déplacez les sorties partielles ou à recalculer avant de relancer. Les habillages et la végétation restent indicatifs.":
    "SMK series · Keep plan data private. Use only your own export. Extract to an empty folder. In that folder run this command using Blender 4.3.\n\n"+command+
    "\n\nViews render sequentially on this computer. Open SMK-"+profile+"/index.html for the PNGs. Each job has a .blend file and log. Run again to resume. Move partial or outdated output pairs before repeating. Styling and surroundings are illustrative.";
  files["LISEZ-MOI.txt"]=strToU8("\uFEFF"+guide);
  return new Blob([zipSync(files,{level:2})],{type:"application/zip"});
}
