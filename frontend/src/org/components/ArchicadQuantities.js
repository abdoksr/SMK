import { useState } from "react";
import { useAuth } from "@/org/context/AuthContext";
import { types, validReport } from "./ArchicadReport";

// Every floor must occur once. Equal totals cannot rescue a duplicated
// level, missing reference or a CAD summary attached to a different floor.
export function distinctFloors(floors) {
  if (!Array.isArray(floors) || !floors.length) return false;
  const references=new Set(), labels=new Set();
  let previous=-Infinity;
  const levels=floors.some(f=>f?.cad?.level);
  return floors.every(f=>{
    const cad=f?.cad;
    const label=f?.label?.trim();
    if (!label || labels.has(label) || !cad?.id || references.has(cad.id)) return false;
    if (levels) {
      const level=cad.level;
      if (level?.label!==label || !Number.isFinite(level.elevation_mm) || level.elevation_mm<=previous) return false;
      previous=level.elevation_mm;
    }
    labels.add(label); references.add(cad.id);
    return true;
  });
}

// The bridge counts the entire native model, never just the displayed floor.
// Do not extrapolate a partial area, even if it happens to match the sketch.
export function compareCounts(floors,report) {
  if (!distinctFloors(floors) || !validReport(report)) return null;
  const total={Door:0,Window:0,Zone:0,area_m2:0};
  for (const {cad} of floors) {
    const q=cad?.quantities;
    if (!q || q.Zone!==cad.cells?.length || !q.Zone || !(q.area_m2>0)) return null;
    for (const key of Object.keys(total)) {
      if (!Number.isFinite(q[key]) || q[key]<0 || (key!=="area_m2" && !Number.isInteger(q[key]))) return null;
      total[key]+=q[key];
    }
  }
  const measured=report.measured_zones;
  const comparable=total.Zone===report.counts.Zone && measured===total.Zone;
  return Object.entries(total).map(([key,target])=>{
    const actual=key==="area_m2" ? (comparable ? report.area_m2 : null) : report.counts[key];
    return {key,target,actual,delta:actual===null?null:actual-target};
  });
}

export default function ArchicadQuantities({floors,fr,activeId}) {
  const auth=useAuth();
  const [row,setRow]=useState(null);
  const [state,setState]=useState("initial");
  const [scope,confirmScope]=useState(false);
  if (auth?.user?.role!=="direction" || floors.some(f=>!f?.cad?.quantities)) return null;
  if (!distinctFloors(floors) || !floors.some(f=>f.cad.id===activeId)) return <p style={{color:"var(--danger)"}}>
    {fr ? "Niveaux absents, incohérents ou en double. Aucune quantité comparée." :
      "Missing, inconsistent or duplicate floors. Quantities not compared."}
  </p>;

  const tr=(a,b)=>fr?a:b;
  const number=n=>n===null?"—":n.toLocaleString(tr("fr-FR","en-GB"),{maximumFractionDigits:4});
  const lines=scope && row && compareCounts(floors,row);
  async function select(event) {
    const file=event.target.files?.[0];
    event.target.value="";
    if (!file) return;
    setRow(null); setState("reading"); confirmScope(false);
    try {
      if (!/\.json$/i.test(file.name) || !file.size || file.size>4096) throw new Error();
      const report=JSON.parse(await file.text());
      if (!compareCounts(floors,report)) throw new Error();
      setRow(report); setState("ready");
    } catch { setState("invalid"); }
  }
  return <details className="min-w-0 rounded-lg border p-3 text-sm" style={{borderColor:"var(--org-border)"}}>
    <summary className="cursor-pointer font-medium" data-testid="archicad-native">
      {tr("Archicad · Comparer les quantités du bâtiment","Archicad · Compare building quantities")}
    </summary>
    <div className="mt-2 space-y-2">
      <p>{tr("Utilisez le relevé JSON du kit Windows sur une copie de la maquette BIM native. Le fichier reste dans ce navigateur.",
        "Use the Windows kit JSON report from a copy of the native BIM model. The file stays in this browser.")}</p>
      <label className="block">{tr("Choisir le relevé local","Select local report")}
        <input type="file" className="block w-full min-w-0" accept=".json" disabled={state==="reading"}
          data-testid="archicad-native-file" onChange={select}/>
      </label>
      {state==="invalid" && <p role="alert" style={{color:"var(--danger)"}}>
        {tr("Relevé non comparable. Vérifiez le JSON du kit et sa taille de 4 Kio maximum.",
          "Cannot compare. Choose the kit JSON file, up to 4 KiB.")}</p>}
      {row && <>
        <p>Archicad {row.version} · {row.build} · {row.created_at}</p>
        <label className="flex items-start gap-2"><input type="checkbox" className="mt-1" checked={scope}
          data-testid="archicad-native-scope" onChange={e=>confirmScope(e.target.checked)}/>
          <span>{tr("La copie couvre uniquement cette variante et tous ces niveaux",
            "The copy covers only this option and all these floors")} · {floors.map(f=>f.label).join(", ")}</span>
        </label>
      </>}
      {lines && <>
        <p>{tr("Une zone par contour SMK, escaliers et terrasses dessinées compris. Les passages libres ne comptent pas comme portes.",
          "One zone per SMK outline, including drawn stairs and terraces. Open passages are excluded from the door count.")}</p>
        <div className="overflow-x-auto"><table className="w-full text-right text-sm tabular-nums" data-testid="archicad-native-counts">
          <thead><tr><th className="text-left">{tr("Quantité","Quantity")}</th><th>SMK</th><th>Archicad</th><th>Δ</th></tr></thead>
          <tbody>{lines.map(({key,target,actual,delta})=><tr key={key}>
            <th scope="row" className="text-left font-normal">{key==="area_m2" ? "m²" : types[key][fr?0:1]}</th>
            <td>{number(target)}</td><td>{number(actual)}</td>
            <td>{delta>0?"+":""}{number(delta)}</td>
          </tr>)}</tbody>
        </table></div>
        {lines.some(r=>r.delta===null) && <p role="status" data-testid="archicad-partial">
          {tr("Surface non comparée. Nombre de zones différent ou relevé incomplet.",
            "Area not compared. Different zone count or incomplete measurements.")} {row.measured_zones}/{row.counts.Zone}
        </p>}
        <p style={{color:"var(--ink-muted)"}}>{tr("Les totaux ne vérifient ni la disposition ni la méthode de calcul des zones. Confirmez les écarts dans la maquette.",
          "Totals cannot verify the layout or how zone areas were calculated. Check differences in the model.")}</p>
      </>}
    </div>
  </details>;
}
