import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import api from "@/org/lib/api";
import { Issues } from "./ArchitectureStudy";
import { formatArea } from "./StudioPlan";
import { GhostBtn, PrimaryBtn } from "./kit";
import { approvedReport, downloadLocal } from "./studyFiles";

const border = {borderColor:"var(--org-border)"};
const muted = {color:"var(--ink-muted)"};
const field = {...border, background:"var(--surface)", color:"var(--ink)"};
const input = "min-w-0 w-full rounded-lg border px-2 py-2 text-sm";
const maxBytes = 2 * 1024 * 1024;
const points = path => path.map(([x,y])=>x+","+y).join(" ");
const names = {
  walls:["Murs","Walls"], partitions:["Cloisons","Partitions"], doors:["Portes","Doors"],
  windows:["Fenêtres","Windows"], surfaces:["Surfaces","Areas"], labels:["Textes","Text"],
  fixtures:["Équipements","Fixtures"], dimensions:["Cotes","Dimensions"], other:["Autre","Other"],
};

function encode(file) {
  return new Promise((resolve,reject)=>{
    const reader = new FileReader();
    reader.onerror = reader.onabort = ()=>reject(new Error("Cannot read drawing"));
    reader.onload = ()=>resolve(reader.result.split(",")[1]);
    reader.readAsDataURL(file);
  });
}

// Only send room identifiers and bounded edit instructions. Geometry and the
// original room measurements are derived afresh from the file on each check.
export function cadEdits(cells, draft) {
  const locked_rooms = [], changes = [], invalid = [];
  for (const c of cells) {
    const number = c.number;
    const item = draft[number] || {};
    if (item.locked) {
      locked_rooms.push(number);
      continue;
    }
    const change = {number};
    if (item.name != null && item.name.trim()!==c.name) {
      change.name = item.name.trim();
      if (!change.name || change.name.length>64) invalid.push(number);
    }
    const value = item.offset?.trim();
    if (value || item.edge) {
      const n = Number(value);
      if (!(c.edges || []).includes(item.edge) || !["east","north"].includes(item.edge)
        || !/^[+-]?\d+$/.test(value || "") || !Number.isSafeInteger(n) || !n || Math.abs(n)>3000) invalid.push(number);
      else {change.edge=item.edge;change.offset_mm=n;}
    }
    if (Object.keys(change).length>1) changes.push(change);
  }
  return {locked_rooms,changes,invalid};
}

function CadDrawing({report,fr,active}) {
  // The bounds are in world coordinates. Negative and off-origin DXF
  // coordinates require mirroring around the true vertical centre of the file.
  const [x,y,right,top] = report.bounds;
  const width = right-x, height = top-y, u = Math.max(width,height,1)/42;
  const layers = [
    ["fixtures","#8E795F",1],["walls","#403432",2],["partitions","#786553",1.5],["doors","#451119",1.2],["windows","#226862",1.2],
  ];
  return <svg data-testid="cad-svg" role="img" aria-label={fr ? "Lecture des contours DXF" : "DXF contour view"}
    className="w-full max-h-[32rem] rounded-lg bg-[#FDFBF7]"
    viewBox={[x-u*2,y-u*2,width+u*4,height+u*4].join(" ")}>
    <g transform={"translate(0 "+(top+y)+") scale(1 -1)"}>
      {report.cells.map(c=><polygon key={c.number} points={points(c.polygon)}
        fill={active===c.number?"#ECD7B4":"#F5EBDF"} stroke="#946234" strokeWidth="1"
        vectorEffect="non-scaling-stroke">
        <title>{c.name} · {formatArea(c.area,fr)} m²</title>
      </polygon>)}
      {layers.map(([key,color,weight])=><g key={key} data-layer={key} fill="none" stroke={color}
        strokeLinejoin="round" strokeWidth={weight}>
        {report.geometry?.[key]?.map((path,i)=><polyline key={i} points={points(path)} vectorEffect="non-scaling-stroke"/>)}
      </g>)}
    </g>
    {report.cells.filter(c=>c.label?.length===2).map(c=><g key={c.number}
      transform={"translate("+c.label[0]+" "+(top+y-c.label[1])+")"}>
      <circle r={u} fill={active===c.number?"#946234":"#451119"}/>
      <text dominantBaseline="middle" fill="white" textAnchor="middle" fontSize={u}>{c.number}</text>
    </g>)}
  </svg>;
}

