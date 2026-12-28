import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Download } from "lucide-react";
import api from "@/org/lib/api";
import { GhostBtn, PrimaryBtn } from "./kit";
import SheetDrawing, { SheetDetail } from "./SheetDrawing";
import { downloadLocal } from "./studyFiles";

const border = { borderColor:"var(--org-border)" };
const field = { ...border, color:"var(--ink)", background:"var(--surface)" };
const muted = { color:"var(--ink-muted)" };
const accent = { borderColor:"var(--org-accent)", color:"var(--org-accent)" };
const inputStyle = "block w-full min-w-0 rounded-lg border px-3 py-2 mt-1 text-sm tabular-nums";
const timeout = 90000;
const forms = {
  straight:["Droit","Straight"],
  l:["Quart tournant avec palier","L with landing"],
  u:["Demi-tour avec palier","U with landing"],
  winder:["Quart tournant balancé","Winder"],
  spiral:["Hélicoïdal","Spiral"],
};
// One set of integer millimetres goes to both the review and the signed sheet.
const dimensions = {
  width:["Largeur disponible","Available width",800,20000,4200],
  depth:["Profondeur disponible","Available depth",800,20000,4200],
  height:["Hauteur de sol à sol","Floor to floor",2000,6000,3000],
  flight:["Largeur de volée","Flight width",800,2000,1000],
  going:["Giron souhaité","Target going",220,400,280],
  gap:["Jour central","Central gap",50,2000,100],
  slab:["Épaisseur de dalle","Slab thickness",60,600,180],
  guard:["Hauteur du garde-corps","Guard height",600,1500,1000],
  clearance:["Échappée souhaitée","Target headroom",1500,3500,2100],
  elevation:["Altitude de départ","Start elevation",-10000,60000,0],
  risers:["Nombre de hauteurs","Riser count",10,42,null],
  landing:["Palier minimum","Minimum landing",800,4000,null],
  opening_width:["Largeur de trémie","Opening width",500,20000,null],
  opening_depth:["Profondeur de trémie","Opening depth",500,20000,null],
};

function initial(source) {
  const form = { mode:source?.mode || "balanced",turn:source?.turn || "right" };
  for (const [name,def] of Object.entries(dimensions)) {
    form[name]=String(source?.[name] ?? def[4] ?? "");
  }
  return form;
}

// Import only measurements, never the project brief or its review token.
// Older saved studies may only have the drawing's walking line for the turn.
export function StairLink({ floor, fr, balanced=true, openStairs, section={} }) {
  const s=floor?.stairs ?? floor?.level?.stairs;
  if (openStairs && s?.up===false && s.down) return <p data-testid="stairs-arrival" style={muted}>
    {fr ? "Arrivée uniquement. Sélectionnez le niveau inférieur pour étudier l’escalier qui mène ici." :
      "Arrival only. Select the floor below to study the stair leading here."}
  </p>;
  if (!openStairs || !s?.up || !s.box?.length || !s.floor_height_mm || !s.flight_width_mm) return null;
  const [x,y,r,t]=s.box;
  if (!(r>x && t>y)) return null;
  const route=(floor.cad || floor).geometry?.stair_route?.[0];
  const left=route?.length===4 && (route[1][1]-route[0][1])*(route[2][0]-route[1][0])<0;
  const stacked=s.flight_count>2;
  const source={
    label:floor.label || floor.level?.label, width:r-x, depth:t-y, height:s.floor_height_mm,
    flight:s.flight_width_mm, gap:s.rail_mm, going:s.going_mm,
    elevation:floor.cad?.level?.elevation_mm ?? floor.level?.elevation_mm,
    mode:balanced ? "balanced":"standard", turn:s.turn ?? (left ? "left":"right"), stacked,
    clearance:section.target || undefined, slab:section.slab || undefined,
    approach:t-y-s.run_mm-s.landing_mm,
    ...(!stacked ? {risers:s.risers,landing:s.landing_mm} : {}),
  };
  return <GhostBtn testId="stairs-from-plan" onClick={()=>openStairs(source)}>
    {fr ? "Étudier l’escalier de ce niveau" : "Study this floor’s stair"}
  </GhostBtn>;
}

