import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import api from "@/org/lib/api";
import { Issues } from "./ArchitectureStudy";
import BuildingView from "./BuildingView";
import StairSection from "./StairSection";
import { StairLink } from "./StairStudy";
import { hasSheetPair, sheetFile, useSheetStyle } from "./SheetStyle";
import StudioPlan, { formatArea } from "./StudioPlan";
import { GhostBtn, PrimaryBtn } from "./kit";
import { approvedReport, downloadLocal } from "./studyFiles";

const border = { borderColor:"var(--org-border)" };
const field = { ...border, color:"var(--ink)", background:"var(--surface)" };
const muted = { color:"var(--ink-muted)" };

// Editable programmes with no predefined geometry.
export function levelExample(count, fr) {
  const translate = (a,b) => fr ? a : b;
  const lower = translate(
    ["RDC :", "Entrée 5", "Séjour 27,4", "Cuisine ouverte 12", "Bureau 13,5", "Salle d’eau avec WC 6,7"],
    ["Ground floor:", "Entry 5", "Living room 27.4", "Open kitchen 12", "Office 13.5", "Bathroom with WC 6.7"]);
  const middle = translate(
    ["R+1 :", "Chambre parentale 14,5", "Chambre 2 : 14,5", "Chambre 3 : 13,5", "Bureau 9,7", "Salle de bain avec WC 6,7", "Dressing 5"],
    ["R+1:", "Master bedroom 14.5", "Bedroom 2: 14.5", "Bedroom 3: 13.5", "Office 9.7", "Bathroom with WC 6.7", "Dressing 5"]);
  const upper = translate(
    ["R+2 :", "Salon 25", "Bureau 14", "Chambre 4 : 13,5", "Salle d’eau avec WC 6,7", "Rangement 5"],
    ["R+2:", "Living room 25", "Office 14", "Bedroom 4: 13.5", "Bathroom with WC 6.7", "Storage 5"]);
  return [
    translate("Maison R+","House R+")+count,
    translate("Enveloppe extérieure 10,60 × 8,80 m","Outer dimensions 10.60 × 8.80 m"),
    translate("Murs extérieurs 20 cm. Cloisons 10 cm.","Outer walls 20 cm. Partitions 10 cm."),
    translate("Hauteur d’étage 3 m","Floor height 3 m"),
    ...[lower,middle,upper].slice(0,count+1).flatMap(([label,...rooms])=>[label,...rooms.map(r=>"- "+r+" m²")]),
    translate("Contraintes :","Constraints:"),
    translate("- Entrée au nord. Séjour au sud.","- Entry facing north. Living room facing south."),
    translate("- Chaque chambre a une fenêtre et un accès par le dégagement.",
      "- Every bedroom has a window and access via the corridor."),
  ].join("\n");
}

const validFloor = f=>typeof f?.label==="string" && Number.isFinite(f.elevation_mm) &&
  f.area>0 && f.usable_area>0 && f.usable_area<=f.area && f.cells?.length &&
  f.cells.every(c=>c.name && Number.isFinite(c.number) && c.area>0);

export function levelMatch(report, result) {
  // The browser never sends geometry. Ensure the server returned the exact
  // floor numbering, room areas and elevations that were approved.
  return result?.feasible===true && result.token===report.token && !result.issues?.some(i=>i.severity==="critical") &&
    result.floors?.length===report.floors.length && report.floors.every((checked,i)=>{
      const plan = result.floors[i];
      return plan?.kind==="architecture" && plan.level?.index===i && plan.level.label===checked.label &&
        plan.level.elevation_mm===checked.elevation_mm && plan.level.stairs &&
        plan.area===checked.area && plan.usable_area===checked.usable_area &&
        plan.geometry?.walls?.length && !plan.issues?.some(x=>x.severity==="critical") &&
        plan.cells?.length===checked.cells.length && checked.cells.every(c=>plan.cells.some(p=>
          p.number===c.number && p.name===c.name && p.area===c.area && p.requested===c.requested &&
          p.polygon?.length>=3 && p.label?.length===2));
    });
}

