import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import api from "@/org/lib/api";
import { Issues, matchesPreview, validVariant } from "./ArchitectureStudy";
import { PlanMetrics, CourtyardAreas } from "./PlanMetrics";
import { RevisionAreas, Tradeoffs, minimaPolicy } from "./RevisionAreas";
import { useSheetStyle } from "./SheetStyle";
import StudioPlan, { formatArea } from "./StudioPlan";
import { GhostBtn, PrimaryBtn } from "./kit";
import DirectEdit, { CompareRevision } from "./DirectEdit";

const border = {borderColor:"var(--org-border)"};
const field = {...border,background:"var(--surface)",color:"var(--ink)"};
const muted = {color:"var(--ink-muted)"};

// A reply always recomputes a proposal. It cannot confirm, save or export.
function ClarifyRevision({question, reply, busy, fr}) {
  const [amount, setAmount] = useState("");
  const value = amount.trim().replace(",",".");
  const valid = /^\d{1,3}(?:\.\d{1,2})?$/.test(value) && Number(value)>0;
  return <fieldset className="min-w-0 space-y-2" data-testid="revision-clarification">
    <legend className="font-medium">{question.question}</legend>
    <div className="flex min-w-0 flex-wrap items-center gap-2">
      {question.choices.map(option=><GhostBtn key={option.value} disabled={busy}
        testId={"revision-answer-"+question.key+"-"+option.value} onClick={()=>reply(option)}>
        <span className="min-w-0 break-words">{option.label}</span>
      </GhostBtn>)}
      {question.key.startsWith("delta_") && <>
        <label className="inline-flex min-w-0 items-center gap-1">
          <input className="w-28 rounded-lg border px-2 py-2" data-testid="revision-answer-amount"
            style={field} inputMode="decimal" autoComplete="off" maxLength={6}
            aria-label={fr ? "Variation en m²" : "Area change in m²"} value={amount}
            onChange={e=>setAmount(e.target.value)} disabled={busy}/> m²
        </label>
        <GhostBtn testId="revision-answer-submit" disabled={busy || !valid}
          onClick={()=>reply({value,label:amount.trim()+" m²"})}>
          {fr ? "Vérifier cette réponse" : "Check this answer"}
        </GhostBtn>
      </>}
    </div>
    {question.key.startsWith("delta_") && <p className="text-xs" style={muted}>
      {fr ? "Saisissez une valeur positive à deux décimales maximum." : "Enter a positive value with up to two decimals."}
    </p>}
  </fieldset>;
}

