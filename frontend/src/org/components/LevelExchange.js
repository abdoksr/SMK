import {useState} from "react";
import LevelTrial from "./LevelTrial";
import { Files, Download } from "lucide-react";
import api from "@/org/lib/api";
import { PrimaryBtn, GhostBtn } from "./kit";
import { downloadLocal } from "./studyFiles";

export default function LevelExchange({fr,run,busy,approved,endpoint,body,floors}){
  const [file,select]=useState(null), [report,set]=useState(null);
  const tr=(a,b)=>fr?a:b;
  const max=4194304;
  const valid=file&&file.size>0&&file.size<=max&&/\.zip$/i.test(file.name);
  const disabled=busy||!approved;
  function transfer(){
    if (disabled)return;
    run(async()=>{
      const {data}=await api.post(endpoint+"export/zip",body,{responseType:"blob"});
      downloadLocal(data,"SMK-ECHANGE.zip");
    });
  }
  function check(){
    if (!valid||disabled)return;
    const form=new FormData();
    form.append("choice",JSON.stringify(body));form.append("file",file,"Plans.zip");
    set(null);
    run(async()=>{
      const {data}=await api.post(endpoint+"check",form);
      set(data);
    });
  }
  return <details className="min-w-0 space-y-3 rounded-xl border p-3 text-sm" style={{borderColor:"var(--org-border)"}}>
    <summary className="cursor-pointer font-semibold" style={{color:"var(--org-accent)"}} data-testid="levels-exchange">
      <Files size={16} className="mr-2 inline"/>{tr("Échange Archicad et AutoCAD","Archicad and AutoCAD exchange")}</summary>
    <p>{tr("Chaque niveau est fourni en DXF meublé et coté. Les DXF du dossier Presentation sont aussi comparés lors du retour. Le dossier contient la maquette IFC4, les planches PDF, les surfaces CSV et les altitudes.",
      "Each floor comes with furnished and dimensioned DXFs. Returned Presentation DXFs are also compared. Includes the IFC4 study, PDF sheets, CSV room areas and elevations.")}</p>
    <div className="flex flex-wrap gap-2 text-xs tabular-nums">
      {floors.map((p,i)=><span key={i} className="rounded border px-2 py-1" style={{borderColor:"var(--org-border)"}}>
        {"0"+(i+1)+"-"+(i?"R"+i:"RDC")+".dxf"} · {p.level.elevation_mm} mm</span>)}
    </div>
    <PrimaryBtn disabled={disabled} onClick={transfer} testId="levels-zip"><Download size={15}/>
      {tr("Télécharger le dossier ZIP","Download ZIP package")}</PrimaryBtn>
    <div className="space-y-2 border-t pt-3" style={{borderColor:"var(--org-border)"}}>
      <b>{tr("Contrôler un retour DXF","Check returned DXFs")}</b>
      <p className="text-xs leading-relaxed">{tr("Dans un projet d’essai, conservez l’origine XY et les millimètres. Réexportez les plans cotés en DXF texte UTF-8. Compressez les fichiers en gardant les noms indiqués. Le contrôle envoie le ZIP au serveur SMK pour comparaison sans le conserver. Utilisez des fichiers anonymisés.",
        "In a test project, keep the XY origin and millimetre units. Re-export dimensioned drawings as UTF-8 text DXFs. Zip them with the listed names. Checking sends the archive to the SMK server for comparison without retaining it. Use anonymised files.")}</p>
      <label className="block text-xs">{tr("Archive ZIP de test · 4 Mio maximum","Test ZIP · up to 4 MiB")}
        <input type="file" className="mt-1 block w-full min-w-0" accept=".zip,application/zip" disabled={disabled}
          data-testid="levels-return-file" onChange={e=>{select(e.target.files?.[0]||null);set(null);}}/></label>
      {file&&!valid&&<p role="alert">{tr("Vérifiez le type et la taille du ZIP.","Check ZIP type and size.")}</p>}
      <GhostBtn testId="levels-return-check" disabled={!valid||disabled} onClick={check}>{tr("Envoyer et comparer","Send and compare")}</GhostBtn>
      {report&&<div data-testid="levels-return-report" role="status" className="space-y-1 rounded-lg p-3 text-xs" style={{background:"var(--bg)"}}>
        <b>{report.ok?tr("Calques 2D comparés concordants","Selected 2D layers match"):tr("Reprise à vérifier","Review required")}</b>
        {report.levels.map(row=><p key={row.file} className="break-words">{row.file}{row.presentation?" + "+tr("meublé","furnished"):""} · {row.ok?tr("Concordant","Matched"):row.issues.join(" · ")}</p>)}
        <p>{tr("Le ZIP d’origine peut servir de témoin. Une concordance ne prouve ni le passage dans un autre logiciel ni la qualité de l’IFC ou de l’impression.",
          "The original archive can serve as a control. Matching layers do not prove external software use, IFC correctness or print quality.")}</p>
      </div>}
    </div>
    <LevelTrial fr={fr} scope={endpoint.split("/levels/")[0]} report={report} canExport={!disabled}/>
  </details>;
}