function Summary({report, fr, active}) {
  const tr = (a,b)=>fr?a:b;
  const symbols = report.geometry || {};
  const paths = ["walls","partitions","doors","windows","fixtures"];
  return <section className="min-w-0 space-y-2" data-testid="cad-result">
    <p>{tr("Unité déclarée","Declared unit")} · {report.units} · {report.cells.length} {tr("espaces","spaces")}</p>
    <details className="min-w-0 rounded-lg border p-2" style={border}>
      <summary className="cursor-pointer font-medium" data-testid="cad-layers">{tr("Calques","Layers")} ({report.layers?.length || 0})</summary>
      <ul className="mt-2 space-y-1 text-xs">
        {report.layers?.map((layer,i)=><li key={i} className="flex min-w-0 justify-between gap-1 border-t py-1" style={border}>
          <span className="min-w-0 break-all">{layer.name}</span>
          <span className="shrink-0">{(names[layer.kind] || names.other)[fr?0:1]} · {layer.count}</span>
        </li>)}
      </ul>
    </details>
    <div className="flex flex-wrap gap-3 text-xs" style={muted}>
      {paths.map(k=><span key={k}>{names[k][fr?0:1]} · {symbols[k]?.length || 0} {tr("tracés","paths")}</span>)}
    </div>
    <CadDrawing {...{report,fr,active}}/>
    <p className="text-xs" style={muted}>{tr(
      "Lecture DXF des contours reconnus, hors exécution. Des lignes isolées ne suffisent pas à reconstituer les murs.",
      "Preview of recognised DXF contours. Isolated lines do not reconstruct walls. Not for construction.")}</p>
    {!!report.cells.length && <table className="w-full text-right text-xs sm:text-sm tabular-nums" data-testid="cad-areas">
      <thead style={muted}><tr><th className="text-left">{tr("Espace","Room")}</th>
        <th>{tr("Original","Original")} · m²</th><th>{tr("Affiché","Shown")} · m²</th></tr></thead>
      <tbody>{report.cells.map(c=><tr key={c.number} className="border-t" style={border}>
        <th className="max-w-[10rem] break-words py-1.5 text-left font-normal">{c.number} · {c.name}</th>
        <td>{formatArea(c.original_area??c.area,fr)}</td><td>{formatArea(c.area,fr)}</td>
      </tr>)}</tbody>
      <tfoot><tr className="border-t font-semibold" style={border}>
        <th className="pt-1 text-left">Total</th>
        <td>{formatArea(report.cells.reduce((s,c)=>s+(c.original_area??c.area),0),fr)}</td>
        <td>{formatArea(report.cells.reduce((s,c)=>s+c.area,0),fr)}</td>
      </tr></tfoot>
    </table>}
  </section>;
}

