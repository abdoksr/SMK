import { useState } from "react";
import { GhostBtn, PrimaryBtn } from "./kit";
import { formatArea } from "./StudioPlan";
import PlanCoordination, { unresolvedCritical } from "./PlanCoordination";
import { PlanMetrics, CourtyardAreas } from "./PlanMetrics";

const border = { borderColor: "var(--org-border)" };
const muted = { color: "var(--ink-muted)" };
const inputs = [
  ["width", "Largeur extérieure", "Outer width"],
  ["depth", "Profondeur extérieure", "Outer depth"],
  ["wall", "Mur extérieur", "Outer wall"],
  ["partition", "Cloison", "Partition"],
  ["min_door", "Passage libre", "Clear opening"],
];

// Bare values are metres. Convert only explicit units and never round a dimension.
export function metres(value) {
  const match = String(value ?? "").trim().replace(",", ".").match(/^(\d*\.?\d+)\s*(mm|cm|m)?$/i);
  if (!match) return null;
  const result = Number(match[1]) / ({cm:100,mm:1000}[match[2]?.toLowerCase()] || 1);
  if (!(result > 0 && result <= 1000)) return null;
  const mm = Math.round(result * 1000);
  return Math.abs(result * 1000 - mm) < 1e-8 && mm > 0 ? mm/1000 : null;
}

export function dimensions(draft) {
  return Object.fromEntries(inputs.map(([key]) => [key, metres(draft[key])]));
}

function blocked(issues) {
  return issues?.some(i => ["error", "blocked", "blocking", "critical"].includes(i.severity));
}

export function validVariant(report, index) {
  const variant = report?.variants?.[index];
  return report?.feasible === true && !!report.token && !!variant?.id && !!variant.cells?.length &&
    !blocked(report.issues) && !blocked(variant.issues) && !unresolvedCritical(variant.coordination) &&
    !report.requirements?.some(r => r.status === "blocked");
}

// An invitation to explore an exception is never an approval to draw.
export function livingOffer(report) {
  if (report?.issues?.some(i => i.id === "PARTITION_EXCESS")) return null;
  const code = report?.living_consent;
  return report?.feasible === false && !report.token && !report.variants?.length &&
    report.issues?.length && typeof code === "string" && /^[0-9a-f]{64}$/i.test(code) ? code : null;
}

export function LivingException({ fr }) {
  return <p className="border-l-2 pl-3 font-medium" style={{borderColor:"var(--org-accent)"}}
    data-testid="design-living-exception">
    {fr ? "Exception · Depuis l’entrée, il faut traverser le séjour pour rejoindre le dégagement."
      : "Exception · You must cross the living room to reach the hall from the entrance."}
  </p>;
}

// Reject stale previews, including a previous variant returned after a new check.
export function matchesPreview(plan, study, variant) {
  return plan.kind === "architecture" && !blocked(plan.issues) && !unresolvedCritical(plan.coordination) && !!plan.geometry &&
    Number(plan.width) === study.width && Number(plan.depth) === study.depth &&
    // Versioned engines return the proposal identifier. Legacy plans may
    // identify the stored study instead, so compare their geometry below.
    (!plan.engine_version || plan.id===variant.id) && !!plan.courtyard===!!variant.courtyard &&
    (!variant.courtyard || (variant.courtyard===plan.courtyard && plan.indoor_area===variant.indoor_area)) &&
    plan.cells?.length === variant.cells.length && variant.cells.every(c => {
      const drawn = plan.cells.find(row => row.number === c.number);
      return drawn?.name === c.name && Math.abs(drawn.area-c.area) <= .005 &&
        Math.abs(drawn.requested-c.requested) < .0001 &&
        drawn.polygon?.length >= 3 && drawn.label?.length === 2;
    });
}

export function Issues({ items, fr }) {
  if (!items?.length) return null;
  return <ul className="space-y-2 break-words" data-testid="design-issues">
    {items.map((item,i) => <li key={i} className="border-l-2 pl-3"
      style={{borderColor:blocked([item]) ? "var(--danger)" : "var(--org-accent)"}}>
      {item.location && <strong>{item.location} · </strong>}{item.message}
      {item.suggestion && <div style={muted}>{fr ? "Ajustement proposé" : "Suggested change"} · {item.suggestion}</div>}
    </li>)}
  </ul>;
}