function checkOptions(data) {
  const options=data?.options;
  return Array.isArray(options) && options.length===Object.keys(forms).length &&
    new Set(options.map(o=>o?.kind)).size===options.length && options.every(o=>
      Object.prototype.hasOwnProperty.call(forms,o?.kind) && (o.ok===false ? Array.isArray(o.reasons) && o.reasons.length>0 :
        o.ok===true && o.width>0 && o.depth>0 && o.risers>0 && o.going>0 &&
        Number.isFinite(o.pitch) && o.scale>0 && typeof o.svg==="string" && /<svg[\s>]/i.test(o.svg) && !!data.token));
}

async function errorDetail(e) {
  let data=e.response?.data;
  if (data instanceof Blob && data.size<=65536) {
    try { data=JSON.parse(await data.text()); } catch { return ""; }
  }
  return typeof data?.detail==="string" ? data.detail : "";
}

function Comparison({ report, selected, choose, fr, tr }) {
  const valid=report.options.filter(o=>o.ok);
  const skipped=report.options.filter(o=>!o.ok);
  const name=o=>forms[o.kind][fr ? 0 : 1];
  const view=report.plan_view;
  const crop=Array.isArray(view) && view.length===4 && view.every(Number.isFinite) && view[2]>0 && view[3]>0;
  return <>
    <h3 className="font-semibold" data-testid="stairs-count">{tr("Formes retenues","Retained shapes")} · {valid.length} / {report.options.length}</h3>
    {!!valid.length && <div className="grid gap-2 sm:grid-cols-[repeat(auto-fill,minmax(11rem,1fr))]" role="group"
      aria-label={tr("Forme de l’escalier","Stair shape")}>
      {valid.map(o=><button key={o.kind} type="button" aria-pressed={selected===o.kind}
        data-testid={"stairs-option-"+o.kind} className="flex min-w-0 items-center gap-2 rounded-lg border p-3 text-left sm:flex-col sm:items-start"
        style={selected===o.kind ? accent : border} onClick={()=>choose(o.kind)}>
        {crop && <SheetDetail svg={o.svg} view={view}/>}
        <span className="space-y-1">
          <strong className="block font-medium">{name(o)}</strong>
          <span className="block text-xs tabular-nums" style={muted}>{Math.ceil(o.width)} × {Math.ceil(o.depth)} mm · {o.risers} {tr("hauteurs","risers")}</span>
        </span>
      </button>)}
    </div>}
    {!!skipped.length && <details open={!valid.length} className="rounded-lg border p-3" style={border} data-testid="stairs-skipped">
      <summary className="cursor-pointer">{tr("Formes écartées et motifs","Rejected shapes and reasons")} ({skipped.length})</summary>
      {skipped.map(o=><p className="mt-2" key={o.kind}>
        <strong>{name(o)}</strong> · {o.reasons.join(" ")}
      </p>)}
    </details>}
  </>;
}

