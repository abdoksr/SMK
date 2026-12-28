import { useRef, useState } from "react";
import { GhostBtn, PrimaryBtn } from "./kit";
import { downloadLocal } from "./studyFiles";

const border = {borderColor:"var(--org-border)"};
const muted = {color:"var(--ink-muted)"};
const field = {...border, color:"var(--ink)", background:"var(--surface)"};
const input = "mt-1 block w-full min-w-0 rounded-lg border px-2 py-2 text-sm";
const format = "smk-review-v1";
const slots = Array.from({length:10}, (_,i)=>"D"+String(i+1).padStart(2,"0"));
const modeLabels = {standard:["Standard","Standard"], balanced:["Équilibré","Balanced"]};
const verdicts = {
  kept:["Retenue telle quelle","Accepted as drawn"],
  edited:["Retenue après corrections","Accepted after corrections"],
  redo:["À reprendre","Needs rework"],
  blocked:["Aucune esquisse obtenue","No sketch obtained"],
};
const reasons = {
  area:["Surfaces","Areas"], access:["Circulation","Circulation"], privacy:["Intimité","Privacy"],
  light:["Éclairage","Daylight"], fit:["Équipements","Fixtures"], rules:["Règles locales","Local rules"],
  export:["Export","Export"], other:["Autre","Other"],
};
const has = (labels, value)=>typeof value==="string" && Object.hasOwn(labels,value);
const exact = (object, keys)=>object && typeof object==="object" && !Array.isArray(object) &&
  Object.keys(object).length===keys.length && keys.every(key=>Object.hasOwn(object,key));
const keyOf = row=>row.slot+"-"+row.mode;
const validMinutes = n=>Number.isInteger(n) && n>0 && n<=10080;
const accepted = row=>row.verdict==="kept" || row.verdict==="edited";

// Only closed vocabularies and bounded measurements travel with a review.
// A slot identifies the same anonymous dossier in both modes.
function validRow(row) {
  return exact(row, ["assisted","corrections","manual","mode","reasons","slot","variant","verdict"]) &&
    slots.includes(row.slot) && has(modeLabels,row.mode) && has(verdicts,row.verdict) &&
    (row.verdict==="blocked" ? row.variant===null : ["A","B","C"].includes(row.variant)) &&
    validMinutes(row.manual) && validMinutes(row.assisted) &&
    Number.isInteger(row.corrections) && row.corrections>=0 && row.corrections<=999 &&
    (row.verdict!=="edited" || row.corrections>0) &&
    (["edited","redo"].includes(row.verdict) || row.corrections===0) &&
    Array.isArray(row.reasons) && row.reasons.length<=Object.keys(reasons).length &&
    row.reasons.every(r=>has(reasons,r)) && new Set(row.reasons).size===row.reasons.length &&
    (row.verdict==="kept" || row.reasons.length>0);
}

export function mergeReviews(existing, raw, kind) {
  let data;
  try { data = JSON.parse(raw); } catch { throw new Error("invalid"); }
  if (!exact(data,["format","kind","rows"]) || data.format!==format ||
      !["simulation","field"].includes(data.kind) || !Array.isArray(data.rows) ||
      !data.rows.length || data.rows.length>20 || !data.rows.every(validRow)) throw new Error("invalid");
  if (data.kind!==kind) throw new Error("kind");
  const rows = new Map(existing.map(row=>[keyOf(row),row]));
  const baselines = new Map(existing.map(row=>[row.slot,row.manual]));
  for (const row of data.rows) {
    const previous = rows.get(keyOf(row));
    if (previous && Object.keys(row).some(k=>k==="reasons"
      ? [...row.reasons].sort().join()!==[...previous.reasons].sort().join()
      : row[k]!==previous[k])) throw new Error("duplicate");
    if (baselines.has(row.slot) && baselines.get(row.slot)!==row.manual) throw new Error("baseline");
    baselines.set(row.slot,row.manual);
    rows.set(keyOf(row),row);
  }
  return [...rows.values()];
}