function PartitionTrials({ trials, fr, dims, update, disabled }) {
  if (!Array.isArray(trials)) return null;
  // Match the engine's limits and whole-millimetre precision. Never apply
  // arbitrary response keys or combine two unverified changes.
  const choices = [
    ["partition", .06, .25, fr ? "Cloisons" : "Partitions"],
    ["depth", 3, 30, fr ? "Profondeur extérieure" : "Outer depth"],
  ].map(([key, min, max, label]) => {
    const value = trials.find(t => t && Object.keys(t).length === 1 && Number.isFinite(t[key]) &&
      t[key] >= min && t[key] <= max && metres(t[key]) === t[key] && t[key] !== dims[key])?.[key];
    if (value == null) return null;
    const size = key === "partition" ? value*100 : value;
    return <GhostBtn key={key} testId={"design-try-"+key} disabled={disabled} onClick={() => update({[key]:value})}>
      {label} · {size.toLocaleString(fr ? "fr-FR" : "en-GB")} {key === "partition" ? "cm" : "m"}
    </GhostBtn>;
  }).filter(Boolean);
  if (!choices.length) return null;
  return <div className="space-y-2" data-testid="design-partition-trials">
    <p className="text-xs" style={muted}>{fr
      ? "Chaque choix modifie une seule valeur du formulaire. Relancez ensuite la vérification de faisabilité."
      : "Each choice changes one value in the form. Check feasibility again after making a change."}</p>
    <div className="flex flex-wrap gap-2">{choices}</div>
  </div>;
}

function Requirements({ items, fr }) {
  if (!items?.length) return null;
  const status = {
    applied: fr ? "Appliquée" : "Applied",
    review: fr ? "À vérifier" : "Review",
    blocked: fr ? "Bloquante" : "Blocking",
  };
  return <div className="space-y-1" data-testid="design-requirements">
    <h4 className="font-semibold">{fr ? "Prise en compte des contraintes" : "Constraint checks"}</h4>
    <ul className="space-y-1 break-words">
      {items.map((r,i) => <li key={r.id || i}>
        <strong>{status[r.status] || status.review} · </strong>
        {r.mandatory === false && (fr ? "Préférence · " : "Preference · ")}{r.source}
        {r.message && <div className="text-xs" style={muted}>{r.message}</div>}
      </li>)}
    </ul>
  </div>;
}

function Comparison({ variant, fr }) {
  const delta = (area, requested) => ((area/requested-1)*100).toLocaleString(fr ? "fr-FR" : "en-GB",
    { maximumFractionDigits: 2, signDisplay:"exceptZero" }) + " %";
  const total = variant.cells.reduce((sum,c) => sum + Number(c.requested), 0);
  return <div className="min-w-0 overflow-x-auto">
    <table className="w-full text-right text-xs tabular-nums sm:text-sm" data-testid="design-comparison">
      <caption className="pb-2 text-left font-semibold">{variant.courtyard ? (fr ? "Programme avec patio en m²" : "Schedule including patio in m²") :
        (fr ? "Surfaces utiles en m²" : "Net areas in m²")}</caption>
      <thead style={muted}><tr>
        <th className="text-left" scope="col">{fr ? "Espace" : "Room"}</th>
        <th className="pl-2" scope="col">{fr ? "Demandé" : "Requested"}</th>
        <th className="pl-2" scope="col">{fr ? "Obtenu" : "Proposed"}</th>
        <th className="pl-2" scope="col">{fr ? "Écart" : "Change"}</th>
      </tr></thead>
      <tbody>{variant.cells.map(c => <tr className="border-t" style={border} key={c.number}>
        <th className="max-w-[12rem] break-words py-2 text-left font-normal" scope="row">{c.name}</th>
        <td className="pl-2">{formatArea(c.requested,fr)}</td><td className="pl-2">{formatArea(c.area,fr)}</td>
        <td className="whitespace-nowrap pl-2">{delta(c.area,c.requested)}</td>
      </tr>)}</tbody>
      <tfoot className="border-t font-semibold" style={border}><tr>
        <th scope="row" className="pt-2 text-left">Total</th><td>{formatArea(total,fr)}</td>
        <td>{formatArea(variant.area,fr)}</td><td className="whitespace-nowrap">{delta(variant.area,total)}</td>
      </tr></tfoot>
    </table>
  </div>;
}