function Measures({ option, tr, fr }) {
  const fmt=v=>Number(v).toLocaleString(fr?"fr-FR":"en-GB",{maximumFractionDigits:1});
  const o=option;
  const mm=v=>Number.isFinite(v) ? fmt(v)+" mm" : tr("À vérifier","Check required");
  const opening=o.opening;
  const rows=[
    [tr("Hauteur de marche","Rise"),mm(o.rise)],
    [tr("Giron calculé","Calculated going"),mm(o.going)],
    [tr("Pente","Pitch"),fmt(o.pitch)+"°"],
    [tr("Échappée estimée","Estimated headroom"),mm(o.clearance)],
    [tr("Pas de foulée (2h + g)","Step formula (2r + g)"),mm(o.blondel)],
    [tr("Ligne de foulée","Walking line"),mm(o.walk_length)],
  ];
  if (o.landing>0) rows.push([tr("Palier","Landing"),mm(o.landing)]);
  if (o.gap>0) rows.push([tr("Jour central","Central gap"),mm(o.gap)]);
  if (opening?.length===4) rows.push([tr("Trémie dans l’emprise","Opening within stair"),
    fmt(opening[2]-opening[0])+" × "+fmt(opening[3]-opening[1])+" mm"]);
  return <>
    <dl className="grid grid-cols-2 gap-3 rounded-lg border p-3 sm:grid-cols-4" style={border}>
      {rows.map(([k,v])=><div key={k} className="min-w-0">
        <dt style={muted} className="text-xs">{k}</dt><dd className="font-medium tabular-nums">{v}</dd></div>)}
    </dl>
    {!!o.notes?.length && <ul className="ml-4 list-disc space-y-1" data-testid="stairs-notes">
      {o.notes.map((text,i)=><li key={i}>{text}</li>)}
    </ul>}
  </>;
}

