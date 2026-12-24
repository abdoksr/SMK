import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Plus, X } from "lucide-react";
import { useLang } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import ArchicadBridge from "./ArchicadBridge";
import ZoneDiagram, { families } from "./ZoneDiagram";
import StudioPlan, { Envelope, formatArea } from "./StudioPlan";
import { PrimaryBtn, GhostBtn } from "./kit";

const border = { borderColor: "var(--org-border)" };
const field = { ...border, background: "var(--surface)", color: "var(--ink)" };
const muted = { color: "var(--ink-muted)" };
const box = "min-w-0 w-full rounded-lg border px-2 py-2 text-sm";
const initial = { text: "", width: "", rooms: [], grouped: true, layout: "horizontal" };

// Axios returns the error as a Blob when an export was requested.
async function validationDetail(data) {
  if (data instanceof Blob && data.size < 65536) {
    try { data = JSON.parse(await data.text()); }
    catch { return ""; }
  }
  return typeof data?.detail === "string" ? data.detail : "";
}

function RoomRow({ r, i, update, remove, fr }) {
  return <div className="grid min-w-0 grid-cols-[1fr_1fr_auto] items-end gap-2 sm:grid-cols-[2fr_1.4fr_.7fr_1fr_auto]">
    <label className="col-span-2 min-w-0 sm:col-span-1">{fr ? "Pièce" : "Room"}
      <input className={box} style={field} data-testid={"room-name-"+i} value={r.name} maxLength={64} onChange={e => update({name:e.target.value})}/></label>
    <button type="button" className="p-3 sm:order-last" aria-label={(fr ? "Retirer la ligne " : "Remove row ")+(i+1)}
      onClick={remove}><X size={15}/></button>
    <label className="col-span-3 min-w-0 sm:col-span-1">{fr ? "Famille" : "Group"}
      <select value={r.group} className={box} style={field} onChange={e => update({group:e.target.value})}>
        {Object.entries(families).map(([k,v]) => <option key={k} value={k}>{v[fr?0:1]}</option>)}
      </select></label>
    <label className="min-w-0">{fr ? "Nombre" : "Count"}
      <input type="number" min="1" max="30" data-testid={"room-count-"+i} value={r.count} className={box} style={field}
        onChange={e => update({count:e.target.value})}/></label>
    <label className="col-span-2 min-w-0 sm:col-span-1">{fr ? "m² par pièce" : "m² per room"}
      <input type="number" min=".01" step=".01" max="10000" className={box} style={field} data-testid={"room-area-"+i}
        value={r.area ?? ""} placeholder={fr ? "À préciser" : "Required"} onChange={e => update({area:e.target.value})}/></label>
  </div>;
}

