import { useState } from "react";
import { dimensions } from "./ArchitectureStudy";
import { PrimaryBtn } from "./kit";

const border = {borderColor:"var(--org-border)"};
const muted = {color:"var(--ink-muted)"};
const separator = "\n\n↳ ";

// Keep blank areas and dimensions open for the next answer. An invalid edit
// must never look like an empty field and silently disappear during parsing.
function context(draft, tr) {
  const envelope = dimensions(draft);
  const malformed = Object.entries(envelope).some(([key, metres]) =>
    metres == null && String(draft[key] ?? "").trim());
  if (malformed) return {error: tr("Corrigez les dimensions saisies ou videz les champs à préciser.",
    "Correct the dimensions, or clear fields to specify them in your answer.")};
  const rooms = draft.rooms.map(({name, group, count, area}) => ({
    name, group, count:Number(count), area:area == null || area==="" ? null : Number(area),
  }));
  const bad = rooms.findIndex(r => !r.name.trim() || !Number.isInteger(r.count) || r.count < 1 || r.count > 30 ||
    (r.area != null && (!(r.area>0) || r.area>10000 || Math.abs(Math.round(r.area*100)-r.area*100)>1e-7)));
  if (bad >= 0) return {error: tr("Vérifiez la ligne ", "Check row ")+(bad+1)+
    tr(" du tableau. La surface peut rester vide.", " of the room list. You can leave the area blank.")};
  return {rooms,envelope};
}

export function BriefHistory({text, fr, revision=false}) {
  const [original, ...answers] = text.split(separator);
  if (!answers.length && !revision) return null;
  return <details open={revision || undefined} className="min-w-0 break-words" data-testid="dialogue-history">
    <summary className="cursor-pointer text-xs font-medium">
      {answers.length ? (fr ? "Programme initial et précisions" : "Original brief and replies")+" ("+answers.length+")"
        : (fr ? "Demande initiale" : "Original brief")}
    </summary>
    <p className="mt-2 whitespace-pre-wrap text-xs" style={muted}>{original}</p>
    <ol className="mt-2 ml-5 list-decimal space-y-1 text-xs">
      {answers.map((answer,i)=><li key={i} className="whitespace-pre-wrap">{answer}</li>)}
    </ol>
  </details>;
}

// The form holds authoritative quantities and dimensions, while text keeps the
// conversation for saved studies. Replies stay local until explicitly submitted.
export default function PlanDialogue({ fr, draft, dialogue, busy, send, onDirty }) {
  const tr = (a,b) => fr ? a : b;
  const [answer, write] = useState("");
  const [error, warn] = useState("");
  const {questions:prompted=[], corrections=[], levels=[], scope} = dialogue || {};
  const {text} = draft;
  const message = answer.trim();
  const turns = text.split(separator).length-1;
  const form = context(draft,tr);
  // A question answered in the table must also disappear. Keep unresolved
  // instructions until the server has interpreted the updated brief.
  const envelope = dimensions(draft);
  const questions = prompted.filter(({id})=>{
    if (Object.hasOwn(envelope,id)) return !envelope[id];
    if (id==="rooms") return !draft.rooms.some(r=>r.name.trim());
    if (id?.startsWith("area:")) return draft.rooms.some(r=>r.name===id.slice(5) && !(Number(r.area)>0));
    return true;
  });
  const reason = turns>=10 ? tr("Dix précisions enregistrées. Modifiez le programme puis relancez l’analyse.",
    "You have used all ten replies. Edit the brief and analyse it again.") :
    text.trim().length+separator.length+message.length>4000 ?
      tr("Réduisez le programme ou la réponse pour rester sous 4 000 caractères.",
        "Shorten the brief or your answer to keep the total within 4,000 characters.") :
      message && form.error;
  const disabled = busy || !message || !!reason;
  function submit() {
    if (disabled) return;
    warn("");
    send({...form,reply:message},warn);
  }
  return <section data-testid="design-dialogue" className="min-w-0 space-y-3 rounded-lg border p-3" style={border}>
    <BriefHistory text={text} fr={fr}/>
    <div className="space-y-2" aria-live="polite">
      {!!corrections.length && <div data-testid="dialogue-corrections" className="space-y-1">
        <h4 className="font-semibold">{tr("Corrections à relire","Check these corrections")}</h4>
        <ul className="ml-4 list-disc text-xs">{corrections.map((row,i)=><li key={i}>{row}</li>)}</ul>
      </div>}
      {levels.length>1 && <div data-testid="dialogue-levels" className="space-y-1">
        <h4 className="font-semibold">{tr("Programme par niveau","Rooms by floor")}</h4>
        {levels.map((floor,i)=><p key={i}>
          <strong>{floor.label}</strong> · {floor.rooms.join(", ") || tr("Pièces à préciser","Rooms to specify")}
        </p>)}
        <p className="text-xs" style={muted}>{tr(
          "Cette répartition prépare l’étude. Étudiez chaque niveau séparément avant de tracer.",
          "This breakdown is for planning. Study one floor at a time before drawing.")}</p>
      </div>}
      {!!scope && <p className="text-xs" style={muted}>{scope}</p>}
      {!!questions.length && <div data-testid="dialogue-questions" className="space-y-2">
        <h4 className="font-semibold">{tr("Précisions demandées","A few details to clarify")}</h4>
        {questions.map((q,i)=><div key={q.id || i} className="border-l-2 pl-3" style={{borderColor:"var(--org-accent)"}}>
          <p>{q.message}</p>
          {q.hint && <p style={muted} className="text-xs">{q.hint}</p>}
        </div>)}
      </div>}
    </div>
    <label className="block space-y-1">
      <span>{questions.length ? tr("Votre réponse","Your answer") :
        tr("Compléter ou corriger le programme","Add to or correct the brief")}</span>
      <textarea data-testid="dialogue-answer" className="w-full min-w-0 rounded-lg border px-2 py-2"
        style={{...border,background:"var(--surface)",color:"var(--ink)"}} rows={2} maxLength={500}
        value={answer} onChange={e=>{write(e.target.value); warn(""); onDirty(true);}}
        onKeyDown={e=>{if (e.key==="Enter" && (e.ctrlKey || e.metaKey) && !e.nativeEvent.isComposing) {
          e.preventDefault(); submit();
        }}}
        placeholder={questions[0]?.hint || tr("Passe le séjour à 20 m²","Set the living room to 20 m²")}/>
    </label>
    {reason || error ? <p role="alert" data-testid="dialogue-error" style={{color:"var(--danger)"}}>{reason || error}</p> :
      <p className="text-xs" style={muted}>{tr(
        "Précisez la pièce ou la dimension. La réponse sera ajoutée au programme après vérification et annulera le dessin en cours.",
        "Name the room or dimension. Applying your reply adds it to the brief and clears the current preview.")}</p>}
    <div className="flex flex-wrap items-center justify-between gap-2">
      <PrimaryBtn disabled={disabled} testId="dialogue-send" onClick={submit}>
        {tr("Mettre à jour le programme","Update the brief")}
      </PrimaryBtn>
      <span className="text-xs tabular-nums" style={muted}>{answer.length}/500</span>
    </div>
  </section>;
}
