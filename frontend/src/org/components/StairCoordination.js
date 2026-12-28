import { useRef, useState } from "react";
import { Download, Paperclip } from "lucide-react";
import api from "@/org/lib/api";
import { GhostBtn, PrimaryBtn } from "./kit";
import { downloadLocal } from "./studyFiles";

const border = { borderColor:"var(--org-border)" };
const muted = { color:"var(--ink-muted)" };
const warning = { color:"var(--danger)" };
const timeout = 180000;

export function canCoordinate(preview) {
  const floors=preview?.floors;
  return [4,5].includes(floors?.length) && floors[0]?.section?.court_open && floors[0].stairs?.up;
}

// A later server version or an unsupported programme may return an ordinary
// review instead of an L. Never present those floors as a replacement.
export function matchesProposal(report, original) {
  const options=report?.choices;
  return report?.ready===true && !!report.token && !report.question && Array.isArray(options) &&
    options.length>0 && report.alternatives===options.length &&
    !report.regulation?.checks?.some(c=>c.blocking) && !report.rules?.some(r=>r.status==="blocked") &&
    options.every(o=>o.coordination?.kind==="l" && o.floors?.length===original.length &&
      o.floors.every((f,i)=>f.label===original[i].label && f.rooms?.length>0));
}

export function StairComparison({ original, choice, tr, fr }) {
  const c=choice.coordination;
  const stair=original.preview.floors[0].stairs;
  const box=stair.box;
  const number=v=>Number.isFinite(v) ? v.toLocaleString(fr?"fr-FR":"en-GB",{maximumFractionDigits:1}) : "—";
  const size=(x,y)=>number(x)+" × "+number(y);
  const surface=n=>Number.isFinite(n) ?
    n.toLocaleString(fr?"fr-FR":"en-GB",{minimumFractionDigits:2,maximumFractionDigits:2})+" m²" : "—";
  const before=original.report.choices[original.index];
  return <div className="space-y-2 rounded-lg border p-3 text-sm" style={border} data-testid="guide-stair-comparison">
    <h3 className="font-medium">{tr("Escalier en L sur tous les niveaux","L stair across all levels")} · {choice.label}</h3>
    <div className="grid gap-2 text-xs sm:grid-cols-2">
      <div>
        <span style={muted}>{tr("Cage en U initiale","Original U bay")} · {before.label}</span>
        {box?.length===4 && <p className="font-semibold">{size(box[2]-box[0],box[3]-box[1])} mm</p>}
      </div>
      <div>
        <span style={muted}>{tr("Emprise proposée en L","Proposed L footprint")}</span>
        <p className="font-semibold">{size(c.width_mm,c.depth_mm)} mm</p>
      </div>
    </div>
    {before.measures && choice.measures && <p>{tr("Séjour","Living room")} {surface(before.measures.salon_m2)} → {surface(choice.measures.salon_m2)} · {tr("Chambres","Bedrooms")} {before.measures.rooms} → {choice.measures.rooms}</p>}
    <p>{number(c.flights)} {tr("volées au total","flights overall")} · {tr("Largeur de volée","Flight width")} {number(c.flight_width_mm)} mm · {tr("Palier","Landing")} {number(c.landing_mm)} mm</p>
    <p>{tr("Giron","Going")} {number(c.going_mm)} mm · {tr("Dalle","Slab")} {number(c.slab_mm)} mm · {tr("Échappée","Headroom")} {number(c.clearance_mm)} mm</p>
    <details>
      <summary className="cursor-pointer">{tr("Hauteurs par montée","Rises by storey")}</summary>
      {choice.floors.map((f,i)=>i<choice.floors.length-1 && <p key={i}>
        {f.label} → {choice.floors[i+1].label} · {number(f.section?.risers ?? c.risers)} × {number(f.section?.rise_mm ?? c.rise_mm)} mm
      </p>)}
    </details>
    {!!original.beams.length && <details data-testid="guide-beam-checked">
      <summary className="cursor-pointer">{tr("Poutres saisies","Beams entered")} · {original.beams.length}</summary>
      {original.beams.map((row,i)=><p key={i}>{choice.floors[Number(row.level)]?.label} · X {row.x} – {row.right} · Y {row.y} – {row.top} · {row.drop} mm</p>)}
    </details>}
    <p className="text-xs" style={muted}>{c.warning} {tr("Vérifier les appuis et les poutres non renseignées.",
      "Beam positions not entered and structural supports still require review.")}</p>
  </div>;
}

