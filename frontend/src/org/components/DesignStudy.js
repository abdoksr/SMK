import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Plus, X } from "lucide-react";
import { useLang } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import ArchicadBridge from "./ArchicadBridge";
import StudyCompare from "./StudyCompare";
import LevelStudy from "./LevelStudy";
import StairStudy from "./StairStudy";
import CadStudy from "./CadStudy";
import { downloadLocal } from "./studyFiles";
import { sheetFile, useSheetStyle } from "./SheetStyle";
import PlanRevision from "./PlanRevision";
import PlanCoordination from "./PlanCoordination";
import { Tradeoffs } from "./RevisionAreas";
import { planExamples } from "./planExamples";
import PlanDialogue, { BriefHistory } from "./PlanDialogue";
import PlanGuide from "./PlanGuide";
import PlanSheet from "./PlanSheet";
import ZoneDiagram, { families } from "./ZoneDiagram";
import ArchitectureStudy, { dimensions, Issues, LivingException, livingOffer, matchesPreview, validVariant } from "./ArchitectureStudy";
import StudioPlan, { Envelope, formatArea } from "./StudioPlan";
import { PrimaryBtn, GhostBtn } from "./kit";

const border = { borderColor: "var(--org-border)" };
const field = { ...border, background: "var(--surface)", color: "var(--ink)" };
const muted = { color: "var(--ink-muted)" };
const box = "min-w-0 w-full rounded-lg border px-2 py-2 text-sm";
const initial = { text: "", width: "", rooms: [], grouped: true, layout: "horizontal", balanced: true };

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
  const [mode, switchMode] = useState("study");
  const [stairDraft, setStairDraft] = useState(null);
  const stairProposal = useRef(null);
  const stairSource = stairDraft?.path === path && stairDraft.lang === lang ? stairDraft : null;
  const openStairs = source => {
    setStairDraft(prev=>({ ...source, path, lang, origin:mode, revision:(prev?.revision || 0)+1 }));
    selectMode("stairs");
  };
  const [guided, setGuided] = useState(false);
  const [floorPlan, displayFloor] = useState(null);
  const [snapshot,loadSnapshot]=useState({});
  const [levelText, setLevelText] = useState("");
  function selectMode(next) {
    if (next !== mode && (assessment?.livingConsent || livingOffer(assessment?.report))) {
      assess(null);
      if (!saved) show(null);
    }
    switchMode(next);
    fail(""); notify("");
  }
  const [draft, set] = useState(initial);
  const [analysis, review] = useState(null);
  const [plan, show] = useState(null);
  const [assessment, assess] = useState(null);
  const [saved, record] = useState(null);
  const [editing, edit] = useState(false);
  const [displayed, display] = useState(null);
  const [exportConsent, confirmExport] = useState(null);
  const revision = plan?.revision;
  const savedExport = !!saved?.opened && exportConsent===lang;
  useEffect(() => { display(null); confirmExport(null); assess(null); setGuided(false); setStairDraft(null); }, [lang,id]);
  function clearSaved() {
    record(null); edit(false); display(null); confirmExport(null);
  }
  function clearDrawing() {
    clearSaved(); show(null);
  }
  const [accepted, accept] = useState(false);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const sheet = useSheetStyle(plan,"design",busy);
  const [notice, notify] = useState("");
  const [dirty, mark] = useState(false);
  const gate = useRef(false);
  const history = useQuery({ queryKey: ["design-studies", id], queryFn: async () =>
    (await api.get(path + "/history")).data.items, retry: false, gcTime: 0 });
  const { text, rooms, width, layout, grouped, studio } = draft;
  const studioPlan = plan?.kind === "studio";
  const adjusted = studioPlan && Number(plan.area)!==Number(plan.requested_area);
  const architecture = draft.engine === "2.8";
  const current = assessment?.lang === lang && assessment.project === id && assessment.draft === draft ? assessment : null;
  const approved = current?.confirmed && validVariant(current.report,current.index);
  const needsConsent = (adjusted && !accepted) || (architecture && !approved);
  const needsAnalysis = (studio && !analysis?.studio) || (architecture && !analysis?.program);
  const count = rooms.reduce((n,r) => n+Number(r.count),0);
  const incomplete = !rooms.length || count > 30 || rooms.some(r => !r.name.trim() ||
    r.area == null || Number(r.area) <= 0 || Number(r.area)>10000 || !Number.isInteger(Number(r.count)) || Number(r.count)<1);
  const total = rooms.reduce((n,r) => n+Math.round(Number(r.area)*100)*Number(r.count),0)/100;
  const example = tr("Salon 24 m², cuisine 12 m², 2 chambres de 14 m² chacune, salle de bains 6 m². Prévoir un accès au jardin.",
    "Living room 24 m², kitchen 12 m², 2 bedrooms of 14 m² each, bathroom 6 m². Allow garden access.");
  const studioExample = tr(
    "Studio de plain-pied.\nEnveloppe extérieure 7 × 5 m. Murs extérieurs 20 cm. Cloisons 10 cm.\nProgramme\n- Entrée 3 m²\n- Séjour avec coin nuit 18 m²\n- Cuisine ouverte 5 m²\n- Salle d’eau avec WC 4 m²\nContraintes\n- Entrée au nord.\n- Grande fenêtre au sud.\n- Salle d’eau accessible depuis l’entrée.",
    "Single-storey studio.\nOuter dimensions 7 × 5 m. Outer walls 20 cm. Partitions 10 cm.\nRooms\n- Entry 3 m²\n- Living room with sleeping area 18 m²\n- Open kitchen 5 m²\n- Bathroom with WC 4 m²\nConstraints\n- Entry facing north.\n- Large window facing south.\n- Bathroom accessible from the entry.");
  const examples = planExamples(fr, studioExample);
  const confirmReplace = () => window.confirm(tr("Remplacer la saisie en cours ? Les études enregistrées restent disponibles.",
    "Replace current input? Saved studies will remain available."));
  function update(patch) {
    set({ ...draft, ...patch });
    if ("text" in patch) review(null);
    assess(null); accept(false); mark(true); clearDrawing(); notify(""); fail("");
  }
  function replaceText(value) {
    if ((rooms.length || text.trim()) && !confirmReplace()) return;
    update({ ...initial, text:value, studio:undefined, engine:undefined });
  }
  async function run(fn) {
    if (gate.current) return;
    gate.current = true;
    fail(""); notify(""); wait(true);
    try { await fn(); }
    catch (e) {
      fail(mode!=="study" ? await validationDetail(e.response?.data) || tr("Contrôle impossible. Vérifiez les données et réessayez.","Check failed. Review your inputs and retry.") :
        architecture && [409,422].includes(e.response?.status) ? await validationDetail(e.response.data) || tr(
        "Vérifiez les dimensions en mètres et les surfaces à deux décimales, puis relancez la faisabilité.",
        "Check dimensions in metres and areas to two decimals, then run the feasibility check again.") :
        e.response?.status === 422 ? await validationDetail(e.response.data) || tr("Vérifiez les surfaces et la largeur en mètres, avec deux décimales maximum. Limite de 30 pièces.",
        "Check the areas and width in metres, up to two decimal places. Maximum 30 rooms.") :
        e.response?.status === 409 ? tr("Ce projet est archivé.", "This project is archived.") :
        tr("Action impossible. Votre saisie est conservée. Réessayez.", "Could not complete this action. Your input is still here. Try again."));
    } finally { gate.current = false; wait(false); }
  }
  function applyAnalysis(data, patch = {}) {
    if (data.program) {
      const env = data.envelope || data.program.envelope || {};
      update({ ...patch, rooms:data.rooms, engine:"2.8", studio:undefined, width:env.width ?? "", depth:env.depth ?? "",
        wall:env.wall ?? "", partition:env.partition ?? "", min_door:env.min_door ?? .8 });
    } else {
      update({ ...patch, rooms:data.rooms, engine:undefined, studio:data.studio || undefined,
        width:data.studio ? data.envelope.width : studio ? "" : width });
    }
    // A new orientation can replace a previous one. Keep the old wording
    // in history, and show only the rules still active in the interpretation.
    const raw = data.constraints ?? [];
    const applied = data.program?.requirements?.map(r=>r.source).filter(Boolean);
    const constraints = [...new Set(applied?.length ? applied : raw)];
    review({ ...data, constraints, notes: (data.notes || []).filter(note => !raw.includes(note) && !constraints.includes(note)),
      instructions:data.instructions || [] });
    if (!data.rooms.length) notify(tr("Aucune pièce reconnue. Précisez les surfaces ou ajoutez les lignes à la main.",
      "No room detected. Specify the areas or add rows manually."));
  }
  function interpret() {
    if (rooms.length && !confirmReplace()) return;
    run(async () => {
      const { data } = await api.post(path + "/analyse", { text, lang });
      applyAnalysis(data);
    });
  }
  function answer(request, warn) {
    run(async () => {
      try {
        const { data } = await api.post(path + "/dialogue", { text, lang, ...request });
        if (!data.program || !Array.isArray(data.rooms) || typeof data.text!=="string" ||
            data.text.trim()!==text.trim()+"\n\n↳ "+request.reply) {
          warn(tr("Réponse incohérente. Votre programme est conservé.",
            "The response did not match your reply. Your brief has been kept."));
          return;
        }
        applyAnalysis(data, {text:data.text});
        notify(tr("Programme mis à jour. Vérifiez les surfaces et les contraintes.",
          "Brief updated. Check the room areas and constraints."));
      } catch (e) {
        const detail = e.response?.status===422 && await validationDetail(e.response.data);
        warn(detail || tr("Votre réponse est conservée. Vérifiez les valeurs puis réessayez.",
          "Your reply is still here. Check the values and try again."));
      }
    });
  }
  // Only send the current study, never stale controls or an approval from history.
  const base = { text, lang, layout, grouped, width, rooms:rooms.map(({name,area,group,count}) =>
    ({name,area,group,count:Number(count)})) };
  const study = architecture ? { ...base, ...dimensions(draft), engine:"2.8", balanced:draft.balanced !== false } : { ...base, studio };
  const payload = architecture && approved ? { ...study, token:current.report.token,
    ...(current.livingConsent ? {living_consent:current.livingConsent} : {}),
    variant:current.report.variants[current.index].id, confirmed:true } : study;

  function proposeArea(phrase, receive) {
    run(async () => {
      try {
        const {data} = await api.post(path + "/edit", {text:phrase, lang, rooms:base.rooms});
        receive(data);
      } catch (e) {
        const detail = e.response?.status === 422 && await validationDetail(e.response.data);
        receive({error:detail || tr("Modification impossible. Vérifiez le nom de la pièce et la surface.",
          "Could not propose this edit. Check the room name and area.")});
      }
    });
  }
  function check(allowLiving=false) {
    const livingConsent = allowLiving === true ? livingOffer(current?.report) : null;
    if (allowLiving && !livingConsent) return;
    run(async () => {
      clearDrawing(); assess(null);
      const request = livingConsent ? { ...study, living_consent:livingConsent } : study;
      const { data } = await api.post(path + "/feasibility", request);
      if (data.feasible && !!data.via_living !== !!livingConsent) {
        fail(tr("Le parcours proposé ne correspond pas à votre accord. Relancez la vérification.",
          "The proposed route does not match your permission. Check feasibility again."));
        return;
      }
      assess({ report:data, project:id, lang, draft, index:0, confirmed:false, livingConsent });
    });
  }
  function choose(index,confirmed) {
    clearDrawing(); fail(""); notify("");
    assess({ ...current, index, confirmed });
  }
  // Approval belongs to this preview only, never to a draft or a restored study.
  const approvedPayload = adjusted && accepted ? { ...payload, accepted_area: plan.area } : payload;
  function draw() {
    if (architecture && !approved) return;
    run(async () => {
      accept(false); clearDrawing();
      const { data } = await api.post(path + "/preview", payload);
      if (architecture && (!!data.via_living !== !!current.report.via_living ||
          !matchesPreview(data,study,current.report.variants[current.index]))) {
        assess(null);
        const issue = data.issues?.find(i => i.severity==="critical");
        fail(issue ? [issue.location,issue.message,issue.suggestion].filter(Boolean).join(" · ") :
          tr("L’esquisse reçue diffère de la variante validée. Vérifiez à nouveau la faisabilité.",
            "The requested sketch differs from the preview. Check feasibility again."));
        return;
      }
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
      const kind=data.plan.kind;
      if (kind==="levels" || kind==="dxf") {
        if (kind==="levels") setLevelText(data.study.text);
        loadSnapshot(old=>({...old,[kind]:{...data,key}}));
        selectMode(kind);
        notify(tr("Copie enregistrée rechargée.","Saved copy loaded."));
        return;
      }
      selectMode("study");
      setGuided(false);
      clearSaved();
      const form = { ...initial, ...data.study };
      delete form.accepted_area;
      delete form.token;
      delete form.variant;
      delete form.confirmed;
      delete form.living_consent;
      assess(null); accept(false); mark(false);
      if (data.plan.kind === "architecture") {
        set({ ...form, engine:"2.8", studio:undefined }); show(data.plan);
        record({id:key,opened:true});
        review({ program:{}, dialogue:{}, notes:[], constraints:[], instructions:[] });
        notify(tr("Étude enregistrée en lecture seule. Vous pouvez exporter cette version ou en créer une nouvelle.",
          "Read-only saved study. You can export this version or create a new one."));
        return;
      }
      set(form); show(data.plan);
      review(data.plan.kind === "studio" ? { studio:true, envelope:data.plan.envelope,
        constraints:[], notes:[], instructions:[] } : null);
      notify(tr("Étude rechargée. Les modifications formeront une nouvelle variante.", "Study loaded. Edits will create a new variant."));
    });
  }
  function saveStudy(thenEdit=false) {
    if (needsConsent) return;
    run(async () => {
      const {data} = await api.post(path+"/save",approvedPayload);
      if (architecture) {
        if (!data.id) throw new Error("Missing study ID");
        record({id:data.id,opened:false});
      }
      mark(false);
      if (thenEdit) edit(true);
      await history.refetch();
      notify(tr("Étude enregistrée dans ce projet.", "Study saved in this project."));
    });
  }
  function startRevision() {
    if (!saved) return saveStudy(true);
    fail(""); notify(""); confirmExport(null); edit(true);
  }
  function cancelRevision() {
    if (dirty && !confirmReplace()) return;
    mark(false); edit(false); display(null); fail(""); notify("");
  }
  function download(fmt, changed, style=sheet.selected) {
    if (needsConsent && !savedExport && !changed) return;
    const prefix = changed ? "/revision" : savedExport ? "/history/"+saved.id : "";
    const request = changed || (savedExport ? {lang, confirmed:true} : approvedPayload);
    const {endpoint,extension} = sheetFile(fmt,style);
    run(async () => {
      const {data} = await api.post(path + prefix + "/export/" + endpoint, request, { responseType: "blob" });
      downloadLocal(data,(architecture ? "SMK-ESQUISSE-2D" : studioPlan ? "SMK-STUDIO-2D" : "SMK-ETUDE-2D") + extension);
    });
  }
  return <div className="space-y-4 text-sm" style={{ color: "var(--ink)" }}>
    <fieldset disabled={busy} className="min-w-0 space-y-4 rounded-[10px] border p-4" style={field}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">{tr("Assistant plans", "Plan assistant")}</h2>
        {!!history.data?.length && <select data-testid="design-history" className="max-w-full rounded-lg border p-2" style={field}
          value="" onChange={e => reopen(e.target.value)}>
          <option value="">{tr("Études enregistrées", "Saved studies")} ({history.data.length})</option>
          {history.data.map((r,i) => <option key={r.id} value={r.id}>{history.data.length-i} {r.layout==="dxf"?"· DXF":r.layout==="levels"?tr("· Niveaux","· Storeys"):""}{r.revision>0 && tr(" · Rév. "," · Rev. ")+r.revision} · {new Date(r.created).toLocaleDateString(fr ? "fr-MA" : "en-GB")} · {r.area} m² · {r.count} {tr("espaces", "rooms")}</option>)}
        </select>}
        {history.isError && <GhostBtn onClick={() => history.refetch()}>{tr("Recharger les études", "Reload studies")}</GhostBtn>}
      </div>
      {history.data?.length>1 && <StudyCompare items={history.data} {...{path,fr,run,busy}}/>}
      <div role="group" aria-label={tr("Type d’étude","Study type")} className="flex flex-wrap gap-2">
        {[
          ["study",tr("Programme et esquisse","Brief and sketch")],
          ["levels",tr("Plusieurs niveaux","Multiple levels")],
          ["stairs",tr("Escaliers","Stairs")],
          ["dxf",tr("Reprendre un DXF","Edit a DXF")],
          ["sheet",tr("Coter un plan PDF","Dimension a PDF plan")],
        ].map(([key,label])=><button type="button" key={key} data-testid={"design-mode-"+key}
          className="rounded-lg border px-3 py-2 text-sm font-medium"
          aria-pressed={mode===key} onClick={()=>selectMode(key)}
          style={mode===key ? {borderColor:"var(--org-accent)",color:"var(--org-accent)"} : border}>
          {label}
        </button>)}
      </div>
      <div hidden={mode!=="levels"} className="min-w-0">
        <LevelStudy {...{path,lang,run,busy,openStairs}} snapshot={snapshot.levels} saved={()=>history.refetch()} text={levelText} write={setLevelText} onDisplay={displayFloor}/>
      </div>
      <div hidden={mode!=="stairs"} className="min-w-0">
        <StairStudy key={path+lang+(stairSource?.revision||0)} {...{path,lang,run,busy}}
          studyL={stairSource?.origin==="study" && stairSource.guidedRevision ? ()=>{
            selectMode("study");
            stairProposal.current?.(stairSource.guidedRevision);
          } : null}
          source={stairSource} active={mode==="stairs"} back={()=>selectMode(stairSource.origin)}/>
      </div>
      <div hidden={mode!=="dxf"} className="min-w-0">
        <CadStudy {...{path,lang,run,busy}} snapshot={snapshot.dxf} saved={()=>history.refetch()}/>
      </div>
      {mode==="sheet" && <PlanSheet key={path+lang} {...{path,lang,run,busy,validationDetail}}/>}
      <div hidden={mode!=="study"} className="min-w-0 space-y-4">
      {editing && saved && <BriefHistory text={text} fr={fr} revision/>}
      {editing && saved ? <PlanRevision key={saved.id+lang} path={path} lang={lang} sourceId={saved.id} source={plan}
        {...{run,busy,download}} cancel={cancelRevision} saveDone={()=>history.refetch()} openSaved={reopen} onDirty={mark}
        onDisplay={next=>display(next ? {lang,plan:next} : null)}/> : <>
      {revision ? <section className="space-y-3" data-testid="design-saved-version">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h3 className="font-semibold">{tr("Révision ","Revision ")}{revision.number} · {formatArea(plan.area,fr)} m²</h3>
          <div className="flex flex-wrap gap-2">
            <GhostBtn testId="revision-parent" onClick={()=>reopen(revision.parent_id)}>
              {tr("Reprendre la version précédente","Restore previous version")}
            </GhostBtn>
            <GhostBtn testId="revision-new" onClick={()=>{update({...initial,studio:undefined,engine:undefined});mark(false);}}>
              {tr("Nouvelle étude","New study")}
            </GhostBtn>
          </div>
        </div>
        <BriefHistory text={text} fr={fr} revision/>
        <p className="break-words">{revision.instruction}</p>
        <Tradeoffs items={revision.tradeoffs} fr={fr}/>
        {Object.keys(revision.protected_minima || {}).length>0 && <p className="break-words text-xs" style={muted}>
          {tr("Minimums conservés","Saved minimums")} · {plan.cells
            .filter(c=>revision.protected_minima[c.number]!=null)
            .map(c=>c.name+" "+formatArea(revision.protected_minima[c.number],fr)+" m²").join(", ")}
        </p>}
        <p className="break-words text-xs" style={muted}>
          {tr("Verrous conservés","Saved locks")} · {[
            ...(revision.lock_envelope ? [tr("Enveloppe et ouvertures de façade","Envelope and façade openings")] : []),
            ...plan.cells.filter(c=>revision.locked_rooms?.includes(c.number)).map(c=>c.name),
          ].join(", ") || tr("Aucun","None")}
        </p>
      </section> : <>
      <PlanGuide key={path+lang} {...{path,lang,text,busy,run,guided,openStairs,stairProposal}} changeText={value=>update({text:value})}
        toggle={next=>{setGuided(next);if(next) mark(true);}}
        reset={()=>update({...initial,studio:undefined,engine:undefined})}>
        <GhostBtn testId="design-analyse" disabled={!text.trim() || text.length>4000 || busy} onClick={interpret}>
          {tr("Analyser le programme", "Analyse brief")}</GhostBtn>
      </PlanGuide>
      <div hidden={guided} className="min-w-0 space-y-4 border-t pt-4" style={border}>
      <p style={muted}>{tr("Décrivez les pièces et leurs surfaces par niveau. SMK classe les espaces sur le serveur du studio, sans service d’IA externe. Pour un appartement, ajoutez « Table à manger de 6 places » aux contraintes si vous souhaitez six places au lieu de quatre.",
        "Describe one level at a time, including room areas. The studio server classifies spaces without external AI services. For an apartment, add “Dining table for 6” to the constraints for six seats instead of four.")}</p>
      <div className="flex flex-wrap items-center gap-3">
        <GhostBtn testId="design-example" onClick={() => replaceText(example)}>{tr("Essayer un exemple", "Try an example")}</GhostBtn>
        <GhostBtn testId="design-example-studio" onClick={() => replaceText(studioExample)}>
          {tr("Essayer le studio de 30 m²", "Try the 30 m² studio")}
        </GhostBtn>
        <select className="max-w-full rounded-lg border p-2" style={field} value="" data-testid="design-example-more"
          aria-label={tr("Autres exemples de programmes","More sample briefs")}
          onChange={e=>{const row=examples.find(x=>x.id===e.target.value); if (row) replaceText(row.text);}}>
          <option value="">{tr("Autres exemples","More examples")}</option>
          {examples.map(row=><option key={row.id} value={row.id}>{row.label}</option>)}
        </select>
        {!!tasks.length && <select value="" className="max-w-full rounded-lg border p-2" style={field} data-testid="design-task"
          onChange={e => {const t = tasks.find(row => row.id === e.target.value); if (t) replaceText([t.title,t.description].filter(Boolean).join("\n"));}}>
          <option value="">{tr("Reprendre une tâche", "Use a task")}</option>
          {tasks.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}
        </select>}
      </div>
      {(/\b(?:r\s*\+\s*[12]|rdc|ground floor|floor [12])\b/i.test(text) || analysis?.program?.levels>1) &&
        <div className="flex flex-wrap items-center gap-2">
          <GhostBtn testId="design-to-levels" onClick={()=>{
            if (levelText && levelText!==text && !window.confirm(tr("Remplacer le texte dans Plusieurs niveaux ?",
              "Replace the brief in Multiple levels?"))) return;
            setLevelText(text);selectMode("levels");
          }}>{tr("Reprendre le texte dans Plusieurs niveaux","Copy text to Multiple levels")}</GhostBtn>
          <p style={muted} className="text-xs">{tr("Les modifications manuelles du tableau restent ici.",
            "Manual room-table edits stay here.")}</p>
        </div>}
      {analysis && <aside className="space-y-2 break-words">
        {analysis.envelope && <Envelope envelope={architecture ? dimensions(draft) : analysis.envelope} fr={fr}/>}
        {analysis.program?.building_type && <p>
          {({studio:"Studio", apartment:tr("Appartement","Apartment"), villa:"Villa", house:tr("Maison","House"),
            office:tr("Bureaux","Office")})[analysis.program.building_type] || tr("Type non précisé","Unspecified type")}
          {" · "}{tr("Niveaux","Levels")} {analysis.program.levels ?? tr("à préciser","unspecified")}
        </p>}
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
        {architecture && (analysis.dialogue || saved?.opened) && <PlanDialogue key={id+"-"+text}
          {...{fr,draft,busy}} dialogue={analysis.dialogue} send={answer} onDirty={mark}/>}
      </aside>}
      {rooms.length>0 && <>
        <h3 className="border-t pt-4 font-semibold" style={border}>{tr("Vérifier les surfaces", "Review areas")}</h3>
        <p className="text-xs" style={muted}>{architecture ? tr(
          "Vérifiez les pièces et leurs surfaces. Toute modification impose une nouvelle vérification.",
          "Check each room and area. Any change requires a fresh check."
        ) : studio ? tr(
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
        {(analysis?.program || architecture) && <label className="flex items-center gap-2">
          <input type="checkbox" data-testid="design-architecture" checked={architecture}
            onChange={e => update({engine:e.target.checked ? "2.8" : undefined, studio:e.target.checked ? undefined : false})}/>
          {tr("Esquisse architecturale · décocher pour un schéma de surfaces uniquement",
            "Architectural sketch · uncheck for an area diagram only")}
        </label>}
        {architecture ? <ArchitectureStudy {...{fr,draft,update,incomplete,needsAnalysis,proposeArea,check,choose,draw,busy}}
          assessment={current}/> : <>
        {!analysis?.program && (analysis?.studio || studio) && <label className="flex items-center gap-2">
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
      </>}
      </div>
      </>}
      {plan && !guided && <>
        {architecture && !current && !editing && !revision && <PlanCoordination data={plan.coordination} fr={fr}/>}
        {plan.via_living && !current && <LivingException fr={fr}/>}
        {studioPlan || architecture ? <StudioPlan plan={plan} fr={fr} sheet={sheet}/> : <ZoneDiagram plan={plan} fr={fr}/>}
        {architecture && <Issues items={plan.issues?.filter(i => !current?.report.issues?.some(r => r.id===i.id))} fr={fr}/>}
        {adjusted && <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" data-testid="studio-accept" checked={accepted}
            onChange={e => accept(e.target.checked)}/>
          <span>{tr("Pour enregistrer ou exporter, j’accepte la surface utile de ",
            "To save or export, I accept the net area of ")}<strong>{formatArea(plan.area,fr)} m²</strong>
            {tr(" au lieu des ", " instead of the requested ")}{formatArea(plan.requested_area,fr)} m²{fr ? " demandés." : "."}</span>
        </label>}
        {architecture && <PrimaryBtn testId="revision-start" disabled={busy || (!saved && needsConsent)}
          onClick={startRevision}>{saved ? tr("Modifier cette esquisse","Edit this sketch") :
            tr("Enregistrer et modifier cette esquisse","Save and edit this sketch")}</PrimaryBtn>}
        {saved?.opened && <label className="flex items-start gap-2">
          <input type="checkbox" data-testid="saved-confirm" checked={savedExport}
            onChange={e=>confirmExport(e.target.checked ? lang : null)}/>
          {tr("Je confirme l’export de cette version enregistrée, sans recalcul de la distribution.",
            "I confirm export of this saved version without regenerating the layout.")}
        </label>}
        <fieldset disabled={needsConsent && !savedExport} className="flex min-w-0 flex-wrap gap-2 disabled:opacity-60">
          {!revision && <PrimaryBtn testId="design-save" disabled={busy || needsConsent} onClick={()=>saveStudy()}>
            {tr("Enregistrer l’étude", "Save study")}
          </PrimaryBtn>}
          {(architecture ? ["pdf","dxf","png","ifc"] : studioPlan && sheet.selected!=="classic" ? ["pdf","dxf","png"] : ["pdf","dxf"]).map(fmt => <GhostBtn key={fmt}
            testId={(revision || savedExport ? "saved-":"design-")+fmt} onClick={() => download(fmt)}>
            <Download size={14}/>{fmt.toUpperCase()}</GhostBtn>)}
        </fieldset>
        <p className="text-xs" style={muted}>{tr("Dans Archicad ou AutoCAD, importer le DXF sur une copie. Régler 1 unité sur 1 mm. Contrôler une dimension connue.",
          "Import the DXF into a copy in Archicad or AutoCAD. Set 1 unit to 1 mm and check a known dimension.")}</p>
        {architecture && <p className="text-xs" style={muted}>{tr(
          "IFC4 d’étude · hauteur d’étage supposée de 3 m.",
          "Concept IFC4 · assumed storey height 3 m.")}</p>}
      </>}
      </>}
      </div>
      {error && <p role="alert" style={{color:"var(--danger)"}}>{error}</p>}
      <p role="status" data-testid="design-status">{busy ? tr("Traitement en cours…", "Working…") : notice}</p>
    </fieldset>
    {mode!=="stairs" && <ArchicadBridge key={mode} id={id} plan={mode==="levels" ? floorPlan : mode==="dxf" || mode==="sheet" || guided ? null :
      displayed?.lang===lang ? displayed.plan : plan} />}
  </div>;
}