export function summary(rows, mode) {
  const all = rows.filter(row=>row.mode===mode);
  const kept = all.filter(row=>row.verdict==="kept").length;
  const comparable = all.filter(accepted);
  const total = (group,key)=>group.reduce((sum,row)=>sum+row[key],0);
  const manual = total(comparable,"manual");
  const assisted = total(comparable,"assisted");
  return {count:all.length, kept, edited:comparable.length-kept, corrections:total(all,"corrections"),
    manual, assisted, gain:manual ? Math.round((manual-assisted)*100/manual) : null};
}

function ReviewForm({tr,mode,variant,real,rows,onSave,loading}) {
  const [slot,choose] = useState("");
  const [verdict,decide] = useState(variant ? "" : "blocked");
  const [manual,setManual] = useState("");
  const [assisted,setAssisted] = useState("");
  const [corrections,count] = useState("");
  const [notes,mark] = useState([]);
  const [confirmed,confirm] = useState(false);
  const canEdit = verdict==="edited" || verdict==="redo";
  const previous = rows.find(item=>item.slot===slot && item.mode!==mode);
  const row = {slot,mode,variant,verdict,manual:previous?.manual ?? Number(manual),assisted:Number(assisted),
    corrections:canEdit ? (corrections==="" ? null : Number(corrections)) : 0,reasons:notes};
  const used = id=>rows.some(item=>item.slot===id && item.mode===mode);

  return <div className="space-y-3">
    <div className="font-medium">{tr(...modeLabels[mode])} · {variant ? tr("Variante ","Variant ")+variant : tr(...verdicts.blocked)}</div>
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      <label>{tr("Dossier anonyme","Anonymous case")}
        <select className={input} style={field} data-testid="review-slot" value={slot}
          onChange={e=>{choose(e.target.value);confirm(false);}}>
          <option value="">—</option>
          {slots.map(id=><option key={id} disabled={used(id)}>{id}</option>)}
        </select>
      </label>
      {variant && <label>{tr("Avis du dessinateur","Reviewer decision")}
        <select className={input} style={field} data-testid="review-verdict" value={verdict}
          onChange={e=>{decide(e.target.value);confirm(false);}}>
          <option value="">—</option>
          {["kept","edited","redo"].map(v=><option key={v} value={v}>{tr(...verdicts[v])}</option>)}
        </select>
      </label>}
      <label>{tr("Temps manuel (min)","Manual time (min)")}
        <input type="number" min="1" max="10080" step="1" data-testid="review-manual" className={input} style={field}
          value={previous?.manual ?? manual} readOnly={!!previous} onChange={e=>setManual(e.target.value)}/>
      </label>
      <label>{tr("Temps SMK, corrections incluses (min)","SMK time including edits (min)")}
        <input type="number" min="1" max="10080" step="1" data-testid="review-assisted" className={input} style={field}
          value={assisted} onChange={e=>setAssisted(e.target.value)}/>
      </label>
      {canEdit && <label>{tr("Corrections effectuées","Edits made")}
        <input type="number" min={verdict==="edited"?1:0} max="999" step="1" data-testid="review-edits" className={input} style={field}
          value={corrections} onChange={e=>count(e.target.value)}/>
      </label>}
    </div>
    {previous && <p style={muted}>{tr("Autre mode, référence manuelle enregistrée","Other mode, recorded manual baseline")} · {previous.manual} min</p>}
    <fieldset>
      <legend>{tr("Réserves","Concerns")} · {verdict==="kept"?tr("facultatif","optional"):tr("au moins une","at least one")}</legend>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-2">
        {Object.entries(reasons).map(([id,label])=><label key={id} className="flex items-center gap-1">
          <input type="checkbox" checked={notes.includes(id)} data-testid={"review-"+id}
            onChange={e=>mark(e.target.checked ? [...notes,id] : notes.filter(n=>n!==id))}/>{tr(...label)}
        </label>)}
      </div>
    </fieldset>
    {real && <label className="flex items-start gap-2">
      <input type="checkbox" className="mt-1" checked={confirmed} onChange={e=>confirm(e.target.checked)} data-testid="review-confirm"/>
      {tr("J’ai évalué ce dossier réel anonymisé et chronométré les deux méthodes.","I reviewed this anonymised real case and timed both methods.")}
    </label>}
    <PrimaryBtn testId="review-add" disabled={loading || !validRow(row) || used(slot) || (real && !confirmed)}
      onClick={()=>onSave(row)}>{real ? tr("Ajouter l’avis terrain","Record field review") : tr("Ajouter la simulation","Record simulation")}</PrimaryBtn>
  </div>;
}