export function BuildingExchange({ endpoint, approval, levels, perform, busy, fr, tr, dual }) {
  const picker=useRef(null);
  const [file,select]=useState(null);
  const [result,show]=useState(null);
  const [error,fail]=useState("");
  function choose(next) {
    show(null); select(null); fail("");
    if (!next) return;
    if (!/\.zip$/i.test(next.name) || !next.size || next.size>4*1024*1024) {
      fail(tr("Choisissez un ZIP non vide de 4 Mio maximum.","Select a non-empty ZIP up to 4 MiB."));
      return;
    }
    select(next);
  }
  function download() {
    perform(tr("Préparation du dossier…","Preparing all levels…"),async ()=>{
      const {data}=await api.post(endpoint+"building/export",approval(),{timeout,responseType:"blob"});
      if (!data?.size || !["application/zip","application/octet-stream"].includes(data.type)) {
        throw new Error("Invalid package");
      }
      downloadLocal(data,"SMK-L-V"+(approval().index+1)+(dual ? "-A3" : "")+".zip");
    });
  }
  function check() {
    if (!file || busy) return;
    show(null); fail("");
    perform(tr("Comparaison des DXF…","Comparing DXF files…"),async ()=>{
      const form=new FormData();
      form.append("choice",JSON.stringify(approval()));
      form.append("file",file);
      const {data}=await api.post(endpoint+"building/check",form,{timeout});
      if (typeof data?.ok!=="boolean" || !Array.isArray(data.levels) || !Array.isArray(data.issues) ||
        (data.ok && (data.levels.length!==levels.length || data.issues.length>0 ||
          data.levels.some((l,i)=>!l?.ok || l.issues?.length || l.label!==levels[i].label)))) {
        throw new Error("Incomplete return report");
      }
      show(data);
    });
  }
  return <div className="space-y-3 rounded-lg border p-3" style={border} data-testid="guide-building">
    <h3 className="font-medium">{tr("Tous les niveaux","All floors")} · {levels.length}</h3>
    {dual && <p data-testid="building-dual" className="text-sm">{tr(
      "Deux planches par niveau, présentation et technique, plus la coupe de l’escalier.",
      "Presentation and technical sheets for each floor, plus the stair section.")}</p>}
    <p className="text-xs" style={muted}>{tr("Les dessins utilisent la même origine. Vérifiez le fichier IFC d’étude dans votre logiciel.",
      "The drawings share an origin. Review the study IFC in your software.")}</p>
    <PrimaryBtn testId="building-export" onClick={download} disabled={busy}>
      <Download size={15}/>{tr("Télécharger le dossier ZIP","Download ZIP")} · PDF, DXF, IFC
    </PrimaryBtn>
    <details data-testid="building-return">
      <summary className="cursor-pointer font-medium">{tr("Comparer un retour DXF complet","Compare a returned DXF set")}</summary>
      {dual && <p className="mt-2 text-xs font-medium">{tr(
        "Utilisez uniquement les DXF techniques à la racine du ZIP. Excluez le dossier Presentation.",
        "Use only the technical DXFs at the top level of the ZIP. Exclude the Presentation folder.")}</p>}
      <p className="my-2 text-xs">{tr(
        "Réexportez chaque niveau en millimètres avec son nom de fichier d’origine, puis regroupez uniquement les DXF dans un ZIP de 4 Mio maximum.",
        "Re-export each floor in millimetres with its original filename, then zip the DXFs only, up to 4 MiB.")}</p>
      <p className="mb-2 text-xs" style={muted}>{tr(
        "Le bouton Comparer envoie ce ZIP au serveur du studio. Utilisez un dossier de test sans données client. Le contrôle ne lance pas Archicad.",
        "Compare sends this ZIP to the studio server. Use test data only, without client details. This check does not launch Archicad.")}</p>
      <input ref={picker} type="file" hidden accept=".zip,application/zip" data-testid="building-file" onChange={e=>{
        choose(e.target.files?.[0]);e.target.value="";
      }}/>
      <div className="flex flex-wrap items-center gap-2">
        <GhostBtn testId="building-choose" onClick={()=>picker.current?.click()} disabled={busy}>
          <Paperclip size={14}/>{tr("Choisir le ZIP","Select ZIP")}
        </GhostBtn>
        {file && <span className="min-w-0 break-all text-xs">{file.name}</span>}
        <PrimaryBtn testId="building-check" onClick={check} disabled={!file || busy}>{tr("Comparer","Compare")}</PrimaryBtn>
      </div>
      {error && <p role="alert" className="mt-2" style={warning}>{error}</p>}
      {result && <div data-testid="building-report" className="mt-2 space-y-1 text-xs" role="status">
        <strong style={result.ok ? undefined : warning}>{result.ok ? tr("Tracés concordants sur les éléments contrôlés","Checked geometry matches") :
          tr("Écart ou contrôle incomplet","Mismatch or incomplete check")}</strong>
        {result.issues.map((issue,j)=><p key={j}>{issue}</p>)}
        {result.levels.map((row,i)=><div key={i} className="border-t pt-1" style={border}>
          <p><b>{row.label}</b> · {row.ok ? tr("Concordant","Matches") : tr("À revoir","Review")}
            {Number.isFinite(row.elevation_mm) && " · "+(row.elevation_mm/1000).toLocaleString(fr?"fr-FR":"en-GB")+" m"}</p>
          <p className="break-all">{row.file}</p>
          {row.issues?.map((issue,j)=><p key={j}>{issue}</p>)}
        </div>)}
      </div>}
    </details>
  </div>;
}