function CadRow({cell,fr,item,change,focus,invalid}) {
  const number = cell.number;
  const tr = (a,b)=>fr?a:b;
  const edges = (cell.edges||[]).filter(edge=>["east","north"].includes(edge));
  const dirty = !!item && Object.keys(item).length>0;
  const edited = (item?.name!=null && item.name!==cell.name) || item?.edge || item?.offset;
  return <div className="min-w-0 space-y-2 rounded-lg border p-3" style={border}
    onFocus={focus} onMouseEnter={focus}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <strong className="min-w-0 break-all">{number} · {cell.name}</strong>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2">
          <input type="checkbox" data-testid={"cad-lock-"+number} checked={!!item?.locked}
            disabled={!!edited} onChange={e=>change({locked:e.target.checked})}/>
          {tr("Verrouiller","Lock")}
        </label>
        {dirty && <button type="button" className="underline" data-testid={"cad-reset-"+number}
          onClick={()=>change({})}>{tr("Rétablir","Reset")}</button>}
      </div>
    </div>
    {!item?.locked && <div className="grid min-w-0 gap-2 sm:grid-cols-2">
      <label className="min-w-0 sm:col-span-2">{tr("Libellé","Room name")}
        <input value={item?.name??cell.name} maxLength={64} data-testid={"cad-name-"+number} className={input}
          style={field} onChange={e=>change({...item,name:e.target.value})}/>
      </label>
      {edges.length>0 && <>
        <label className="min-w-0">{tr("Bord à déplacer","Edge to move")}
          <select data-testid={"cad-edge-"+number} className={input} style={field} value={item?.edge || ""}
            onChange={e=>change({...item,edge:e.target.value,offset:e.target.value?item?.offset:""})}>
            <option value="">{tr("Aucun","None")}</option>
            {edges.map(edge=><option key={edge} value={edge}>{edge==="east" ?
              tr("Droite · +X","Right · +X") : tr("Haut · +Y","Top · +Y")}</option>)}
          </select>
        </label>
        <label className="min-w-0">{tr("Décalage signé (mm)","Signed offset (mm)")}
          <input className={input} style={field} value={item?.offset || ""} disabled={!item?.edge}
            placeholder="+100" data-testid={"cad-offset-"+number} maxLength={8}
            onChange={e=>change({...item,offset:e.target.value})}/>
        </label>
      </>}
      {invalid && <p role="alert" className="sm:col-span-2" style={{color:"var(--danger)"}}>{tr(
        "Indiquez un libellé et, pour déplacer un bord, un entier non nul entre −3 000 et +3 000 mm.",
        "Enter a name and, to move an edge, a non-zero whole number between −3,000 and +3,000 mm.")}</p>}
    </div>}
  </div>;
}