// Compare the same numbered spaces in both plans, even when their display order changes.
function Changes({ source, variant, fr }) {
  const tr = (a,b) => fr ? a : b;
  const hasTargets = !!variant.original_targets?.length;
  const rows = variant.cells.map(c => ({...c, before:source.cells.find(p=>p.number===c.number)?.area,
    original:variant.original_targets?.find(row=>row.number===c.number)?.requested}));
  const delta = (a,b) => (a-b).toLocaleString(fr ? "fr-FR" : "en-GB",
    {minimumFractionDigits:2,maximumFractionDigits:2,signDisplay:"exceptZero"});
  return <div className="min-w-0 space-y-3">
    {!!variant.changes?.length && <ul className="ml-4 list-disc break-words" data-testid="revision-changes">
      {variant.changes.map((s,i) => <li key={i}>{s}</li>)}
    </ul>}
    <div className="overflow-x-auto">
      <table className="w-full text-right text-xs tabular-nums sm:text-sm" data-testid="revision-comparison">
        <caption className="pb-2 text-left font-semibold">{variant.courtyard ? tr("Programme avec patio en m²","Schedule including patio in m²") :
          tr("Surfaces utiles en m²","Net areas in m²")}</caption>
        <thead style={muted}>
          <tr><th className="text-left" scope="col">{tr("Pièce","Room")}</th>
            {hasTargets && <th className="pl-2" scope="col">{tr("Cible initiale","Original target")}</th>}
            <th className="pl-2" scope="col">{tr("Avant","Before")}</th>
            <th className="pl-2" scope="col">{tr("Cible","Target")}</th>
            <th className="pl-2" scope="col">{tr("Après","After")}</th>
            <th className="pl-2" scope="col">{tr("Variation","Change")}</th>
          </tr>
        </thead>
        <tbody>{rows.map(c => <tr key={c.number} className="border-t" style={border}>
          <th scope="row" className="max-w-[11rem] break-words py-2 text-left font-normal">{c.previous_name && <span style={muted}>{c.previous_name} → </span>}{c.name}</th>
          {hasTargets && <td className="pl-2">{Number.isFinite(c.original) ? formatArea(c.original,fr) : "—"}</td>}
          <td className="pl-2">{formatArea(c.before,fr)}</td>
          <td className="pl-2">{formatArea(c.requested,fr)}</td>
          <td className="pl-2 font-medium">{formatArea(c.area,fr)}</td>
          <td className="pl-2">{delta(c.area,c.before)}</td>
        </tr>)}</tbody>
        <tfoot className="border-t font-semibold" style={border}><tr>
          <th className="pt-2 text-left" scope="row">Total</th>
          {hasTargets && <td>{formatArea(variant.original_targets.reduce((n,c)=>n+Number(c.requested),0),fr)}</td>}
          <td>{formatArea(source.area,fr)}</td>
          <td>{formatArea(rows.reduce((n,c)=>n+c.requested,0),fr)}</td>
          <td>{formatArea(variant.area,fr)}</td><td>{delta(variant.area,source.area)}</td>
        </tr></tfoot>
      </table>
    </div>
    <CourtyardAreas {...{variant,fr}}/>
    {!!variant.reasons?.length && <ul className="ml-4 list-disc break-words text-xs" style={muted}>
      {variant.reasons.map((s,i) => <li key={i}>{s}</li>)}
    </ul>}
  </div>;
}

