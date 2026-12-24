import { useState } from "react";
import { validReport } from "./ArchicadBridge";
import { downloadLocal } from "./studyFiles";
import { GhostBtn } from "./kit";

// This compares an explicit local report to the whole export, including
// hidden floors. The reader cannot establish which file was imported.
export function compareCounts(q, report) {
  if (!validReport(report)) throw new Error("Invalid Archicad summary");
  const {counts,measured_zones,area_m2}=report;
  const complete=measured_zones===counts.Zone && measured_zones>0;
  const pairs=[
    ["Wall",q.walls,counts.Wall],["Door",q.doors,counts.Door],["Window",q.windows,counts.Window],
    ["Slab",q.storeys+q.stairs,counts.Slab],["Zone",q.spaces,counts.Zone],
    ["Area",q.area_m2,complete?area_m2:null],
  ];
  return pairs.map(([kind,expected,actual])=>{
    const delta=actual===null?null:Math.round((actual-expected)*1000000)/1000000;
    return {kind,expected,actual,delta};
  });
}

export default function NativeComparison({fr,q,prefix}) {
  const tr=(a,b)=>fr?a:b;
  const [result,set]=useState(null);
  const names={Wall:tr("Murs et cloisons","Walls and partitions"),Door:tr("Portes","Doors"),
    Window:tr("Fenêtres","Windows"),Zone:tr("Espaces","Spaces"),Slab:tr("Dalles et paliers","Slabs and landings"),
    Area:tr("Surface en m²","Area in m²")};
  const fmt=n=>n===null?"—":n.toLocaleString(fr?"fr-FR":"en-GB",{maximumFractionDigits:6});
  async function read(e) {
    const f=e.target.files?.[0];
    e.target.value="";
    if (!f) return;
    set({pending:true});
    try {
      if (f.size<2||f.size>16384) throw new Error();
      const row=JSON.parse(await f.text());
      const rows=compareCounts(q,row);
      set({rows,version:row.version,build:row.build,created:row.created_at});
    }catch{set({failed:true});}
  }
  return <details className="rounded-lg border p-3" style={{borderColor:"var(--org-border)"}}>
    <summary className="cursor-pointer font-medium">{tr("Comparer l’IFC à un relevé Archicad","Compare IFC to an Archicad report")}</summary>
    <div className="mt-2 space-y-2">
      <p>{tr("Ouvrez l’IFC dans un fichier vierge et lancez le lecteur du kit Windows. Sélectionnez son JSON pour comparer le bâtiment entier dans ce navigateur, sans envoi.",
        "Open the IFC in a blank project and run the Windows kit reader. Select its JSON to compare the entire building locally without uploading.")}</p>
      <input type="file" className="w-full min-w-0" accept=".json" aria-label={tr("Relevé Archicad","Archicad report")}
        data-testid={prefix+"ifc-report"} disabled={result?.pending} onChange={read}/>
      <p>{tr("La comparaison ne prouve ni l’origine du fichier ni la conformité du dessin. Le traducteur peut scinder des murs ou convertir des éléments en objets.",
        "Counts prove neither source identity nor design compliance. Translators may split walls or convert elements to objects.")}</p>
      {result?.failed && <p role="alert">{tr("Relevé invalide. Utilisez le fichier JSON du lecteur.","Invalid report. Use the reader’s JSON file.")}</p>}
      {result?.rows && <div className="space-y-2" data-testid={prefix+"ifc-deltas"}>
        <p>Archicad {result.version} · {result.build} · {result.created}</p>
        <table className="w-full text-right tabular-nums"><thead><tr>
          <th className="text-left">{tr("Élément","Element")}</th><th>IFC</th><th>Archicad</th><th>{tr("Écart","Delta")}</th>
        </tr></thead><tbody>{result.rows.map(({kind,expected,actual,delta})=><tr key={kind}>
          <th scope="row" className="text-left font-normal">{names[kind]}</th>
          <td>{fmt(expected)}</td><td>{fmt(actual)}</td><td className={delta!==0?"font-bold":""}>{fmt(delta)}</td>
        </tr>)}</tbody></table>
        {result.rows.some(row=>row.actual===null) && <p role="status">{tr("Zones partiellement mesurées ou absentes. Surface non comparable.",
          "Missing or partially measured zones. Area cannot be compared.")}</p>}
        <GhostBtn onClick={()=>downloadLocal(new Blob([JSON.stringify(result,null,2)],{type:"application/json"}),"SMK-IFC-Archicad.json")}>
          {tr("Télécharger les écarts","Download differences")}
        </GhostBtn>
      </div>}
    </div>
  </details>;
}