function Schedule({floors,fr}) {
  const tr = (a,b)=>fr?a:b;
  return <div className="space-y-2">
    <table data-testid="levels-summary" className="w-full table-fixed text-right text-xs sm:text-sm tabular-nums">
      <caption className="pb-2 text-left font-medium">{tr("Surfaces par niveau en m²","Areas by floor in m²")}</caption>
      <thead style={muted}><tr>
        <th className="text-left">{tr("Niveau","Level")}</th>
        <th>{tr("Altitude (mm)","Elevation (mm)")}</th>
        <th>{tr("Avec escalier","Including stairs")}</th>
        <th>{tr("Hors escalier","Excluding stairs")}</th>
      </tr></thead>
      <tbody>{floors.map(f=><tr key={f.label} className="border-t" style={border}>
        <th scope="row" className="py-2 text-left">{f.label}</th><td>{f.elevation_mm}</td>
        <td>{formatArea(f.area,fr)}</td><td>{formatArea(f.usable_area,fr)}</td>
      </tr>)}</tbody>
      <tfoot><tr className="border-t font-semibold" style={border}>
        <th className="pt-2 text-left">Total</th><td/>
        {["area","usable_area"].map(key=><td key={key}>{formatArea(floors.reduce((a,f)=>a+f[key],0),fr)}</td>)}
      </tr></tfoot>
    </table>
    <p className="text-xs" style={muted}>{tr(
      "La colonne avec escalier comprend la projection de la trémie aux étages.",
      "The column including stairs counts the projected stair opening on upper floors.")}</p>
    {floors.map(f=><details className="rounded-lg border p-2" style={border} key={f.label}>
      <summary className="cursor-pointer font-medium">{f.label} · {tr("Détail par espace","Room schedule")}</summary>
      <table className="mt-2 w-full text-right text-xs tabular-nums">
        <thead style={muted}><tr><th className="text-left">{tr("Espace","Room")}</th>
          <th>{tr("Demandé","Requested")}</th><th>{tr("Proposé","Proposed")}</th></tr></thead>
        <tbody>{f.cells.map(c=><tr key={c.number} className="border-t" style={border}>
          <th scope="row" className="max-w-[10rem] break-words py-1.5 text-left font-normal">{c.name}</th>
          <td>{!c.automatic && c.requested!=null ? formatArea(c.requested,fr) : "—"}</td><td>{formatArea(c.area,fr)}</td>
        </tr>)}</tbody>
      </table>
      {f.cells.some(c=>c.automatic) && <p className="text-xs" style={muted}>
        {tr("— · surface calculée automatiquement.","— · automatically sized.")}
      </p>}
    </details>)}
  </div>;
}