// A proposal belongs to one saved version, language and command. No coordinates
// from the SVG or user-supplied drawing are ever submitted to the server.
export default function PlanRevision({ path, source, sourceId, lang, run, busy, cancel,
  saveDone, openSaved, download, onDisplay, onDirty }) {
  const fr = lang==="fr";
  const tr = (a,b) => fr ? a : b;
  const [command, setCommand] = useState("");
  const [direct, setDirect] = useState(false);
  const [offsets, setOffsets] = useState("");
  const graphical = !source.extended && !source.level && !!source.openings?.length;
  const [locked, setLocked] = useState(source.revision?.locked_rooms || []);
  const [envelope, setEnvelope] = useState(source.revision?.lock_envelope ?? true);
  // Legacy unversioned studies have no revision area policy.
  const supportsPolicy = !!(source.version || source.engine_version);
  const [protect, setProtect] = useState(source.revision?.protect_initial ?? true);
  const [minima, setMinima] = useState(source.revision?.protected_minima || {});
  const {protected_minima,invalid} = minimaPolicy(minima);
  const [tradeoffsAccepted, acceptTradeoffs] = useState(false);
  const [report, setReport] = useState(null);
  const [index, setIndex] = useState(0);
  const [approved, approve] = useState(false);
  const [preview, draw] = useState(null);
  const [before, showBefore] = useState(false);
  const [child, setChild] = useState(null);
  const [warning, warn] = useState("");
  const [turns, setTurns] = useState([]);
  const [release, setRelease] = useState(false);
  const generation = useRef(0);
  const prior = source.revision;
  const focus = source.cells.find(c=>c.number===prior?.focus_room);
  const weakened = [
    ...source.cells.filter(c=>prior?.locked_rooms?.includes(c.number) && !locked.includes(c.number)).map(c=>c.name),
    prior?.lock_envelope && !envelope && tr("Façades","Façades"),
    prior?.protect_initial && !protect && tr("Surfaces initiales","Original areas"),
    ...source.cells.filter(c=>(protected_minima[c.number]||0)<prior?.protected_minima?.[c.number])
      .map(c=>tr("Minimum de ","Minimum for ")+c.name),
  ].filter(Boolean);
  const answers = list => Object.fromEntries(list.map(t=>[t.key,t.value]));
  const input = useRef(null);
  useEffect(() => { input.current?.focus(); }, []);
  const variant = report?.variants?.[index];
  const ready = validVariant(report,index) &&
    variant.cells.length===source.cells.length && new Set(variant.cells.map(c=>c.number)).size===source.cells.length &&
    variant.cells.every(c => c.name?.trim() && source.cells.some(row=>row.number===c.number &&
      row.name===(c.previous_name ?? c.name) && (row.name===c.name || !locked.includes(row.number))) &&
      Number.isFinite(c.requested) && Number.isFinite(c.area));
  const request = {source_id:sourceId, instruction:direct ? offsets : command.trim(), locked_rooms:locked,
    lock_envelope:envelope, lang,
    ...(turns.length ? {answers:answers(turns)} : {}),
    ...(weakened.length && release ? {release_protections:true} : {}),
    ...(supportsPolicy ? {protect_initial:protect,protected_minima} : {})};
  const needsTradeoffs = !!variant?.tradeoffs?.length;
  const accepted = ready && approved && (!needsTradeoffs || tradeoffsAccepted) && !invalid.length ?
    {...request, token:report.token, variant:variant.id, confirmed:true,
      ...(needsTradeoffs ? {accept_tradeoffs:true} : {})} : null;
  const displayed = before || !preview ? source : preview;
  const sheet = useSheetStyle(displayed,"revision",busy);
  const bedroom = source.cells.find(c=>c.role==="bedroom");
  const living = source.cells.find(c=>c.role==="living");
  const entry = source.cells.find(c=>c.role==="entry");
  const room = bedroom || living;
  const article = /^chambre\b/i.test(room?.name) ? "la " : /^(séjour|salon)\b/i.test(room?.name) ? "le " : "";
  const toOffice = [...source.cells].reverse().find(c=>c.role==="bedroom" && !locked.includes(c.number));
  const kitchen = source.cells.find(c=>c.role==="kitchen" && !locked.includes(c.number));
  const suggested = supportsPolicy ? [
    toOffice && tr("Transforme "+(/^chambre\b/i.test(toOffice.name)?"la ":"")+toOffice.name+" en bureau",
      "Convert "+toOffice.name+" into an office"),
    kitchen && tr("Déplace la cuisine près du jardin au sud", "Move the kitchen near the garden to the south"),
  ].filter(Boolean) : [];
  const storageRoom = entry || bedroom || living ||
    source.cells.find(c=>!["bath","wc","corridor","patio"].includes(c.role));
  const examples = source.extended ? [
    storageRoom && tr("Ajoute un placard dans "+storageRoom.name, "Add a wardrobe in "+storageRoom.name),
    tr("Verrouille les façades", "Lock the envelope"),
  ].filter(Boolean) : [
    room && tr("Ajoute une fenêtre dans "+article+room.name, "Add a window in "+room.name),
    tr("Optimise les circulations", "Optimize circulation"),
    tr("Propose trois variantes", "Propose three variants"),
    supportsPolicy && entry && tr("Ajoute un placard dans l’entrée","Add a wardrobe in the entry"),
    supportsPolicy && bedroom && tr(
      "Agrandis "+article+room.name+" de 1 m² et ajoute un dressing dans "+article+room.name,
      "Increase "+room.name+" by 1 m² and add a wardrobe in "+room.name),
  ].filter(Boolean);

  function clearPreview() {
    draw(null); showBefore(false); setChild(null); warn(""); onDisplay(null);
  }
  function reset() {
    clearPreview(); setReport(null); setIndex(0); approve(false); acceptTradeoffs(false);
  }
  function change(fn) {
    generation.current++;
    setTurns([]); setRelease(false);
    reset(); onDirty(true); fn();
  }
  function propose(next=turns) {
    if (!request.instruction || busy || invalid.length) return;
    run(async () => {
      reset();
      const seq = ++generation.current;
      const payload = {...request};
      if (next.length) payload.answers=answers(next);
      else delete payload.answers;
      setTurns(next);
      const {data} = await api.post(path+"/revision/propose",payload);
      if (generation.current!==seq) return;
      setReport(data);
    });
  }
  function reply(option) {
    const question = report.clarification;
    propose([...turns,{key:question.key,question:question.question,...option}]);
  }
  function checkPreview() {
    if (!accepted || busy) return;
    run(async () => {
      let data;
      const seq=generation.current;
      try {
        ({data} = await api.post(path+"/revision/preview",accepted));
      } catch (error) {
        if (seq===generation.current && [409,422].includes(error.response?.status)) reset();
        throw error;
      }
      if (seq!==generation.current) return;
      if (!matchesPreview(data, source, variant) || data.id!==variant.id ||
          data.revision?.parent_id!==sourceId || data.revision.instruction!==request.instruction ||
          JSON.stringify(data.revision.tradeoffs || [])!==JSON.stringify(variant.tradeoffs || [])) {
        reset();
        warn(tr("La version reçue diffère de la proposition validée. Relancez la vérification.",
          "The returned version differs from your approval. Check the request again."));
        return;
      }
      draw(data); onDisplay(data);
    });
  }
  function save() {
    if (!accepted || !preview || child || busy) return;
    run(async () => {
      const {data} = await api.post(path+"/revision/save",accepted);
      if (!data.id || data.id===sourceId) throw new Error("Invalid revision ID");
      setChild(data.id); onDirty(false); await saveDone();
    });
  }
  function swap() {
    showBefore(!before); onDisplay(before ? preview : null);
  }
  const version = source.revision?.number || 0;
  return <section className="min-w-0 space-y-4" data-testid="revision-editor">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-semibold">{tr("Modifier cette esquisse","Edit this sketch")}</h3>
      <GhostBtn testId="revision-cancel" onClick={cancel}>{tr("Revenir à l’étude","Return to study")}</GhostBtn>
    </div>
    <p style={muted} className="text-xs">{version ? tr("Révision ","Revision ")+version : tr("Étude initiale","Original study")}
      {" · "}{formatArea(source.area,fr)} m². {tr("Chaque modification enregistrée crée une nouvelle version. La source reste intacte.",
        "Each saved change creates a new version. The source stays intact.")}</p>
    {graphical && <>
      <GhostBtn testId="direct-toggle" onClick={()=>change(()=>setDirect(!direct))}>
        {direct ? tr("Revenir aux consignes","Return to instructions") : tr("Déplacer sur le plan","Move on plan")}
      </GhostBtn>
      <div hidden={!direct}>
        <DirectEdit {...{source,locked,envelope,fr,busy}} onDraft={value=>change(()=>setOffsets(value))}/>
      </div>
    </>}
    {!direct && <>
    {prior?.instruction && <p className="break-words text-xs" style={muted} data-testid="revision-context">
      {tr("Dernière demande · ","Last request · ")}{prior.instruction}
      {focus && <span className="block font-medium">{tr("Pièce de référence · ","Current room · ")}{focus.name}</span>}
    </p>}
    <label className="block space-y-1">
      <span>{tr("Quelle modification souhaitez-vous ?","What would you like to change?")}</span>
      <textarea ref={input} className="w-full min-w-0 rounded-lg border px-3 py-2" rows={2}
        data-testid="revision-instruction" style={field} value={command} maxLength={240}
        onChange={e => change(()=>setCommand(e.target.value))}
        placeholder={source.extended ? examples[0] : tr("Agrandis le séjour de 1 m² sans modifier la surface totale",
          "Increase the living room by 1 m² without changing the total area")}/>
    </label>
    {supportsPolicy && <p className="text-xs" style={muted}>
      {source.extended ? tr(
        "Vérifiez le changement d’usage ou de position proposé. Pour redimensionner les pièces, reprenez le programme.",
        "Check the proposed room use or relocation. To resize rooms, edit the brief.") :
        tr("Utilisez « puis » pour enchaîner les demandes. Exemple · Transfère 0,10 m² de la cuisine au séjour.",
        "Join requests with “then”. Example · Transfer 0.10 sqm from the kitchen to the living room.")}
    </p>}
    {supportsPolicy && kitchen && <p className="text-xs" style={muted}>{tr(
      "Si la cuisine doit donner sur le jardin, précisez le côté du jardin. Les réseaux restent à étudier.",
      "For a garden-facing kitchen, specify the garden side. Services still need review.")}</p>}
    <div className="flex min-w-0 flex-wrap gap-2 text-xs">
      {focus && !source.extended && !locked.includes(focus.number) && <GhostBtn testId="revision-follow-up"
        onClick={()=>change(()=>setCommand(tr("Agrandis cette pièce","Increase this room")))}>
        <span className="min-w-0 break-words">{tr("Agrandir · ","Increase · ")}{focus.name}</span>
      </GhostBtn>}
      {suggested.map((s,i)=><GhostBtn key={s} testId={"revision-advanced-"+i}
        onClick={()=>change(()=>setCommand(s))}><span className="min-w-0 break-words">{s}</span></GhostBtn>)}
      {examples.map((s,i)=><GhostBtn key={i} testId={"revision-example-"+i}
        onClick={()=>change(()=>setCommand(s))}><span className="min-w-0 break-words">{s}</span></GhostBtn>)}
    </div>
    </>}
    <fieldset className="min-w-0 space-y-2 rounded-lg border p-3" style={border}>
      <legend className="px-1 font-semibold">{tr("Éléments à verrouiller","Lock in place")}</legend>
      <label className="flex items-start gap-2">
        <input type="checkbox" data-testid="revision-lock-envelope" checked={envelope}
          onChange={e=>change(()=>setEnvelope(e.target.checked))}/>
        {tr("Enveloppe et ouvertures de façade","Envelope and façade openings")}
      </label>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {source.cells.map(c=><label key={c.number} className="flex min-w-0 items-start gap-2">
          <input type="checkbox" data-testid={"revision-lock-"+c.number} checked={locked.includes(c.number)}
            onChange={e=>change(()=>setLocked(e.target.checked ? [...locked,c.number].sort((a,b)=>a-b) :
              locked.filter(n=>n!==c.number)))}/>
          <span className="min-w-0 break-words">{String(c.number).padStart(2,"0")} · {c.name}</span>
        </label>)}
      </div>
      <p style={muted} className="text-xs">{source.extended ? tr(
        "Décochez la pièce avant d’y ajouter un rangement.", "Unlock a room before adding storage.") : tr(
        "Décochez les éléments à libérer, y compris ceux verrouillés par une consigne précédente. Pour ajouter une fenêtre, décochez l’enveloppe et la pièce concernée.",
        "Untick items to release them, including locks from earlier instructions. To add a window, untick the envelope and the room concerned.")}</p>
    </fieldset>
    {supportsPolicy && <RevisionAreas {...{source,fr,protect,minima,invalid}}
      setProtect={next=>change(()=>setProtect(next))} setMinima={next=>change(()=>setMinima(next))}/>}
    {!!weakened.length && <div className="space-y-1">
      <label className="flex items-start gap-2">
        <input type="checkbox" checked={release} data-testid="revision-release"
          onChange={e=>change(()=>setRelease(e.target.checked))}/>
        <span className="min-w-0 break-words">{tr("J’autorise la levée des protections indiquées · ",
          "I authorise releasing these protections · ")}{weakened.join(", ")}</span>
      </label>
      {!release && <p className="text-xs" style={muted}>{tr(
        "Sans cet accord, les protections enregistrées restent en vigueur.",
        "Until you agree, previously saved protections remain in force.")}</p>}
    </div>}
    {!!turns.length && <div className="space-y-2 break-words text-xs" data-testid="revision-turns">
      {turns.map(t=><p key={t.key}>{t.question} <strong>{t.label}</strong></p>)}
      <GhostBtn testId="revision-back" disabled={busy} onClick={()=>propose(turns.slice(0,-1))}>
        {tr("Modifier la dernière réponse","Change the last answer")}
      </GhostBtn>
    </div>}
    <PrimaryBtn testId="revision-propose" disabled={busy || !request.instruction || !!invalid.length} onClick={()=>propose()}>
      {tr("Vérifier la modification","Check the change")}
    </PrimaryBtn>
    {warning && <p role="alert" style={{color:"var(--danger)"}}>{warning}</p>}
    {report && <div data-testid="revision-report" className="min-w-0 space-y-3 rounded-lg border p-3" style={border}>
      <h4 role="status" className="font-semibold">{report.clarification ?
        tr("Une précision avant de continuer","One detail before continuing") : ready ? tr("Comparer avant de tracer","Compare before drawing") :
        tr("Modification bloquée. L’étude est conservée.","Change blocked. Your study is preserved.")}</h4>
      {report.clarification ?
        <ClarifyRevision key={report.clarification.key} question={report.clarification} {...{reply,busy,fr}}/> :
        <Issues items={report.issues} fr={fr}/>}
      {!!report.variants?.length && <fieldset className="flex min-w-0 flex-wrap gap-2">
        <legend className="sr-only">{tr("Variantes","Options")}</legend>
        {report.variants.map((v,i)=><label key={v.id} className="flex items-center gap-2 rounded-lg border px-3 py-2"
          style={index===i ? {borderColor:"var(--org-accent)"} : border}>
          <input type="radio" data-testid={"revision-variant-"+i} checked={index===i}
            onChange={()=>{clearPreview();setIndex(i);approve(false);acceptTradeoffs(false);}}/>
          {tr("Variante ","Option ")}{i+1} · {formatArea(v.area,fr)} m²
        </label>)}
      </fieldset>}
      <Issues items={variant?.issues} fr={fr}/>
      {ready && <>
        <PlanMetrics variants={report.variants} {...{index,fr}} testId="revision-metrics"/>
        <Changes {...{source,variant,fr}}/>
        {needsTradeoffs && <>
          <Tradeoffs items={variant.tradeoffs} fr={fr}/>
          <label className="flex items-start gap-2">
            <input type="checkbox" data-testid="revision-accept-tradeoffs" checked={tradeoffsAccepted}
              onChange={e=>{clearPreview();acceptTradeoffs(e.target.checked);}}/>
            {tr("J’accepte ces écarts par rapport aux surfaces initiales.",
              "I accept these differences from the original room areas.")}
          </label>
        </>}
        <label className="flex items-start gap-2">
          <input type="checkbox" data-testid="revision-confirm" checked={approved}
            onChange={e=>{clearPreview();approve(e.target.checked);}}/>
          {tr("Je valide cette modification, les surfaces et les verrous indiqués.",
            "I approve the change, room areas and locks shown.")}
        </label>
        {!preview && <PrimaryBtn testId="revision-preview" disabled={busy || !accepted} onClick={checkPreview}>
          {tr("Tracer la version modifiée","Draw the revised sketch")}
        </PrimaryBtn>}
      </>}
    </div>}
    <div className="min-w-0 space-y-3" data-testid={preview ? "revision-result" : "revision-source"}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-semibold">{displayed===source ? tr("Avant · source enregistrée","Before · saved source") :
          tr("Après · révision ","After · revision ")+preview.revision.number}</h4>
        {preview && <GhostBtn testId="revision-compare" onClick={swap}>{before ?
          tr("Voir la modification","Show the revision") : tr("Revoir la source","Show the source")}</GhostBtn>}
      </div>
      {preview && !before && <CompareRevision source={source} plan={preview} fr={fr}/>}
      <StudioPlan key={displayed===source ? "source":"result"} plan={displayed} fr={fr} sheet={sheet}/>
      {accepted && preview && !before && <>
        <Issues items={preview.issues} fr={fr}/>
        <div className="flex min-w-0 flex-wrap gap-2">
          {child ? <PrimaryBtn testId="revision-open-saved" disabled={busy} onClick={()=>openSaved(child)}>
            {tr("Ouvrir la version enregistrée","Open saved version")}
          </PrimaryBtn> : <PrimaryBtn testId="revision-save" disabled={busy} onClick={save}>
            {tr("Enregistrer cette version","Save this version")}
          </PrimaryBtn>}
          {["pdf","dxf","png","ifc"].map(fmt=><GhostBtn key={fmt} testId={"revision-"+fmt}
            onClick={()=>download(fmt,accepted,sheet.selected)}><Download size={14}/>{fmt.toUpperCase()}</GhostBtn>)}
        </div>
        <p className="text-xs" style={muted}>{tr("IFC4 d’étude · hauteur d’étage supposée de 3 m.", "Conceptual IFC4 · assumed storey height of 3 m.")}</p>
        {child && <p role="status" data-testid="revision-saved">{tr("Version enregistrée. Ouvrez-la pour poursuivre les modifications.",
          "Version saved. Open it to make further changes.")}</p>}
      </>}
    </div>
  </section>;
}