export default function FieldReview({tr,balanced,index,drawn,blocked}) {
  const [kind,select] = useState("simulation");
  const [records,setRecords] = useState({simulation:[],field:[]});
  const [message,notify] = useState(null);
  const [loading,wait] = useState(false);
  const [removeKey,requestRemoval] = useState(null);
  const upload = useRef(null);
  const real = kind==="field";
  const rows = records[kind];
  const mode = balanced ? "balanced" : "standard";
  const variant = drawn ? ["A","B","C"][index] : null;
  const distinct = new Set(rows.map(r=>r.slot)).size;
  function update(next) {
    requestRemoval(null);
    setRecords({...records,[kind]:next});
    notify(["Journal local mis à jour. Pensez à l’exporter.","Local log updated. Remember to export it."]);
  }
  function save() {
    const json = JSON.stringify({format,kind,rows},null,2);
    downloadLocal(new Blob([json],{type:"application/json"}),"smk-"+kind+".json");
  }
  function load(e) {
    const file = e.target.files[0];
    e.target.value="";
    if (!file) return;
    const invalid = ()=>notify(["Fichier invalide ou supérieur à 48 Ko. Journal inchangé.","Invalid file or over 48 KB. Log unchanged."]);
    if (file.size>48*1024) return invalid();
    const reader = new FileReader();
    reader.onload = ()=>{
      try {
        const merged = mergeReviews(rows,reader.result,kind);
        if (merged.length===rows.length) notify(["Avis déjà présents. Journal inchangé.","Already recorded. Log unchanged."]);
        else update(merged);
      } catch (error) {
        if (error.message==="kind") notify(["Choisissez le type de journal du fichier avant l’import.","Select the matching log type before import."]);
        else if (error.message==="baseline") notify(["Temps manuel différent pour un même dossier. Import annulé.","Manual time differs for the same case. Import cancelled."]);
        else if (error.message==="duplicate") notify(["Avis contradictoires sur le même dossier et mode. Import annulé.","Conflicting reviews for the same case and mode. Import cancelled."]);
        else invalid();
      }
    };
    reader.onerror = invalid;
    reader.onloadend = ()=>wait(false);
    wait(true);
    reader.readAsText(file);
  }
  return <details className="rounded-lg border p-3 text-sm" style={border} data-testid="field-review">
    <summary className="cursor-pointer font-medium">{tr("Évaluation métier · 10 dossiers","Professional review · 10 cases")}</summary>
    <div className="mt-3 space-y-3">
      <p className="text-xs" style={muted}>{tr(
        "Journal local temporaire. Exportez chaque série avant de quitter cette vue. Réutilisez le même numéro dans les deux modes pour un même dossier. Avis déclaratifs, validation finale par l’architecte.",
        "Temporary local log. Export each series before leaving this view. Reuse each case number across both modes. Self-reported reviews, final approval by the architect.")}</p>
      <label className="block">{tr("Série évaluée","Review set")}
        <select className={input} style={field} value={kind} data-testid="review-kind" disabled={loading}
          onChange={e=>{select(e.target.value);notify(null);requestRemoval(null);}}>
          <option value="simulation">{tr("Simulation · hors bilan terrain","Simulation · excluded from field results")}</option>
          <option value="field">{tr("Dossiers réels anonymisés","Anonymised real cases")}</option>
        </select>
      </label>
      <div data-testid="review-summary" className="space-y-2">
        <p className="font-medium">{real ? tr("Terrain déclaré","Reported field results") : tr("Simulation","Simulation")} · {distinct}/10 {tr("dossiers","cases")} · {rows.length-distinct}/10 {tr("dans les deux modes","in both modes")}</p>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {Object.keys(modeLabels).map(id=>{
            const s = summary(rows,id);
            return <div key={id} className="rounded-lg border p-2" style={border}>
              <strong>{tr(...modeLabels[id])} · {s.count}/10</strong>
              {s.count>0 && <>
                <p>{tr("Sans correction","Unchanged")} {s.kept}/{s.count} · {tr("Après correction","After edits")} {s.edited}/{s.count}</p>
                <p>{tr("À reprendre ou bloqués","Rework or blocked")} {s.count-s.kept-s.edited} · {tr("Corrections","Edits")} {s.corrections}</p>
                {s.gain!==null && <p>{tr("Manuel → SMK","Manual → SMK")} {s.manual} → {s.assisted} min · {tr("Gain","Saving")} {s.gain} %</p>}
              </>}
            </div>;
          })}
        </div>
        <p style={muted} className="text-xs">{tr("Temps comparés sur les seules esquisses retenues, corrections comprises.","Times compare accepted sketches only and include edits.")}</p>
      </div>
      {rows.length>0 && <details>
        <summary className="cursor-pointer">{tr("Détail des avis","Review details")} ({rows.length})</summary>
        {rows.map(r=><div key={keyOf(r)} className="mt-2 flex flex-wrap items-center gap-2 text-xs">
          <span>{r.slot} · {tr(...modeLabels[r.mode])} {r.variant} · {tr(...verdicts[r.verdict])} · {r.manual} → {r.assisted} min · {tr("Corrections","Edits")} {r.corrections} {r.reasons.map(id=>" · "+tr(...reasons[id]))}</span>
          {removeKey===keyOf(r) ? <>
            <button type="button" className="underline" disabled={loading} data-testid="review-confirm-removal"
              onClick={()=>update(rows.filter(item=>item!==r))}>{tr("Confirmer le retrait","Confirm removal")}</button>
            <button type="button" className="underline" onClick={()=>requestRemoval(null)}>{tr("Annuler","Cancel")}</button>
          </> : <button type="button" className="underline" disabled={loading} onClick={()=>requestRemoval(keyOf(r))}
            data-testid={"review-remove-"+keyOf(r)}>{tr("Retirer","Remove")}</button>}
        </div>)}
      </details>}
      <div className="flex flex-wrap gap-2">
        <GhostBtn testId="review-export" onClick={save} disabled={!rows.length || loading}>{tr("Exporter le journal JSON","Export JSON log")}</GhostBtn>
        <GhostBtn testId="review-import" disabled={loading} onClick={()=>upload.current.click()}>{tr("Importer un journal","Import log")}</GhostBtn>
        <input ref={upload} data-testid="review-file" hidden type="file" accept=".json,application/json" onChange={load}/>
      </div>
      {message && <p role="status" data-testid="review-message">{tr(...message)}</p>}
      {variant || blocked ? <ReviewForm key={[kind,mode,variant,rows.length].join("-")}
        {...{tr,mode,variant,real,rows,loading}} onSave={row=>update([...rows,row])}/> :
        <p style={muted}>{tr("Tracez une esquisse ou constatez un blocage pour ajouter un avis.","Draw a sketch or reach a blocked result to add a review.")}</p>}
    </div>
  </details>;
}