const beamFields=[
  ["x","X gauche","Left X"],["right","X droite","Right X"],
  ["y","Y rue","Street Y"],["top","Y fond","Rear Y"],["drop","Hauteur totale","Total depth"],
];

// Keep the user's draft strings separate from the strict integer millimetres
// carried in the signed request. Blank fields never become zero by coercion.
export function beamMeasurements(rows) {
  const beams=[];
  for (const row of rows) {
    const measurement={level:Number(row.level)};
    for (const [field] of beamFields) {
      const value=row[field].trim();
      if (!/^\d{1,5}$/.test(value)) return null;
      measurement[field]=Number(value);
    }
    const {x,y,right,top,drop}=measurement;
    if (right<=x || top<=y || drop<180 || drop>1500) return null;
    beams.push(measurement);
  }
  return beams;
}

export function BeamEditor({levels,rows,update,tr,fr}) {
  const field="block w-full min-w-0 rounded-lg border px-2 py-1.5 text-sm";
  const style={...border,color:"var(--ink)",backgroundColor:"var(--surface)"};
  function edit(i,name,value) {
    update(rows.map((row,j)=>i===j ? {...row,[name]:value} : row));
  }
  return <details className="rounded-lg border p-3 text-xs" style={border} data-testid="guide-beams">
    <summary className="cursor-pointer text-sm font-medium">
      {tr("Poutres relevées pour le L","Surveyed beams for the L stair")} · {rows.length || tr("Facultatif","Optional")}
    </summary>
    <p className="my-2">{tr(
      "Mesurez en mm depuis l’angle gauche du terrain côté rue. X croît vers la droite, Y vers le fond. Indiquez les quatre limites de chaque poutre et sa hauteur depuis le sol fini de l’étage supérieur, dalle de 180 mm comprise.",
      "Use mm from the left street corner of the plot. X increases to the right and Y towards the rear. Enter the four edges of each beam and the depth from the upper finished floor, including the 180 mm slab.")}</p>
    <p style={muted}>{tr(
      "Sans relevé, les poutres restent inconnues. Vérifiez la structure, les appuis et les poutres non saisies avec le bureau d’études.",
      "Without a survey, beam positions are unknown. Check the structure, supports and unlisted beams with an engineer.")}</p>
    {rows.map((row,i)=><fieldset className="my-3 min-w-0 border-t pt-2" style={border} key={i}>
      <legend>{tr("Poutre ","Beam ")}{i+1}</legend>
      <div className="mb-2 grid grid-cols-2 gap-2 lg:grid-cols-6">
        <label className="min-w-0">{tr("Dalle haute","Upper slab")}
          <select className={field} style={style} data-testid={"beam-"+i+"-level"}
            value={row.level} onChange={e=>edit(i,"level",e.target.value)}>
            {levels.slice(1).map((floor,j)=><option key={j} value={j+1}>{floor.label}</option>)}
          </select>
        </label>
        {beamFields.map(([k,f,e])=><label key={k} className="min-w-0">{fr?f:e}
          <input type="text" inputMode="numeric" maxLength={5} className={field} style={style}
            value={row[k]} data-testid={"beam-"+i+"-"+k} onChange={ev=>edit(i,k,ev.target.value)}/>
        </label>)}
      </div>
      <button type="button" className="underline underline-offset-4" data-testid={"beam-"+i+"-remove"}
        onClick={()=>update(rows.filter((_,j)=>j!==i))}>{tr("Retirer la poutre","Remove beam")}</button>
    </fieldset>)}
    <div className="mt-3">
      <GhostBtn testId="beam-add" disabled={rows.length>=16}
        onClick={()=>update([...rows,{level:"1",x:"",right:"",y:"",top:"",drop:""}])}>
        {tr("Ajouter une poutre","Add a beam")} · {rows.length}/16
      </GhostBtn>
    </div>
    {!beamMeasurements(rows) && <p className="mt-2" style={warning} data-testid="beam-invalid">{tr(
      "Complétez les cotes entières de chaque poutre. X droite doit dépasser X gauche, Y fond doit dépasser Y rue et la hauteur doit être comprise entre 180 et 1 500 mm.",
      "Enter whole millimetres for all dimensions. Right X must exceed left X, rear Y must exceed street Y and depth must be 180 to 1,500 mm.")}</p>}
  </details>;
}