// The proposal belongs to one exact version of the form. Editing a row, switching
// studies or re-analysing the text invalidates it without writing to the brief.
function AreaEdit({ fr, draft, update, proposeArea, disabled }) {
  const tr = (a,b) => fr ? a : b;
  const [edit, setEdit] = useState(null);
  const {phrase="", proposal, error} = edit?.draft === draft ? edit : {};
  const room = proposal && draft.rooms[proposal.index];
  const submit = () => {
    if (disabled || !phrase.trim()) return;
    setEdit({draft,phrase});
    proposeArea(phrase.trim(), result => {
      const {index, area, name} = result;
      if (Number.isInteger(index) && draft.rooms[index]?.name.trim() === name &&
          Number.isFinite(area) && area>0 && area<=10000) {
        setEdit({draft,phrase,proposal:result});
      } else {
        setEdit({draft,phrase,error:result.error || tr("Vérifiez la pièce et la surface proposées.",
          "Check the proposed room and area.")});
      }
    });
  };
  const apply = () => {
    if (disabled || !room) return;
    update({rooms:draft.rooms.map((row,i) => i===proposal.index ? {...row,area:proposal.area} : row)});
    setEdit(null);
  };
  return <details className="min-w-0 rounded-lg border px-3 py-2" style={border}>
    <summary className="cursor-pointer font-medium" data-testid="design-edit-open">
      {tr("Modifier une surface par écrit", "Change a room area in words")}
    </summary>
    <p className="mt-2 text-xs" style={muted}>{tr(
      "Seul le tableau est modifié. Le texte initial est conservé. Une nouvelle analyse remplacera vos ajustements.",
      "Only the table changes. The original brief stays intact. Analysing it again will replace your edits.")}</p>
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <input type="text" maxLength={160} className="min-w-0 flex-auto rounded-lg border px-2 py-2 text-sm"
        aria-label={tr("Modification de surface", "Area change")} value={phrase}
        style={{...border,background:"var(--surface)",color:"var(--ink)"}} data-testid="design-edit-text"
        placeholder={tr("Passe le séjour à 20 m²", "Set the living room to 20 m²")}
        onChange={e => setEdit({draft,phrase:e.target.value})}
        onKeyDown={e => {if (e.key==="Enter" && !e.nativeEvent.isComposing) {e.preventDefault(); submit();}}}/>
      <PrimaryBtn testId="design-edit-propose" onClick={submit} disabled={disabled || !phrase.trim()}>
        {tr("Vérifier la demande", "Review change")}
      </PrimaryBtn>
    </div>
    {error && <p role="alert" className="mt-2" style={{color:"var(--danger)"}}>{error}</p>}
    {room && <div className="mt-3 space-y-2" data-testid="design-edit-proposal">
      <p role="status" className="break-words">
        <strong>{room.name}</strong> · {formatArea(room.area,fr)} m² → {formatArea(proposal.area,fr)} m²
        {Number(room.count)>1 && tr(" par pièce"," per room")+" (×"+room.count+")"}
      </p>
      <p className="text-xs" style={muted}>{tr("Après application, vérifiez à nouveau la faisabilité.",
        "Check feasibility again after applying the change.")}</p>
      <div className="flex flex-wrap gap-2">
        <PrimaryBtn testId="design-edit-apply" onClick={apply} disabled={disabled}>{tr("Appliquer","Apply")}</PrimaryBtn>
        <GhostBtn testId="design-edit-cancel" onClick={() => setEdit(null)}>{tr("Annuler","Cancel")}</GhostBtn>
      </div>
    </div>}
  </details>;
}