export default function CadStudy({path,lang,run,busy,snapshot,saved}) {
  const fr = lang==="fr";
  const tr = (a,b)=>fr?a:b;
  const [dimension,recote]=useState(false);
  const [stored,note]=useState(false);
  const [past,remember]=useState([]);
  const [future,redo]=useState([]);
  const [file,choose] = useState(null);
  const [original,source] = useState(null);
  const [report,review] = useState(null);
  const [draft,edit] = useState({});
  const [before,compare] = useState(false);
  const [approved,accept] = useState(false);
  const [active,focus] = useState(null);
  const [error,warn] = useState("");
  const currentLang = useRef(lang);
  useEffect(()=>{
    currentLang.current=lang; review(null); accept(false); compare(false); warn("");
  },[lang]);
  useEffect(()=>{
    if (!snapshot) return;
    const {drawing,study}=snapshot;
    const bytes=Uint8Array.from(atob(drawing),char=>char.charCodeAt(0));
    recote(false);
    choose(new File([bytes],"SMK-COPIE-mm.dxf",{type:"application/dxf"}));
    warn(""); accept(false); compare(false); review(null); note(false); remember([]); redo([]); focus(null);
    edit(Object.fromEntries(study.locked_rooms.map(n=>[n,{locked:true}])));
    source(snapshot.plan);
  },[snapshot]);
  const {locked_rooms,changes,invalid} = cadEdits(original?.cells || [],draft);
  const ready = approvedReport(report) && !!original && report.source_id===original.source_id && !invalid.length;
  const shown = before || !ready ? original : report;
  const confirmation = tr("Remplacer ce DXF et ses modifications en cours ?","Replace this DXF and its pending edits?");
  function clear() {
    warn(""); accept(false); compare(false); review(null); note(false);
  }
  function changeFile(next) {
    clear(); recote(false); remember([]); redo([]); source(null); edit({}); focus(null); choose(next);
  }
  function selectFile(e) {
    const next = e.target.files?.[0];
    e.target.value="";
    if (!next || (file && !window.confirm(confirmation))) return;
    if (!/\.dxf$/i.test(next.name) || !next.size || next.size>maxBytes) {
      warn(tr("Choisissez un DXF de 2 Mio maximum.","Select a DXF up to 2 MiB."));
      return;
    }
    changeFile(next);
  }
  function example() {
    if (busy || (file && !window.confirm(confirmation))) return;
    run(async()=>{
      const {data}=await api.get(path+"/cad/example",{...(fr?{}:{params:{lang}}),responseType:"blob"});
      if (!data?.size || data.size>maxBytes) throw new Error("Invalid sample");
      changeFile(data);
    });
  }
  function submit(exporting) {
    if (busy || !file || invalid.length || (exporting && (!approved || !ready || before))) return;
    run(async()=>{
      if (!exporting) clear();
      const request = {lang, file_b64:await encode(file), changes, locked_rooms};
      if (dimension && changes.some(c=>c.edge)) request.dimension_rooms=true;
      try {
        if (exporting) {
          if (exporting==="save") {
            await api.post(path+"/cad/save",{...request,token:report.token,confirmed:true});
            note(true); await saved(); return;
          }
          const {data} = await api.post(path+"/cad/export",{...request,token:report.token,confirmed:true},{responseType:"blob"});
          downloadLocal(data,"SMK-COPIE-mm.dxf");
          return;
        }
        const {data} = await api.post(path+"/cad/review",request);
        if (currentLang.current!==lang) return;
        if (data.feasible && (!data.source_id || !data.cells?.length || data.bounds?.length!==4 ||
          (original && (data.source_id!==original.source_id || data.cells.length!==original.cells.length ||
            !data.cells.every(c=>original.cells.some(s=>s.number===c.number && (s.name===c.original_name ||
              (c.original_name==null && s.name===c.name)) && (!locked_rooms.includes(c.number) ||
              (c.name===s.name && c.area===s.area)))))))) {
          warn(tr("Les contours ne correspondent plus à l’original. Rouvrez le fichier.",
            "Contours no longer match the original. Reopen your file."));
          return;
        }
        if (!original && approvedReport(data)) source(data);
        review(data);
      } catch(e) {
        if (currentLang.current===lang && [409,422].includes(e.response?.status)) clear();
        throw e;
      }
    });
  }
  return <section data-testid="cad-editor" className="min-w-0 space-y-3">
    <p style={muted}>{tr(
      "Sélectionnez un DXF 2D de 2 Mio maximum. Le contrôle envoie le fichier au serveur SMK de ce projet pour une lecture temporaire. Aucune écriture dans le fichier d’origine ou dans un logiciel ouvert.",
      "Choose a 2D DXF up to 2 MiB. Checking sends the file to this project’s SMK server for temporary reading. It leaves the original file and open applications untouched.")}</p>
    <div className="flex flex-wrap items-center gap-2">
      <label className="cursor-pointer rounded-lg border px-3 py-2 font-medium focus-within:ring" style={border}>
        {tr("Choisir un DXF","Select DXF")}
        <input type="file" data-testid="cad-file" className="sr-only" accept=".dxf" onChange={selectFile}/>
      </label>
      <GhostBtn testId="cad-example" onClick={example}>{tr("Essayer un exemple","Try a sample")}</GhostBtn>
      {file && <GhostBtn testId="cad-remove" onClick={()=>{if(window.confirm(confirmation)) changeFile(null);}}>
        {tr("Fermer le fichier","Close file")}</GhostBtn>}
    </div>
    {file && <>
      <div className="flex flex-wrap items-center gap-2">
        <strong className="min-w-0 break-all" data-testid="cad-filename">{file.name || "SMK-EXEMPLE.dxf"}</strong>
        <GhostBtn testId="cad-original" onClick={()=>downloadLocal(file,"SMK-ORIGINAL.dxf")}>
          <Download size={14}/>{tr("Original","Original")}
        </GhostBtn>
      </div>
      {shown && <div className="grid min-w-0 gap-4 xl:grid-cols-2">
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">{ready && !before && changes.length ? tr("Copie proposée","Proposed copy") : tr("Original","Original")}</h3>
            {ready && changes.length>0 && <GhostBtn testId="cad-before" onClick={()=>{accept(false); compare(!before);}}>
              {before ? tr("Revoir la proposition","Show proposal") : tr("Comparer à l’original","Compare to original")}
            </GhostBtn>}
          </div>
          <Summary report={shown} {...{fr,active}}/>
        </div>
        <div className="min-w-0 space-y-2 text-xs">
          <h3 className="text-sm font-semibold">{tr("Modifier une copie","Edit a copy")}</h3>
          <p style={muted}>{tr(
            "Renommez les espaces ou déplacez un bord commun simple sans ouverture. Un décalage positif agrandit la pièce, un décalage négatif la réduit. Écart maximal de 5 % par pièce.",
            "Rename spaces or move a simple shared edge without openings. Positive offsets increase the room area, negative offsets reduce it. Limit of 5% per room.")}</p>
          <div className="flex gap-2">
            <GhostBtn testId="cad-undo" disabled={!past.length} onClick={()=>{if(!past.length)return;clear();redo([draft,...future]);edit(past[past.length-1]);remember(past.slice(0,-1));}}>{tr("Annuler","Undo")}</GhostBtn>
            <GhostBtn testId="cad-redo" disabled={!future.length} onClick={()=>{if(!future.length)return;clear();remember([...past,draft]);edit(future[0]);redo(future.slice(1));}}>{tr("Rétablir","Redo")}</GhostBtn>
          </div>
          <div className="max-h-[30rem] space-y-2 overflow-y-auto">
            {original.cells.map(cell=><CadRow key={cell.number} cell={cell} fr={fr} item={draft[cell.number]}
              invalid={invalid.includes(cell.number)} focus={()=>focus(cell.number)}
              change={patch=>{clear();remember([...past.slice(-49),draft]);redo([]);edit({...draft,[cell.number]:patch});}}/>)}
          </div>
        </div>
      </div>}
      {changes.some(c=>c.edge) && <label className="flex items-start gap-2 text-xs">
        <input type="checkbox" data-testid="cad-dimension" checked={dimension} onChange={e=>{clear();recote(e.target.checked);}}/>
        {tr("Remplacer les anciennes cotes par la largeur et la profondeur des seules pièces modifiées (mm).",
          "Replace existing dimensions with the width and depth of edited rooms only (mm).")}
      </label>}
      <PrimaryBtn testId="cad-review" disabled={busy || !!invalid.length} onClick={()=>submit(false)}>
        {original ? tr("Vérifier la copie","Check copy") : tr("Analyser le DXF","Analyse DXF")}
      </PrimaryBtn>
      {report && <div className="space-y-2" data-testid="cad-report">
        {!shown && report.bounds && report.cells && <Summary report={report} {...{fr,active}}/>}
        <Issues items={report.issues} fr={fr}/>
        {!!report.checks?.length && <ul className="ml-4 list-disc break-words text-xs" style={muted}>
          {report.checks.map((s,i)=><li key={i}>{s}</li>)}
        </ul>}
        {ready && !before && <>
          <p>{tr("La copie en mm reprend les éléments 2D reconnus. Vérifiez les exclusions et les cotes après déplacement. Conservez toujours l’original.",
            "The copy in mm retains supported 2D elements. Review exclusions and dimensions after edits. Always keep the original.")}</p>
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" data-testid="cad-confirm" checked={approved} onChange={e=>accept(e.target.checked)}/>
            {tr("J’accepte les surfaces et les exclusions pour enregistrer ou exporter la copie.",
              "I accept the areas and exclusions for saving or exporting this copy.")}
          </label>
          <div className="flex flex-wrap gap-2">
          <GhostBtn testId="cad-save" disabled={busy||!approved||stored} onClick={()=>submit("save")}>
            {stored?tr("Copie enregistrée","Copy saved"):tr("Enregistrer la copie dans le projet","Save copy to project")}</GhostBtn>
          <PrimaryBtn testId="cad-export" disabled={busy || !approved} onClick={()=>submit(true)}>
            <Download size={14}/>{tr("Exporter la copie DXF","Export DXF copy")}
          </PrimaryBtn>
          </div>
        </>}
      </div>}
    </>}
    {error && <p role="alert" style={{color:"var(--danger)"}}>{error}</p>}
  </section>;
}