export default function LevelStudy({path,lang,run,busy,onDisplay,text,write,snapshot,saved,openStairs}) {
  const fr = lang==="fr";
  const tr = (a,b)=>fr?a:b;
  const [values,change]=useState({});
  const [key,restored]=useState(null);
  const [stored,note]=useState(false);
  const [compact,preferCompact]=useState(false);
  const [report,review] = useState(null);
  const [approved,accept] = useState(false);
  const [result,display] = useState(null);
  const [index,select] = useState(0);
  const [error,warn] = useState("");
  const currentLang = useRef(lang);
  useEffect(()=>{
    currentLang.current=lang; review(null); accept(false); display(null); select(0); warn("");
    change({});restored(null);note(false);
  },[lang,text]);
  useEffect(()=>{
    if (!snapshot) return;
    const {key,study,plan}=snapshot;
    preferCompact(!!study.compact); restored(key); note(false); review(null); accept(false); warn(""); select(0);
    change(study.section||{}); display(plan);
  },[snapshot]);
  const floor = result?.floors?.[index];
  const sheet = useSheetStyle(floor,"levels",busy);
  const dossier = !!floor && result.floors.every(hasSheetPair);
  useEffect(()=>onDisplay(floor || null),[onDisplay,floor]);
  const ready = approvedReport(report) && [2,3].includes(report.floors?.length) && report.floors.every(validFloor);
  const payload = {text:text.trim(), lang, ...(compact ? {compact:true} : {})};
  const confirmed = {...payload, confirmed:true, token:report?.token};
  const stairs = floor?.level?.stairs;
  function clear() {
    review(null); accept(false); display(null); select(0); warn(""); restored(null); note(false); change({});
  }
  function example(n) {
    if (text.trim() && !window.confirm(tr("Remplacer ce programme par l’exemple ?","Replace this brief with the example?"))) return;
    clear(); write(levelExample(n,fr));
  }
  function submit(action) {
    if (busy || !payload.text || (action==="preview" && (!ready || !approved))) return;
    run(async()=>{
      if (action==="review") clear();
      try {
        const {data} = await api.post(path+"/levels/"+action,action==="review"?payload:confirmed);
        if (currentLang.current!==lang) return;
        if (action==="review") review(data);
        else if (levelMatch(report,data)) display(data);
        else {
          clear();
          warn(tr("Les plans diffèrent du programme vérifié. Relancez le contrôle.",
            "The plans differ from the reviewed programme. Run the check again."));
        }
      } catch (e) {
        if (currentLang.current===lang && [409,422].includes(e.response?.status)) clear();
        throw e;
      }
    });
  }
  function download(fmt,all=false) {
    if (busy || !floor || (!ready && !key) || !approved || (all && !dossier)) return;
    const {endpoint,extension}=sheetFile(fmt,all ? "both" : sheet.selected);
    const name = all || fmt==="ifc" ? "NIVEAUX" : "NIVEAU-"+index;
    run(async()=>{
      const {data}=await api.post(path+"/levels/"+(key?"history/"+key+"/":"")+"export/"+endpoint,
        key?{lang,confirmed:true,index}:{...confirmed,index},{responseType:"blob"});
      downloadLocal(data,"SMK-"+name+extension);
    });
  }
  return <section className="min-w-0 space-y-3" data-testid="levels-editor">
    <p style={muted}>{tr("Décrivez une maison R+1 ou R+2. Précisez l’enveloppe, les épaisseurs, la hauteur d’étage et les surfaces pièce par pièce sous chaque niveau.",
      "Describe a two- or three-storey house. Include the envelope, thicknesses, floor height and each room area under its floor heading.")}</p>
    <div className="flex flex-wrap gap-2">
      {[1,2].map(n=><GhostBtn key={n} testId={"levels-example-"+n} onClick={()=>example(n)}>
        {tr("Exemple R+","Example R+")}{n}
      </GhostBtn>)}
    </div>
    <label className="flex min-w-0 items-start gap-2 text-sm">
      <input className="mt-1" type="checkbox" data-testid="levels-compact" disabled={busy}
        checked={compact} onChange={e=>{clear();preferCompact(e.target.checked);}}/>
      {tr("Réduire les dégagements en conservant les surfaces demandées à ±5 % et le passage libre.",
        "Prioritise compact halls while keeping requested areas within ±5% and maintaining clear passage.")}
    </label>
    <label className="block space-y-1">
      <span>{tr("Programme par niveau","Room schedule by level")}</span>
      <textarea rows={8} maxLength={4000} className="block w-full rounded-lg border p-3 text-sm" style={field}
        data-testid="levels-text" value={text} onChange={e=>{clear();write(e.target.value);}}
        placeholder={tr("Maison R+1…","House R+1…")}/>
    </label>
    <PrimaryBtn testId="levels-review" disabled={busy || !payload.text} onClick={()=>submit("review")}>
      {tr("Vérifier tous les niveaux","Check all levels")}</PrimaryBtn>
    {error && <p role="alert" style={{color:"var(--danger)"}}>{error}</p>}
    {report && <div data-testid="levels-report" className="space-y-3">
      <Issues items={report.issues} fr={fr}/>
      {!!report.checks?.length && <ul className="ml-4 list-disc break-words text-xs" style={muted}>
        {report.checks.map((s,i)=><li key={i}>{s}</li>)}
      </ul>}
      {ready ? <>
        <Schedule floors={report.floors} fr={fr}/>
        <label className="flex items-start gap-2">
          <input type="checkbox" data-testid="levels-confirm" className="mt-1" checked={approved}
            onChange={e=>{accept(e.target.checked);display(null);select(0);}}/>
          {tr("Je valide les niveaux, les surfaces proposées et les hypothèses pour tracer l’esquisse.",
            "I approve the levels, proposed areas and assumptions for the sketch.")}
        </label>
        {!result && <PrimaryBtn testId="levels-preview" disabled={!approved || busy} onClick={()=>submit("preview")}>
          {tr("Tracer tous les niveaux","Draw all levels")}</PrimaryBtn>}
      </> : !report.issues?.length && <p role="alert">{tr("Aucun plan vérifiable. Précisez le programme.",
        "No verifiable floor plan. Clarify the brief.")}</p>}
    </div>}
    {floor && key && <label className="flex items-start gap-2">
      <input type="checkbox" data-testid="levels-reprint" checked={approved} onChange={e=>accept(e.target.checked)}/>
      {tr("J’autorise l’export de cette version enregistrée. Vérifier le programme pour créer une nouvelle version.",
          "Allow export of this saved version. Check the brief to create another version.")}
    </label>}
    {floor && (key || (ready && approved)) && <>
      <div className="flex flex-wrap gap-2">
        {result.floors.map(({level},i)=><button key={level.index} type="button" data-testid={"levels-floor-"+i}
          className="rounded-lg border px-3 py-2 font-medium" style={index===i ? {color:"var(--org-accent)",borderColor:"var(--org-accent)"}:border}
          aria-pressed={index===i} onClick={()=>select(i)}>{level.label} · {level.elevation_mm} mm</button>)}
      </div>
      <StudioPlan plan={floor} fr={fr} key={index} prefix="levels-" sheet={sheet}/>
      {dossier && <div className="flex flex-wrap items-center gap-2">
        <PrimaryBtn testId="levels-pdf-both" disabled={!approved || busy} onClick={()=>download("pdf",true)}>
          <Download size={15} aria-hidden="true"/>{tr("PDF · Tous les niveaux","PDF · All floors")}
        </PrimaryBtn>
        <span className="text-xs" style={muted}>{tr("Présentation et technique","Presentation and technical")}
          {" · "}{result.floors.length*2} {tr("planches A3","A3 sheets")}</span>
      </div>}
      <div className="flex flex-wrap items-center gap-2">
        {["pdf","dxf","png","ifc"].map(fmt=><GhostBtn key={fmt} testId={"levels-"+fmt} disabled={!approved || busy} onClick={()=>download(fmt)}>
          <Download size={14}/>{fmt.toUpperCase()} · {fmt==="ifc" ? tr("tous les niveaux","all floors") : floor.level.label}
        </GhostBtn>)}
      </div>
      {stairs.run_mm>0 && <StairSection key={key||result.token} {...{fr,values}} floors={result.floors} change={next=>{change(next);note(false);}}/>}
      <StairLink {...{openStairs,fr,floor}} section={values}/>
      {result.scene && <BuildingView scene={result.scene} fr={fr} prefix="levels-"/>}
      <p className="text-xs" data-testid="levels-stair">{tr("Escalier","Staircase")} · {stairs.risers} {tr(
        "hauteurs","risers")} · {tr("hauteur de marche","rise")} {stairs.rise_mm} mm · {tr("giron","going")} {stairs.going_mm} mm · {tr(
        "largeur de volée","flight width")} {stairs.flight_width_mm} mm</p>
      <div className="flex flex-wrap items-center gap-2">
        <PrimaryBtn testId="levels-save" disabled={!approved || busy || stored} onClick={()=>run(async()=>{
          await api.post(path+"/levels/"+(key?"history/"+key+"/save":"save"),key?{section:values,confirmed:true}:{...confirmed,section:values});
          note(true);await saved();
        })}>{stored?tr("Étude enregistrée","Study saved"):tr("Enregistrer les niveaux et la coupe","Save storeys and section")}</PrimaryBtn>
      </div>
      <p className="text-xs" style={muted}>{tr(
        "Enregistrez les niveaux avant de quitter. L’IFC est une maquette d’étude. Les escaliers, trémies, réseaux et structures nécessitent une étude technique.",
        "Save the storeys before leaving. The IFC is a concept model. Stairs, floor openings, services and structure require technical review.")}</p>
    </>}
  </section>;
}