export default function ArchitectureStudy({ fr, draft, update, incomplete, needsAnalysis, proposeArea,
  check, assessment, choose, draw, busy }) {
  const tr = (a,b) => fr ? a : b;
  const { report, index, confirmed } = assessment || {};
  const variant = report?.variants?.[index];
  const ready = validVariant(report,index);
  const issue = report?.issues?.[0];
  const dims = dimensions(draft);
  const invalid = inputs.filter(([key]) => !dims[key]).map(row => row[fr ? 1 : 2]);
  const reason = needsAnalysis ? tr("Consigne modifiée. Relancez l’analyse.", "Brief changed. Analyse it again.") :
    incomplete ? tr("Vérifiez les noms, quantités et surfaces de chaque pièce.", "Check each room name, count and area.") :
    invalid.length ? tr("Dimensions à préciser", "Check dimensions") + " · " + invalid.join(", ") :
    dims.min_door < .8 ? tr("Le passage libre doit mesurer au moins 0,80 m, huisserie déduite.",
      "Allow at least 0.80 m of clear opening after deducting the door frame.") : "";
  return <section className="min-w-0 space-y-3">
    <AreaEdit key={fr ? "fr" : "en"} {...{fr,draft,update,proposeArea}} disabled={busy || needsAnalysis || incomplete}/>
    <h3 className="font-semibold">{tr("Enveloppe et épaisseurs", "Envelope and thicknesses")}</h3>
    <p className="text-xs" style={muted} data-testid="design-scope">
      {tr("En mètres (0,20 m, 20 cm ou 200 mm). Passage libre après déduction de l’huisserie. Tolérance de ±5 % par pièce.",
        "In metres (0.20 m, 20 cm or 200 mm). Clear width excludes the frame. Area tolerance of ±5% per room.")}
    </p>
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {inputs.map(([key,a,b]) => <label key={key} className="min-w-0">{tr(a,b)} (m)
        <input inputMode="decimal" maxLength={20} className="min-w-0 w-full rounded-lg border px-2 py-2 text-sm"
          style={{...border, background:"var(--surface)", color:"var(--ink)"}} data-testid={"design-"+key}
          value={draft[key] ?? ""} aria-invalid={!dims[key] || (key==="min_door" && dims[key]<.8)}
          onChange={e => update({[key]:e.target.value})}
          onBlur={() => {if (dims[key] && String(dims[key])!==String(draft[key])) update({[key]:dims[key]});}}/>
      </label>)}
      <label className="min-w-0">{tr("Mode de recherche","Search mode")}
        <select data-testid="design-search-mode" disabled={busy}
          className="min-w-0 w-full rounded-lg border px-2 py-2 text-sm"
          style={{...border, background:"var(--surface)", color:"var(--ink)"}}
          value={draft.balanced === false ? "standard" : "balanced"}
          onChange={e => update({balanced:e.target.value === "balanced"})}>
          <option value="balanced">{tr("Équilibré","Balanced")}</option>
          <option value="standard">Standard</option>
        </select>
      </label>
    </div>
    {reason && <p className="text-xs" style={{color:"var(--org-accent)"}}>{reason}</p>}
    <PrimaryBtn testId="design-feasibility" disabled={busy || !!reason} onClick={() => check()}>
      {tr("Vérifier la faisabilité", "Check feasibility")}
    </PrimaryBtn>
    {report && <div className="space-y-3 rounded-xl border p-3 sm:p-4" style={border}>
      <h3 className="font-semibold" role="status">{ready ? tr("À valider avant le dessin", "Review before drawing") :
        tr("Dessin bloqué · vérifiez le programme", "Drawing blocked · check the brief")}</h3>
      <Issues items={report.issues} fr={fr}/>
      {livingOffer(report) && <div className="space-y-2">
        <p>{tr("Vous pouvez modifier le programme ou autoriser une recherche avec passage par le séjour. Cet accord vaut uniquement pour ce projet et ce programme.",
          "Edit the brief or allow a search through the living room. Permission applies only to this project and brief.")}</p>
        <GhostBtn testId="design-allow-living" disabled={busy || !!reason} onClick={() => check(true)}>
          {tr("J’autorise l’étude d’un accès par le séjour", "Allow a route through the living room for this study")}
        </GhostBtn>
      </div>}
      {ready && report.via_living && <LivingException fr={fr}/>}
      {report.feasible === false && issue?.id === "PARTITION_EXCESS" && !report.token && !report.variants?.length &&
        <PartitionTrials trials={issue.trials} {...{fr,dims,update}} disabled={busy || !!reason}/>}
      {!ready && issue?.id !== "PARTITION_EXCESS" && issue?.adjustment && <GhostBtn testId="design-try-size" disabled={busy}
        onClick={()=>{const {width,depth}=issue.adjustment;update({width,depth});}}>
        {tr("Reporter ces dimensions dans le formulaire","Use these dimensions in the form")}
      </GhostBtn>}
      <Requirements items={variant?.requirements || report.requirements} fr={fr}/>
      {report.feasible && !!report.variants?.length && <fieldset className="flex min-w-0 flex-wrap gap-2" data-testid="design-variants">
        <legend className="pb-1 font-semibold">{tr("Variantes", "Options")}</legend>
        {report.variants.map((v,i) => <label key={v.id} className="flex items-center gap-2 rounded-lg border px-3 py-2"
          style={i===index ? {borderColor:"var(--org-accent)"} : border}>
          <input type="radio" data-testid={"design-variant-"+i} checked={i===index} onChange={() => choose(i,false)}/>
          {tr("Variante ", "Option ")}{i+1} · {formatArea(v.area,fr)} m²
        </label>)}
      </fieldset>}
      <PlanCoordination fr={fr} index={variant ? index : undefined}
        data={variant ? variant.coordination : report.coordination} search={variant && report.coordination}/>
      {Array.isArray(variant?.usage) && <details className="rounded-lg border p-3 text-xs" data-testid="usage-compare" style={border}>
        <summary className="cursor-pointer font-medium">{tr("Comparer les points d’usage avant de tracer","Compare use checks before drawing")} · {variant.usage.length} {tr("à examiner","to review")}</summary>
        <p className="my-2" style={muted}>{tr("Les nombres indiquent les points à examiner. Une valeur nulle ne garantit pas la conformité.",
          "Counts refer to findings. Zero findings do not certify compliance.")}</p>
        <table className="mb-3 w-full text-right tabular-nums">
          <thead><tr><th className="text-left">{tr("Variante","Option")}</th><th>{tr("Accès","Access")}</th>
            <th>{tr("Intimité","Privacy")}</th><th>{tr("Air et lumière","Air and light")}</th></tr></thead>
          <tbody>{report.variants.map((v,i)=><tr key={v.id} className="border-t" style={border}>
            <td className="text-left"><button className="py-2 underline" type="button" aria-pressed={i===index}
              onClick={()=>{if(i!==index)choose(i,false);}}>{tr("Variante ","Option ")}{i+1}</button></td>
            {[[ "FITTING_ACCESS","SWING_COLLISION","APPROACH_SWING"],["ENTRANCE_VIEW","NIGHT_ROUTE"],["DAYLIGHT","AIR_LIGHT"]]
              .map(k=><td key={k[0]}>{v.usage?.filter(w=>k.includes(w.id)).length??"—"}</td>)}
          </tr>)}</tbody>
        </table>
        <Issues items={variant.usage} fr={fr}/>
      </details>}
      <Issues items={variant?.issues} fr={fr}/>
      {ready && <>
        <PlanMetrics variants={report.variants} {...{index,fr}}/>
        {!variant.metrics && Number.isFinite(variant.score) && <p className="text-xs" style={muted}>
          {tr("Fidélité aux surfaces", "Area fit")} · {variant.score.toLocaleString(fr?"fr-FR":"en-GB")}/100
          {" · "}{tr("100 moins les écarts absolus maximal et moyen en %. Ce score mesure uniquement les surfaces.",
            "100 minus the maximum and mean absolute deviations in %. This measures area fit only.")}
        </p>}
        <Comparison variant={variant} fr={fr}/>
        <CourtyardAreas {...{variant,fr}}/>
        <h4 className="font-semibold">{tr("Hypothèses et limites", "Assumptions and limitations")}</h4>
        <p className="text-xs" style={muted}>{tr(
          "Un seul niveau, nord en haut. L’esquisse reste à vérifier par Khaoula avant tout usage technique.",
          "Single level, north up. Khaoula must review the sketch before any technical use.")}</p>
        {!!variant.reasons?.length && <ul className="ml-5 list-disc break-words">
          {variant.reasons.map((message,i) => <li key={i}>{message}</li>)}
        </ul>}
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" data-testid="design-confirm" checked={confirmed}
            onChange={e => choose(index,e.target.checked)}/>
          {tr("Je valide l’interprétation, les hypothèses et les ajustements de cette variante.",
            "I approve the interpretation, assumptions and adjustments for this option.")}
        </label>
      </>}
    </div>}
    <PrimaryBtn testId="design-draw" disabled={busy || !!reason || !ready || !confirmed} onClick={draw}>
      {tr("Tracer l’esquisse 2D", "Draw 2D sketch")}
    </PrimaryBtn>
  </section>;
}
