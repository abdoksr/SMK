import {useState} from "react";
import {downloadLocal} from "../studyFiles";
import {describe} from "./directions";
import {readFinishes,writeFinishes,sampleFile,suggest} from "./moods";

const key="smk.finitions.v65";
const action="min-h-10 rounded-lg border px-3 py-1 font-medium disabled:opacity-40";
function restore(){
  try{
    const list=JSON.parse(localStorage.getItem(key));
    if(Array.isArray(list))return list.slice(0,8).map(readFinishes);
  }catch{}
  return [];
}
export default function StudioStyles({fr,settings,change,disabled,canExport}){
  const [book,setBook]=useState(restore),[pending,preview]=useState(null);
  const [busy,block]=useState(false),[error,report]=useState("");
  const tr=(a,b)=>fr?a:b;
  function save(list){
    try{
      localStorage.setItem(key,JSON.stringify(list.map(writeFinishes)));
      setBook(list);report("");
    }catch{report(tr("Stockage indisponible sur cet appareil.","Storage unavailable on this device."));}
  }
  async function load(e,fileMode){
    const file=e.target.files?.[0];e.target.value="";
    if(!file)return;
    preview(null);block(true);report("");
    try{
      if(fileMode){
        if(file.size>2048)throw Error("size");
        preview({values:readFinishes(await file.text()),colors:[]});
      }else{
        const colors=await sampleFile(file);
        preview({values:suggest(colors),colors});
      }
    }catch{report(tr("Fichier incompatible ou trop grand.","Unsupported or oversized file."));}
    finally{block(false);}
  }
  const current=writeFinishes(settings);
  return <details className="min-w-0 space-y-3 rounded-lg border p-3">
    <summary className="cursor-pointer font-semibold" data-testid="render-moods">{tr("Références et palettes du studio","Studio references and palettes")}</summary>
    <p>{tr("Choisir une photo pour proposer des finitions à partir de ses couleurs. Analyse sur cet appareil, sans envoi ni sauvegarde de la photo. JPG, PNG ou WebP, 10 Mo et 25 Mpx maximum.",
      "Suggest finishes from local colours. The photo is never saved or uploaded. JPG, PNG or WebP, up to 10 MB and 25 MP.")}</p>
    <fieldset disabled={disabled||busy} className="min-w-0 space-y-3">
      <input type="file" className="w-full min-w-0" aria-label={tr("Photo d’inspiration","Reference photo")} data-testid="render-sample" accept="image/png,image/jpeg,image/webp" onChange={e=>load(e,false)}/>
      {pending&&<div className="space-y-2" data-testid="render-suggestion">
        <div className="flex overflow-hidden rounded-lg">{pending.colors.map(({rgb,weight},i)=><span key={i} style={{height:32,width:100*weight+"%",backgroundColor:"rgb("+rgb.join(",")+")"}}/>)}</div>
        <p>{describe(pending.values,fr)}</p>
        <button type="button" className={action} data-testid="render-adopt" onClick={()=>change(pending.values)}>{tr("Appliquer les finitions proposées","Apply suggested finishes")}</button>
      </div>}
      <p>{tr("Les palettes enregistrées sont communes aux projets de ce navigateur. Elles contiennent uniquement six choix de matières.","Saved palettes are shared across projects in this browser. Each stores only six finish choices.")}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" data-testid="render-save-mood" className={action} disabled={book.length>=8||book.some(o=>writeFinishes(o)===current)} onClick={()=>save([...book,readFinishes(current)])}>{tr("Mémoriser","Save palette")} · {book.length}/8</button>
        <button type="button" className={action} disabled={!canExport} data-testid="render-mood-file" onClick={()=>downloadLocal(new Blob([current],{type:"application/json"}),"SMK-Finitions.json")}>{tr("Exporter","Export")} JSON</button>
      </div>
      <label className="block">{tr("Charger une palette SMK","Import SMK palette")}<input type="file" className="mt-1 block w-full min-w-0" data-testid="render-load-mood" accept=".json" onChange={e=>load(e,true)}/></label>
      {book.map((values,i)=><div key={i} className="flex flex-wrap items-center gap-2">
        <button type="button" data-testid={"render-mood-"+i} className={action+" flex-1 text-left"} onClick={()=>change(values)}>{describe(values,fr)}</button>
        <button type="button" className={action} data-testid={"render-forget-"+i} onClick={()=>save(book.filter((_,k)=>k!==i))}>{tr("Effacer","Delete")}</button>
      </div>)}
    </fieldset>
    <p role="status">{busy?tr("Lecture…","Reading…"):error}</p>
  </details>;
}