export default function StairStudy({path,lang,run,busy,active,source,back,studyL}) {
  const fr=lang==="fr";
  const tr=(a,b)=>fr?a:b;
  const [draft,setDraft]=useState(()=>initial(source));
  const [result,show]=useState(null);
  const [chosen,select]=useState("");
  const [approved,confirm]=useState(false);
  const [error,fail]=useState("");
  const [pending,wait]=useState("");
  const seq=useRef(0);
  const advanced=useRef(null), panel=useRef(null), findings=useRef(null);
  const endpoint=path+"/guide/stairs/";
  const option=result?.options.find(o=>o.ok && o.kind===chosen);
  function invalidate() {
    seq.current++;
  }
  useEffect(()=>{
    if (active && source) panel.current?.scrollIntoView?.({block:"start"});
    return invalidate;
  },[active,source]);
  useEffect(()=>{
    if (active && result) findings.current?.scrollIntoView?.({block:"start"});
  },[active,result]);
  function clear() {
    invalidate();
    wait("");fail("");show(null);select("");confirm(false);
  }
  function edit(name,value) {
    clear();
    setDraft(prev=>({...prev,[name]:value}));
  }
  function example() {
    clear();
    setDraft(initial({mode:draft.mode, width:3960, depth:3960, height:3150,
      flight:1500, going:250, risers:18, turn:"right"}));
    advanced.current.open=true;
  }
  function choose(kind) {
    if (kind===chosen) return;
    invalidate();
    select(kind);confirm(false);fail("");wait("");
  }
  function problem(name,reason) {
    if (name && advanced.current?.querySelector('[name="'+name+'"]')) advanced.current.open=true;
    fail(reason);
    panel.current?.querySelector('[name="'+name+'"]')?.focus();
    return null;
  }
  function body() {
    const values={lang,mode:draft.mode,turn:draft.turn};
    for (const [name,[a,b,min,max,value]] of Object.entries(dimensions)) {
      const raw=draft[name].trim();
      if (raw==="" && value===null) { values[name]=null; continue; }
      if (!/^-?\d+$/.test(raw) || +raw<min || +raw>max) {
        return problem(name,tr(a,b)+" · "+tr("Entrez un entier entre ","Enter a whole number from ")+min+tr(" et "," to ")+max+".");
      }
      values[name]=+raw;
    }
    if ((values.opening_width===null)!==(values.opening_depth===null)) {
      return problem(values.opening_width===null?"opening_width":"opening_depth",
        tr("Renseignez les deux dimensions de trémie ou laissez les deux vides.",
          "Enter both opening dimensions or leave both blank."));
    }
    return values;
  }
  function perform(fmt) {
    if (busy || (fmt && (!approved || !option || !result?.token))) return;
    if (!fmt) clear();
    const spec=body();
    if (!spec) return;
    const turn=++seq.current;
    run(async()=>{
      fail("");
      wait(fmt ? tr("Préparation de la planche…","Preparing sheet…") : tr("Calcul des cinq formes…","Comparing five shapes…"));
      try {
        if (!fmt) {
          const {data}=await api.post(endpoint+"review",spec,{timeout});
          if (turn!==seq.current) return;
          if (!checkOptions(data)) { fail(tr("Comparaison incomplète. Relancez le calcul.","Incomplete comparison. Calculate again.")); return; }
          const selected=data.options.find(o=>o.ok && o.kind===(source?"u":"l")) || data.options.find(o=>o.ok);
          select(selected?.kind || "");
          show(data);
        } else {
          const {data}=await api.post(endpoint+"export/"+fmt,
            {...spec,token:result.token,kind:chosen,confirmed:true},{responseType:"blob",timeout});
          if (turn!==seq.current) return;
          if (!(data instanceof Blob) || !data.size || /json|html/i.test(data.type)) {
            fail(tr("Fichier indisponible. Relancez l’export.","File unavailable. Retry export."));return;
          }
          downloadLocal(data,"SMK-ESCALIER-"+chosen.toUpperCase()+"."+fmt);
        }
      } catch (e) {
        const message=await errorDetail(e);
        if (turn!==seq.current) return;
        if ([409,422].includes(e.response?.status)) { show(null);confirm(false); }
        fail(message || tr("Action impossible. Vérifiez vos cotes et relancez le calcul.",
          "Unable to complete. Check dimensions and try again."));
      } finally { if (turn===seq.current) wait(""); }
    });
  }
  function fieldFor(name) {
    const [a,b,min,,value]=dimensions[name];
    return <label key={name} className="min-w-0 text-xs">{tr(a,b)}
      <input name={name} type="text" inputMode={min<0?"text":"numeric"} autoComplete="off"
        maxLength={6} data-testid={"stairs-"+name} value={draft[name]} style={field} className={inputStyle}
        placeholder={value===null?"Auto":undefined} onChange={e=>edit(name,e.target.value)}/>
    </label>;
  }
  return <section className="min-w-0 space-y-4 scroll-mt-24" ref={panel} data-testid="stairs-panel">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-semibold">{tr("Étudier un escalier","Stair study")}</h3>
      {source ? <GhostBtn testId="stairs-back" onClick={back}><ArrowLeft size={14}/>{tr("Retour au plan","Back to plan")}</GhostBtn> :
        <GhostBtn testId="stairs-example" onClick={example}>{tr("Exemple en L","L-shaped example")}</GhostBtn>}
    </div>
    <p style={muted}>{tr("Comparez cinq formes dans une emprise libre. Les dimensions sont en millimètres. Cette étude est indépendante du plan du bâtiment.",
      "Compare five shapes within the available footprint. All dimensions are in millimetres. This study is separate from the building plan.")}</p>
    {source && <div className="space-y-1 border-l-2 pl-3" style={{borderColor:"var(--org-accent)"}}>
      <p><strong>{source.label}</strong> · {tr("Emprise reprise","Copied footprint")} {source.width} × {source.depth} mm</p>
      {source.approach>0 && <p>{tr(
        "La cage d’origine inclut une bande d’approche de "+source.approach+" mm. Le tracé commence à la première marche, hors seuil.",
        "The original stair bay includes a "+source.approach+" mm approach. The drawing starts at the first step, excluding the threshold.")}</p>}
      <p>{source.stacked ? tr("L’escalier source comporte plus de deux volées. L’étude reprend ses cotes sans reproduire les volées superposées.",
        "The source has more than two flights. This study uses its dimensions without recreating stacked flights.") :
        tr("La vérification de la trémie et de l’échappée concerne cette seule montée. Les volées de l’étage supérieur sont exclues.",
          "Opening and headroom checks cover this stair alone. Flights on the floor above are excluded.")}</p>
      {studyL && <>
        <p className="text-xs" style={muted}>{tr(
          "Le calcul sur tous les niveaux repart du programme initial. Les cotes modifiées dans cet atelier restent ici.",
          "The whole-building study uses your original brief. Dimensions changed in this workshop stay here.")}</p>
        <GhostBtn testId="stairs-integrated" disabled={busy} onClick={studyL}>
          {tr("Étudier un L dans le bâtiment","Study an L in the building")}
        </GhostBtn>
      </>}
    </div>}
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {["width","depth","height","flight"].map(fieldFor)}
    </div>
    <details className="rounded-lg border p-3" style={border} ref={advanced} data-testid="stairs-parameters">
      <summary className="cursor-pointer font-medium">{tr("Marches, paliers, trémie et garde-corps","Steps, landings, opening and guard")}</summary>
      <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
        {["going","risers","landing","gap","elevation","guard","slab","clearance","opening_width","opening_depth"].map(fieldFor)}
      </div>
      <p className="mt-3 text-xs" style={muted}>{tr("La trémie est centrée sur l’emprise de chaque forme. Laissez ses deux dimensions vides pour étudier une ouverture complète. Ces paramètres sont des hypothèses de travail à vérifier.",
        "The opening is centred on each stair footprint. Leave both dimensions blank to study a full opening. Verify these working assumptions.")}</p>
    </details>
    <div className="flex flex-wrap items-end gap-3">
      <label className="text-xs">{tr("Sens du tournant","Turn direction")}
        <select data-testid="stairs-turn" value={draft.turn} onChange={e=>edit("turn",e.target.value)} className={inputStyle} style={field}>
          <option value="right">{tr("À droite","Right")}</option><option value="left">{tr("À gauche","Left")}</option>
        </select>
      </label>
      <label className="text-xs">{tr("Mode de recherche","Search mode")}
        <select data-testid="stairs-mode" value={draft.mode} onChange={e=>edit("mode",e.target.value)} className={inputStyle} style={field}>
          <option value="balanced">{tr("Équilibré","Balanced")}</option><option value="standard">Standard</option>
        </select>
      </label>
      <PrimaryBtn testId="stairs-review" disabled={busy} onClick={()=>perform()}>{tr("Comparer les 5 formes","Compare 5 shapes")}</PrimaryBtn>
    </div>
    <div ref={findings} className="space-y-3 scroll-mt-24">
      {result && <Comparison report={result} selected={chosen} {...{choose,fr,tr}}/>}
      {option && <>
        <h3 className="font-semibold">{forms[chosen][fr?0:1]} · A3 · {tr("Vue en plan","Plan view")} 1/{option.scale}</h3>
        <Measures {...{option,tr,fr}}/>
        <SheetDrawing key={chosen} tr={tr} svg={option.svg} zoomId="stairs-zoom"
          label={tr("Plan, élévation et coupe de l’escalier","Stair plan, elevation and section")}/>
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" checked={approved} onChange={e=>confirm(e.target.checked)} data-testid="stairs-confirm"/>
          <span>{tr("J’ai relu les hypothèses et j’accepte cette planche d’étude provisoire, hors exécution.",
            "I reviewed the assumptions and accept this preliminary sheet for study only.")}</span>
        </label>
        <div className="flex flex-wrap gap-2">
          {["pdf","dxf"].map(fmt=><GhostBtn key={fmt} testId={"stairs-"+fmt} disabled={!approved || busy} onClick={()=>perform(fmt)}>
            <Download size={15}/>{tr("Planche","Sheet")} {fmt.toUpperCase()}</GhostBtn>)}
        </div>
      </>}
      {!!pending && <p role="status" style={muted}>{pending}</p>}
      {!!error && <p role="alert" style={{color:"var(--danger)"}} data-testid="stairs-error">{error}</p>}
    </div>
  </section>;
}