export default function DesignStudy({ id, tasks = [] }) {
  const { lang } = useLang();
  const fr = lang === "fr";
  const tr = (a,b) => fr ? a : b;
  const path = "/projects/" + id + "/design";
  const [draft, set] = useState(initial);
  const [analysis, review] = useState(null);
  const [plan, show] = useState(null);
  const [accepted, accept] = useState(false);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [notice, notify] = useState("");
  const [dirty, mark] = useState(false);
  const gate = useRef(false);
  const history = useQuery({ queryKey: ["design-studies", id], queryFn: async () =>
    (await api.get(path + "/history")).data.items, retry: false, gcTime: 0 });
  const { text, rooms, width, layout, grouped, studio } = draft;
  const studioPlan = plan?.kind === "studio";
  const adjusted = studioPlan && Number(plan.area)!==Number(plan.requested_area);
  const needsConsent = adjusted && !accepted;
  const needsAnalysis = studio && !analysis?.studio;
  const count = rooms.reduce((n,r) => n+Number(r.count),0);
  const incomplete = !rooms.length || count > 30 || rooms.some(r => !r.name.trim() ||
    r.area == null || Number(r.area) <= 0 || Number(r.area)>10000 || !Number.isInteger(Number(r.count)) || Number(r.count)<1);
  const total = rooms.reduce((n,r) => n+Math.round(Number(r.area)*100)*Number(r.count),0)/100;
  const example = tr("Salon 24 m², cuisine 12 m², 2 chambres de 14 m² chacune, salle de bains 6 m². Prévoir un accès au jardin.",
    "Living room 24 m², kitchen 12 m², 2 bedrooms of 14 m² each, bathroom 6 m². Allow garden access.");
  const confirmReplace = () => window.confirm(tr("Remplacer la saisie en cours ? Les études enregistrées restent disponibles.",
    "Replace current input? Saved studies will remain available."));
  function update(patch) {
    set({ ...draft, ...patch });
    if ("text" in patch) review(null);
    accept(false); mark(true); show(null); notify(""); fail("");
  }
  function replaceText(value) {
    if ((rooms.length || text.trim()) && !confirmReplace()) return;
    update({ text: value, rooms: [], studio: undefined, width: "" });
  }
  async function run(fn) {
    if (gate.current) return;
    gate.current = true;
    fail(""); notify(""); wait(true);
    try { await fn(); }
    catch (e) {
      fail(e.response?.status === 422 ? await validationDetail(e.response.data) || tr("Vérifiez les surfaces et la largeur en mètres, avec deux décimales maximum. Limite de 30 pièces.",
        "Check the areas and width in metres, up to two decimal places. Maximum 30 rooms.") :
        e.response?.status === 409 ? tr("Ce projet est archivé.", "This project is archived.") :
        tr("Action impossible. Votre saisie est conservée. Réessayez.", "Could not complete this action. Your input is still here. Try again."));
    } finally { gate.current = false; wait(false); }
  }
  function interpret() {
    if (rooms.length && !confirmReplace()) return;
    run(async () => {
      const { data } = await api.post(path + "/analyse", { text, lang });
      update({ rooms: data.rooms, studio: data.studio || undefined,
        width: data.studio ? data.envelope.width : studio ? "" : width });
      // Older servers return only notes. Newer ones also copy constraints into
      // notes for older clients, so show each constraint just once here.
      const constraints = data.constraints ?? [];
      review({ ...data, constraints, notes: data.notes.filter(note => !constraints.includes(note)) });
      if (!data.rooms.length) notify(tr("Aucune pièce reconnue. Précisez les surfaces ou ajoutez les lignes à la main.",
        "No room detected. Specify the areas or add rows manually."));
    });
  }
  const payload = { ...draft, lang, rooms: rooms.map(r => ({ ...r, count: Number(r.count) })) };
  // Approval belongs to this preview only, never to a draft or a restored study.
  const approvedPayload = adjusted && accepted ? { ...payload, accepted_area: plan.area } : payload;
  function draw() {
    run(async () => {
      accept(false); show(null);
      const { data } = await api.post(path + "/preview", payload);
      if (studio && data.kind !== "studio") {
        fail(tr("Le serveur n’a pas renvoyé l’esquisse demandée. Relancez l’analyse.",
          "The server did not return the requested sketch. Analyse the brief again."));
        return;
      }
      show(data);
    });
  }
  function reopen(key) {
    if (!key || (dirty && !confirmReplace())) return;
    run(async () => {
      const {data} = await api.get(path + "/history/" + key);
      const form = { ...data.study };
      delete form.accepted_area;
      set(form); show(data.plan); accept(false); mark(false);
      review(data.plan.kind === "studio" ? { studio:true, envelope:data.plan.envelope,
        constraints:[], notes:[], instructions:[] } : null);
      notify(tr("Étude rechargée. Les modifications formeront une nouvelle variante.", "Study loaded. Edits will create a new variant."));
    });
  }
  function download(fmt) {
    if (needsConsent) return;
    run(async () => {
      const {data} = await api.post(path + "/export/" + fmt, approvedPayload, { responseType: "blob" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(data); link.download = (studioPlan ? "SMK-STUDIO-2D." : "SMK-ETUDE-2D.") + fmt;
      link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    });
  }
  return <div className="space-y-4 text-sm" style={{ color: "var(--ink)" }}>
    <fieldset disabled={busy} className="min-w-0 space-y-4 rounded-[10px] border p-4" style={field}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">{tr("Assistant plans", "Plan assistant")}</h2>
        {!!history.data?.length && <select data-testid="design-history" className="max-w-full rounded-lg border p-2" style={field}
          value="" onChange={e => reopen(e.target.value)}>
          <option value="">{tr("Études enregistrées", "Saved studies")} ({history.data.length})</option>
          {history.data.map((r,i) => <option key={r.id} value={r.id}>{history.data.length-i} · {new Date(r.created).toLocaleDateString(fr ? "fr-MA" : "en-GB")} · {r.area} m² · {r.count} {tr("espaces", "rooms")}</option>)}
        </select>}
        {history.isError && <GhostBtn onClick={() => history.refetch()}>{tr("Recharger les études", "Reload studies")}</GhostBtn>}
      </div>
      <p style={muted}>{tr("Décrivez les pièces et leurs surfaces par niveau. SMK classe les espaces sur le serveur du studio, sans service d’IA externe.",
        "Describe one level at a time, including room areas. The studio server classifies spaces without external AI services.")}</p>
      <div className="flex flex-wrap items-center gap-3">
        <GhostBtn testId="design-example" onClick={() => replaceText(example)}>{tr("Essayer un exemple", "Try an example")}</GhostBtn>
        {!!tasks.length && <select value="" className="max-w-full rounded-lg border p-2" style={field} data-testid="design-task"
          onChange={e => {const t = tasks.find(row => row.id === e.target.value); if (t) replaceText([t.title,t.description].filter(Boolean).join("\n"));}}>
          <option value="">{tr("Reprendre une tâche", "Use a task")}</option>
          {tasks.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}
        </select>}
      </div>
      <label className="block space-y-1"><span>{tr("Programme ou consigne", "Brief or instructions")}</span>
        <textarea className={box} style={field} maxLength={4000} rows={3} placeholder={example} data-testid="design-text"
          value={text} onChange={e => update({text:e.target.value})} /></label>
      {text.length>4000 && <p role="alert">{tr("Limitez le texte à 4 000 caractères.", "Please keep the text within 4,000 characters.")}</p>}
      <PrimaryBtn testId="design-analyse" disabled={!text.trim() || text.length>4000 || busy} onClick={interpret}>
        {tr("Analyser le programme", "Analyse brief")}</PrimaryBtn>
      {analysis && <aside className="space-y-2 break-words">
        {analysis.envelope && <Envelope envelope={analysis.envelope} fr={fr}/>}
        {!!analysis.constraints.length && <div data-testid="design-constraints">
          <strong>{tr("Contraintes du programme", "Brief constraints")}</strong>
          <ul className="ml-5 list-disc">{analysis.constraints.map(line => <li key={line}>{line}</li>)}</ul>
        </div>}
        {!!analysis.notes.length && <div style={{color:"var(--org-accent)"}}><strong>{tr("Points à vérifier", "Details to review")}</strong>
          <ul className="ml-5 list-disc">{analysis.notes.map((n,i) => <li key={i}>{n}</li>)}</ul></div>}
        {!!analysis.instructions.length && <details>
          <summary className="cursor-pointer">{tr("Consignes de dessin extraites", "Extracted drawing instructions")}</summary>
          <ul className="ml-5 mt-2 list-disc">{analysis.instructions.map((n,i) => <li key={i}>{n}</li>)}</ul>
        </details>}
      </aside>}
      {rooms.length>0 && <>
        <h3 className="border-t pt-4 font-semibold" style={border}>{tr("Vérifier les surfaces", "Review areas")}</h3>
        <p className="text-xs" style={muted}>{studio ? tr(
          "Vérifiez les quatre espaces et leurs surfaces. Si vous modifiez la consigne, relancez l’analyse.",
          "Check the four rooms and their areas. If you edit the brief, analyse it again."
        ) : tr("Corrigez les quantités et les familles avant de tracer. Après modification de la consigne, relancez l’analyse ou ajustez ce tableau.",
          "Check quantities and groups before drawing. If you edit the brief, analyse it again or manually update the table.")}</p>
        {rooms.map((r,i) => <RoomRow key={i} {...{r,i,fr}}
          remove={() => update({rooms:rooms.filter((_,j) => i!==j)})}
          update={patch => update({rooms:rooms.map((row,j) => i===j ? {...row,...patch}:row)})}/>)}
      </>}
      <div className="flex flex-wrap items-center justify-between gap-2">
        {rooms.length<30 && <GhostBtn testId="design-add" onClick={() => update({rooms:[...rooms,{name:"",group:"other",count:1,area:""}]})}>
          <Plus size={14}/>{tr("Ajouter une pièce", "Add a room")}</GhostBtn>}
        {!!rooms.length && <strong data-testid="design-total">{incomplete ? tr("À compléter · 30 pièces maximum", "Incomplete · up to 30 rooms") :
          count + tr(" pièces · ", " rooms · ") + total + " m²"}</strong>}
      </div>
      {!!rooms.length && <>
        {(analysis?.studio || studio) && <label className="flex items-center gap-2">
          <input type="checkbox" data-testid="design-studio" checked={!!studio}
            onChange={e => update({studio:e.target.checked, width:e.target.checked ? analysis.envelope.width : width})}/>
          {tr("Générer l’esquisse du studio dans l’enveloppe indiquée", "Generate the studio sketch within the given envelope")}
        </label>}
        {studio ? <p className="text-xs" data-testid="design-scope" style={muted}>
          {needsAnalysis ? tr("Consigne modifiée. Relancez l’analyse avant de tracer l’esquisse.",
            "Brief changed. Analyse it again before drawing.") : tr(
            "Les murs, les cloisons et les seuils réduisent la surface disponible. Vérifiez les surfaces obtenues avant l’export.",
            "Walls, partitions and thresholds reduce the available area. Check the resulting areas before exporting.")}
        </p> : <>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>{tr("Largeur du schéma (m)", "Diagram width (m)")}
            <input type="number" min=".01" max="1000" step=".01" data-testid="design-width" className={box} style={field}
              value={width} onChange={e => update({width:e.target.value})}/></label>
          <label>{tr("Disposition", "Layout")}
            <select className={box} style={field} data-testid="design-layout" value={layout} onChange={e => update({layout:e.target.value})}>
              <option value="horizontal">{tr("Par rangées", "Rows")}</option><option value="vertical">{tr("Par colonnes", "Columns")}</option>
            </select></label>
        </div>
        <label className="flex items-center gap-2"><input type="checkbox" checked={grouped} onChange={e => update({grouped:e.target.checked})}/>
          {tr("Regrouper les usages similaires", "Group similar uses")}</label>
        <p className="text-xs" style={muted} data-testid="design-scope">
          {tr("Ce schéma et ses exports répartissent les surfaces selon la largeur saisie. L’enveloppe et les contraintes du programme ne sont pas appliquées. Les murs, les cloisons, les ouvertures et l’orientation restent à définir.",
            "The diagram and its exports distribute areas using the width you enter. The envelope and brief constraints are not applied. Walls, partitions, openings and orientation remain to be defined.")}
        </p>
        </>}
        <PrimaryBtn testId="design-draw" disabled={incomplete || !(Number(width)>0) || busy || text.length>4000 || needsAnalysis}
          onClick={draw}>
          {studio ? tr("Tracer l’esquisse 2D", "Draw 2D sketch") : tr("Tracer le schéma 2D", "Draw 2D diagram")}</PrimaryBtn>
      </>}
      {plan && <>
        {studioPlan ? <StudioPlan plan={plan} fr={fr}/> : <ZoneDiagram plan={plan} fr={fr}/>}
        {adjusted && <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" data-testid="studio-accept" checked={accepted}
            onChange={e => accept(e.target.checked)}/>
          <span>{tr("Pour enregistrer ou exporter, j’accepte la surface utile de ",
            "To save or export, I accept the net area of ")}<strong>{formatArea(plan.area,fr)} m²</strong>
            {tr(" au lieu des ", " instead of the requested ")}{formatArea(plan.requested_area,fr)} m²{fr ? " demandés." : "."}</span>
        </label>}
        <fieldset disabled={needsConsent} className="flex min-w-0 flex-wrap gap-2 disabled:opacity-60">
          <PrimaryBtn testId="design-save" disabled={busy || needsConsent} onClick={() => run(async () => {
            await api.post(path+"/save",approvedPayload); mark(false); await history.refetch();
            notify(tr("Étude enregistrée dans ce projet.", "Study saved in this project."));
          })}>{tr("Enregistrer l’étude", "Save study")}</PrimaryBtn>
          {["pdf","dxf"].map(fmt => <GhostBtn key={fmt} testId={"design-"+fmt} onClick={() => download(fmt)}>
            <Download size={14}/>{fmt.toUpperCase()}</GhostBtn>)}
        </fieldset>
        <p className="text-xs" style={muted}>{tr("Pour Archicad, importer le DXF sur une copie. Régler 1 unité sur 1 mm. Contrôler une dimension connue.",
          "Import the DXF into a copy in Archicad. Set 1 unit to 1 mm and check a known dimension.")}</p>
      </>}
      {error && <p role="alert" style={{color:"var(--danger)"}}>{error}</p>}
      <p role="status" data-testid="design-status">{busy ? tr("Traitement en cours…", "Working…") : notice}</p>
    </fieldset>
    <ArchicadBridge id={id} />
  </div>;
}
