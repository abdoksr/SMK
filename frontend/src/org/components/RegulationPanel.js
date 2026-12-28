import {ZoningReview,zoneError,zoningOf,zoneMatch} from "./ZoningReview";
import {LocalClause, LinkedClauses, outdated} from "./LocalClause";
import { useEffect, useRef, useState } from "react";
import {Clues, useLocalPdf} from "./RegulationClues";
import api from "@/org/lib/api";
import { GhostBtn, PrimaryBtn } from "./kit";

const border = {borderColor:"var(--org-border)"};
const muted = {color:"var(--ink-muted)"};
const danger = {color:"var(--danger)"};
const field = {...border,color:"var(--ink)",background:"var(--surface)"};
const input = "mt-1 block min-w-0 w-full rounded-lg border px-2 py-2 text-sm";
const plotKeys = ["city","zone","lot","phase","usage","reference"];
const pdfLimit = 16 * 1024 * 1024;
const method = (value,tr)=>value==="ocr" ? tr("Reconnaissance optique","OCR") :
  value==="text" ? tr("Texte du PDF","PDF text") : tr("Lecture impossible","Unreadable");

function unreadable(reason,tr) {
  if (reason==="NO_TEXT") return tr("Aucun texte lisible.","No readable text.");
  if (reason==="OCR_TIMEOUT") return tr("Délai de lecture dépassé. Réessayez à partir de cette page.",
    "Reading timed out. Retry starting from this page.");
  if (reason==="OCR_LANGUAGE_MISSING" || reason==="OCR_UNAVAILABLE")
    return tr("Reconnaissance optique indisponible sur le serveur.","Optical recognition is unavailable on the server.");
  return tr("Isolez cette page dans une copie allégée du PDF.","Save this page in a smaller PDF and retry.");
}

function metres(raw) {
  const s = raw.trim().replace(",",".");
  return /^\d+(\.\d{1,3})?$/.test(s) && Number(s)>0 && Number(s)<=1000 ? Number(s) : null;
}

const heightFields = [
  ["slab_mm",180,350,"Dalle et épaisseur sous marche","Slab and tread depth"],
  ["finish_mm",0,400,"Finitions et faux plafond cumulés","Total finishes and ceiling allowance"],
  ["min_clear_mm",2000,5000,"Hauteur libre visée dans les pièces de vie","Target clear room height"]
];

function heightValid(raw,min,max) {
  return !raw || (/^\d{1,4}$/.test(raw) && Number(raw)>=min && Number(raw)<=max);
}

// Keep tentative editing (including French decimals) separate from the signed review.
export function territoryPayload(draft) {
  const data = {};
  for (const key of [...plotKeys,"note"]) if (draft[key]?.trim()) data[key] = draft[key].trim();
  if (outdated(draft) || zoneError(draft,fr=>fr)) return null;
  if (draft.zoning?.plan) data.zoning=zoningOf(draft.zoning);
  if (draft.links?.length) data.local_rules=draft.links.map(r=>r.receipt);
  if (draft.source_ids?.length) data.source_ids = draft.source_ids;
  for (const [key,raw] of Object.entries(draft.measurements || {})) {
    if (!raw.trim()) continue;
    const value = metres(raw);
    if (value===null) return null;
    if (!data.measurements) data.measurements = {};
    data.measurements[key] = value;
  }
  for (const [key,min,max] of heightFields) {
    const raw = draft[key]?.trim();
    if (!heightValid(raw,min,max)) return null;
    if (raw) data[key]=Number(raw);
  }
  if (draft.groundRise?.trim()) {
    const raw=draft.groundRise.trim();
    if (!/^\d{1,4}$/.test(raw) || Number(raw)>5000) return null;
    data.ground_rise_mm=Number(raw);
  }
  if (draft.max_coverage_pct?.trim()) {
    const value = metres(draft.max_coverage_pct);
    if (value===null || value>100) return null;
    data.max_coverage_pct = value;
  }
  if (draft.confirmed && plotKeys.every(key=>data[key])) data.confirmed = true;
  return Object.keys(data).length ? {territory:data} : {};
}

function SourceLink({url,children}) {
  return typeof url==="string" && /^https:\/\//i.test(url)
    ? <a href={url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">{children}</a>
    : null;
}

function Library({endpoint,tr,selected,change}) {
  const [items,setItems] = useState(null);
  const [search,filter] = useState("");
  const [loading,wait] = useState(false);
  const [error,fail] = useState(false);
  async function load() {
    if (loading) return;
    wait(true); fail(false);
    try {
      const {data} = await api.get(endpoint+"regulations",{timeout:30000});
      if (!Array.isArray(data?.items)) throw new Error();
      setItems(data.items);
    } catch { fail(true); }
    finally { wait(false); }
  }
  const norm = s=>s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const list = items?.filter(d=>norm([d.id,d.reference,d.title,d.scope,d.description,d.category].join(" ")).includes(norm(search.trim())));
  return <details className="border-t pt-2" style={border}
    onToggle={e=>{if(e.currentTarget.open && !items) load();}}>
    <summary className="cursor-pointer font-medium" data-testid="reg-library">
      {tr("Bibliothèque réglementaire","Regulatory library")}{selected.length>0 && " · "+selected.length+tr(" à relire"," for review")}
    </summary>
    {loading && <p role="status">{tr("Chargement…","Loading…")}</p>}
    {error && <p role="alert">{tr("Bibliothèque indisponible.","Library unavailable.")} <GhostBtn onClick={load}>{tr("Réessayer","Retry")}</GhostBtn></p>}
    {items && <div className="mt-2 space-y-2">
      <p style={muted}>{tr("Cochez les textes à relire pour cette parcelle. Vérifiez la version et le champ d’application avant de retenir une règle.",
        "Select sources to review for this lot. Verify the edition and scope before using a rule.")}</p>
      <label className="block">{tr("Rechercher un texte","Search sources")}
        <input type="search" className={input} style={field} value={search} data-testid="reg-search"
          placeholder={tr("Ville, thème ou référence","City, topic or reference")} onChange={e=>filter(e.target.value)}/>
      </label>
      <div className="max-h-64 space-y-2 overflow-y-auto pr-2" data-testid="reg-list">
        {!list.length && <p>{tr("Aucun texte trouvé.","No matching sources.")}</p>}
        {list.map(d=><div key={d.id} className="space-y-1 border-t pt-2" style={border}>
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-0.5" checked={selected.includes(d.id)} data-testid={"reg-source-"+d.id}
              onChange={e=>change(e.target.checked ? [...selected,d.id] : selected.filter(id=>id!==d.id))}/>
            <strong>{d.id} · {d.title}</strong>
          </label>
          <p style={muted}>{[d.category,d.scope,d.reference,d.version].filter(Boolean).join(" · ")}</p>
          <p>{d.description}</p>
          <div className="flex flex-wrap gap-3">
            <SourceLink url={d.url}>{tr("Ouvrir la source","Open source")}</SourceLink>
            <SourceLink url={d.related_url}>{tr("Texte associé","Related text")}</SourceLink>
          </div>
        </div>)}
      </div>
    </div>}
  </details>;
}

function RegulationReader({endpoint,tr,selected,choose,reference,cite,draft,update}) {
  const [file,select] = useState(null);
  const [start,page] = useState("1");
  const [end,finish] = useState("");
  const [reading,setReading] = useState(null);
  const [long,sequence] = useState(false);
  const [review,focus] = useState("");
  const url = useLocalPdf(file);
  const [lang,ocr] = useState("fra+ara");
  const [error,fail] = useState("");
  const [loading,wait] = useState(false);
  const [query,filter] = useState("");
  const [notice,status] = useState("");
  const task = useRef(null);
  useEffect(()=>()=>{ task.current?.abort(); task.current=null; },[]);
  function reset() {
    setReading(null); focus(""); filter(""); fail(""); status("");
  }
  function pick(file) {
    select(null); reset(); sequence(false); page("1"); finish("");
    if (!file) return;
    if (!/\.pdf$/i.test(file.name) || !file.size || file.size>pdfLimit) {
      fail(tr("Choisissez un PDF non vide de 16 Mio maximum.","Choose a non-empty PDF up to 16 MiB."));
    } else select(file);
  }
  const valid = /^\d+$/.test(start) && Number(start)>0 && Number(start)<=2000 &&
    (!end || (/^\d+$/.test(end) && Number(end)>=Number(start) &&
      Number(end)<=Math.min(Number(start)+11,2000)));
  async function read(first,last=null,resume=false,revisit=false) {
    if (!file || task.current) return;
    const controller = new AbortController();
    task.current = controller;
    let cursor = first;
    let accumulated = resume || revisit ? reading : null;
    // Each POST uploads the original file. Long reads stay opt-in and
    // bounded by both pages and uploaded bytes per user action.
    let sent = 0;
    const stop = long && last ? Math.min(first+11,last) : last;
    const overview = p=>({page:p.page,source:p.source,clues:p.prescriptions?.length || 0});
    if (!resume && !revisit) {
      reset(); page(String(first));
      if (last===null) finish("");
    }
    wait(true); fail(""); status("");
    try {
      do {
        const count = stop===null ? 3 : Math.min(3,stop-cursor+1);
        const {data} = await api.post(endpoint+"regulations/read",file,{
          params:{start:cursor,count,ocr_lang:lang},timeout:150000,headers:{"Content-Type":"application/pdf"},
          signal:controller.signal,
        });
        if (controller.signal.aborted) return;
        const received = data?.pages;
        const initialPage=cursor;
        const following = initialPage+(received?.length || 0);
        if (!Array.isArray(received) || !received.length || received.length>count ||
            !Number.isInteger(data.total) || data.total<following-1 || data.total>2000 ||
            received.some((item,i)=>item.page!==initialPage+i) ||
            (long && !/^[0-9a-f]{64}$/.test(data.fingerprint || "")) ||
            (accumulated && (data.total!==accumulated.total || data.fingerprint!==accumulated.fingerprint)) ||
            (last!==null && (data.next ?? null)!==(following<=data.total ? following : null))) {
          throw new Error();
        }
        if (revisit) {
          const seen=accumulated.seen.map(p=>p.page===first ? overview(received[0]) : p);
          const pages=[...accumulated.pages.filter(p=>p.page!==first),received[0]].slice(-12);
          setReading({...accumulated,pages,seen,partial:seen.some(p=>p.source==="unreadable") || !!accumulated.next});
          filter(""); focus(String(first)); return;
        }
        const seen = [...(accumulated?.seen || []),...received.map(overview)];
        const pages = [...(accumulated?.pages || []),...received].slice(-12);
        accumulated = {...data,pages,seen,goal:last,partial:last===null ? data.partial :
          seen.some(item=>item.source==="unreadable") || following<=Math.min(last,data.total)};
        if (long) focus(String(following-1));
        setReading(accumulated);
        cursor = following;
        sent += file.size;
        if (stop===null || !data.next || cursor>stop) break;
        if (long && sent+file.size>32*1024*1024) break;
      } while (!controller.signal.aborted);
    } catch (e) {
      if (!controller.signal.aborted) {
        const message = e.response?.data?.detail;
        fail(typeof message==="string" ? message : tr(
          "Lecture interrompue à la page "+cursor+". Vérifiez la page et le PDF.",
          "Reading stopped at page "+cursor+". Check the page and PDF."));
      }
    } finally {
      if (task.current===controller) { task.current=null; wait(false); }
    }
  }
  const normalized = v=>v.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f\u064b-\u065f]/g,"");
  const search = normalized(query.trim());
  const visible = reading?.pages.filter(p=>(!long || String(p.page)===review) &&
    (!search || normalized(p.text || "").includes(search)));
  const focusPage = reading?.seen.find(p=>String(p.page)===review);
  const resume = reading?.goal && reading.next && reading.next<=reading.goal;
  const source = reading?.matches?.[0];
  function citation(d,row) {
    if (source || !reading?.fingerprint || !row.line) return null;
    const ref = "PDF "+reading.fingerprint.slice(0,16)+" · p. "+d.page+" · l. "+row.line;
    const previous = reference?.trim();
    const proposal = previous ? previous+" · "+ref : ref;
    return <>
      {row.local && <LocalClause {...{endpoint,tr,row,draft,update}} fingerprint={reading.fingerprint}/>}
      <GhostBtn disabled={!!draft.links?.length || loading || proposal.length>140 || previous?.endsWith(ref) || previous?.includes(ref+" · ")}
      onClick={()=>{cite(proposal);status(tr("Référence ajoutée. Relisez les cotes et confirmez à nouveau.",
        "Reference added. Review the dimensions and confirm again."));}}>
      {tr("Citer la ligne","Cite line")}
    </GhostBtn></>;
  }
  return <details className="min-w-0 border-t pt-2" style={border}>
    <summary className="cursor-pointer font-medium">{tr("Lire un PDF réglementaire","Read a regulation PDF")}</summary>
    <p className="my-2" style={muted}>{tr(
      "Français et arabe, 16 Mio maximum. Indiquez la dernière page pour enchaîner jusqu’à 12 pages. À chaque étape, le serveur du studio reçoit le fichier et traite jusqu’à trois pages ou un scan.",
      "French and Arabic, up to 16 MiB. Enter an end page to read up to 12 pages. Each step sends the file to the studio server for up to three pages or one scan.")}</p>
    <fieldset disabled={loading} className="min-w-0 space-y-2">
      <input type="file" accept="application/pdf,.pdf" data-testid="reg-file" className="w-full min-w-0"
        aria-label={tr("PDF réglementaire","Regulation PDF")} onChange={e=>pick(e.target.files?.[0])}/>
      {file && <div className="flex flex-wrap items-end gap-2">
        <label>{tr("À partir de la page","Start page")}
          <input type="number" min={1} max={2000} step={1} value={start} onChange={e=>{reset();page(e.target.value);}}
            className={input+" max-w-28"} style={field} data-testid="reg-page"/>
        </label>
        {!long && <label>{tr("Jusqu’à (facultatif)","End page (optional)")}
          <input type="number" min={Number(start)||1} max={Math.min(Number(start)+11,2000)} step={1}
            value={end} onChange={e=>{reset();finish(e.target.value);}} className={input+" max-w-28"} style={field}
            data-testid="reg-end"/>
        </label>}
        <label>{tr("Langue du scan","Scan language")}
          <select data-testid="reg-ocr" value={lang} onChange={e=>{ocr(e.target.value);reset();}}
            className={input+" max-w-52"} style={field}>
            <option value="fra+ara">{tr("Français et arabe","French and Arabic")}</option>
            <option value="fra">{tr("Français","French")}</option>
            <option value="ara">{tr("Arabe","Arabic")}</option>
          </select>
        </label>
        <GhostBtn testId="reg-read" disabled={!valid}
          onClick={()=>read(Number(start),long ? 2000 : end ? Number(end) : null)}>{tr("Lire","Read")}</GhostBtn>
        <label className="flex w-full items-start gap-2">
          <input type="checkbox" className="mt-1" data-testid="reg-long" checked={long}
            onChange={e=>{reset(); finish(""); sequence(e.target.checked);}}/>
          {tr("Document long · poursuivre par lots jusqu’à la fin","Long document · continue in batches to the end")}
        </label>
        {long && <p style={muted}>{tr(
          "Pause après 12 pages ou 32 Mio transférés. L’index garde les numéros de page et le nombre de repères. Relire une page hors des 12 dernières renvoie le fichier au serveur.",
          "Pause after 12 pages or 32 MiB uploaded. The index keeps page numbers and clue counts. Reopening an older page sends the file again.")}</p>}
      </div>}
      {file && !valid && <p role="alert" style={danger}>{tr("Plage invalide. Choisissez de 1 à 12 pages dans l’ordre, entre 1 et 2 000.",
        "Choose 1 to 12 consecutive pages, numbered between 1 and 2,000.")}</p>}
    </fieldset>
    {loading && <div className="flex items-center gap-2 py-2">
      <p role="status">{tr("Lecture en cours. Un scan peut prendre jusqu’à deux minutes.","Reading. A scan can take up to two minutes.")}</p>
      <GhostBtn testId="reg-stop" onClick={()=>{task.current?.abort();task.current=null;wait(false);
        status(tr("Lecture interrompue. Les pages reçues restent consultables.","Reading stopped. Received pages remain available."));}}>
        {tr("Arrêter","Stop")}</GhostBtn>
    </div>}
    {error && <p role="alert" style={danger}>{error}</p>}
    {notice && <p role="status" style={muted}>{notice}</p>}
    {reading && <div className="mt-2 space-y-2 [overflow-wrap:anywhere]" data-testid="reg-reading">
      <p style={muted}>{tr("Extraits indicatifs à vérifier dans l’original.","Check these indicative excerpts against the original.")}</p>
      <p>{tr("Pages reçues","Pages received")} · {long ? reading.seen.length : reading.pages.map(d=>d.page).join(", ")} / {reading.total}
        {reading.fingerprint && <span style={muted}> · PDF {reading.fingerprint.slice(0,16)}</span>}</p>
      {!long && reading.goal>reading.total && <p style={muted}>{tr("Fin du document à la page ","Document ends at page ")}{reading.total}.</p>}
      {reading.partial && !loading && <p style={danger}>{tr("Lecture partielle. Poursuivez à la page indiquée ou vérifiez les erreurs ci-dessous.","Partial reading.")}</p>}
      {source && <div className="flex flex-wrap items-center gap-2">
        <p>{tr("Textes possibles","Possible matches")} · {reading.matches.map(m=>m.id+" · "+m.title).join(" / ")}</p>
        <GhostBtn disabled={loading || selected.includes(source.id)} onClick={()=>choose(source.id)}>
          {selected.includes(source.id) ? tr("À relire","For review") : tr("Ajouter aux textes à relire","Add to review list")}</GhostBtn>
      </div>}
      {long && <div className="flex flex-wrap items-end gap-2">
        <label>{tr("Index de lecture","Page index")}
          <select className={input+" max-w-60"} style={field} data-testid="reg-index" disabled={loading} value={review}
            onChange={e=>{
              const n=Number(e.target.value);
              if (reading.pages.some(p=>p.page===n)) {filter("");focus(String(n));}
              else read(n,n,false,true);
            }}>
            {reading.seen.map(p=><option key={p.page} value={p.page}>p. {p.page} · {p.source==="unreadable"
              ? tr("à relire","retry") : p.clues+" "+tr("repère(s)","clue(s)")}</option>)}
          </select>
        </label>
        {focusPage?.source==="unreadable" && <GhostBtn testId="reg-retry" disabled={loading}
          onClick={()=>read(focusPage.page,focusPage.page,false,true)}>{tr("Relire cette page","Retry page")}</GhostBtn>}
      </div>}
      <label className="block">{long ? tr("Chercher sur cette page","Search this page") : tr("Chercher dans les pages reçues","Search received pages")}
        <input type="search" value={query} data-testid="reg-query" className={input} style={field}
          onChange={e=>filter(e.target.value)}/>
      </label>
      {!visible.length && <p>{tr("Aucun extrait trouvé.","No matching excerpt.")}</p>}
      {visible.map(d=><details key={d.page} className="rounded-lg border p-2" style={border}>
        <summary className="cursor-pointer">p. {d.page} / {reading.total} · {method(d.source,tr)}</summary>
        {url && <a className="underline underline-offset-2" href={url+"#page="+d.page}
          target="_blank" rel="noopener noreferrer">{tr("Ouvrir l’original","Open original")} · p. {d.page}</a>}
        {d.reason && <p style={danger}>{unreadable(d.reason,tr)}</p>}
        <div className="max-h-72 space-y-2 overflow-y-auto">
          {d.link_cautions?.map(line=><p key={line} style={danger} data-testid="reg-caution">{tr(line,"Cross-reference, condition or uncertain document. Check the original page.")}</p>)}
          {!!d.zone_rows?.length && <div className="my-1 space-y-2 break-words" data-testid="reg-grid">
            <p><strong>{tr("Tableau de zones","Zoning table")} · {draft.zone || tr("Zone à préciser","Enter zone")}</strong></p>
            <p dir="auto">{d.zone_rows[0].header}</p>
            {!d.zone_rows.some(r=>zoneMatch(r.zone,draft.zone)) &&
              <p style={danger}>{tr("Aucune ligne pour cette zone. Vérifiez la note.","No matching zone. Check the note.")}</p>}
            {d.zone_rows.filter(r=>zoneMatch(r.zone,draft.zone)).map(r=><div key={r.line+"-"+r.column} className="border-t pt-1" style={border}>
              <p dir="auto">{r.excerpt}</p>
              <strong>{r.nearby_article} · l. {r.line} · col. {r.column} · {r.value} {r.unit}</strong>
              {r.warnings.map(w=><p key={w} style={danger}>{tr(w,"Check the source and scope.")}</p>)}
              {r.local && <LocalClause endpoint={endpoint} tr={tr} row={{...r,page:d.page}} draft={draft} update={update} fingerprint={reading.fingerprint}/>}
            </div>)}
          </div>}
          <Clues page={d} tr={tr} border={border} muted={muted} citation={citation}/>
          {!!d.rows?.length && <div data-testid={"reg-rows-"+d.page} className="space-y-2">
            <p style={muted}>{tr(
              "Lignes et clauses possibles. Vérifiez les colonnes, les titres et les unités sur l’original. Citer ajoute seulement un renvoi, sans recopier de seuil.",
              "Possible rows and clauses. Verify columns, headings and units against the original. A citation adds only a reference, without transferring a limit.")}</p>
            {d.rows.some(r=>r.kind==="directory") && <p style={muted}>{tr(
              "Liste administrative. Les lignes signalent les autorités repérées. Vérifiez les communes et les cellules fusionnées sur l’original.",
              "Administrative list. Lines identify local authorities. Check municipalities and merged cells on the original.")}</p>}
            {d.rows.map(r=><div key={r.offset} className="border-t pt-1" style={border}>
              <strong>{tr("Ligne ","Line ")}{r.line}</strong>
              {r.nearby_article && <span style={muted}> · {tr("Repère précédent","Previous marker")} · {r.nearby_article}</span>}
              <p dir="auto" className="whitespace-pre-wrap">{r.excerpt}</p>
              {r.kind==="row" && <div dir="auto" className="flex flex-wrap gap-1">
                {r.cells.map((cell,i)=><span className="rounded border p-1" key={i} style={border}>{cell}</span>)}
              </div>}
              {citation(d,r)}
            </div>)}
          </div>}
          {d.signals?.map((s,i)=><div key={i}>
            <p dir="auto"><strong>{s.line && "L. "+s.line+" · "}{s.reference}</strong> {s.excerpt}</p>
            {s.kind==="article" && citation(d,s)}
          </div>)}
          {d.text && <p dir="auto" className="whitespace-pre-wrap [overflow-wrap:anywhere]" style={muted}>{d.text}</p>}
        </div>
      </details>)}
      {reading.next && !loading && <GhostBtn testId="reg-next"
        onClick={()=>read(reading.next,resume ? reading.goal : null,!!resume)}>
        {tr("Continuer à la page ","Continue on page ")}{reading.next}</GhostBtn>}
    </div>}
  </details>;
}

export default function RegulationPanel({endpoint,tr,draft,change,dirty,apply,valid}) {
  const labels = {city:tr("Commune","Municipality"),zone:tr("Zone","Zone"),lot:tr("Lot","Lot"),
    phase:tr("Tranche","Phase"),reference:tr("Plan approuvé, référence et page","Approved plan reference and page"),
    note:tr("Note de renseignements urbanistiques","Planning information note")};
  const dimensions = {max_height:tr("Hauteur maximale","Maximum height"),road_width:tr("Emprise de la voie","Street width"),
    court_width:tr("Largeur de cour","Court width"),court_depth:tr("Profondeur de cour","Court depth"),
    front_setback:tr("Recul rue min.","Min. front setback"),back_setback:tr("Recul fond min.","Min. rear setback"),
    left_setback:tr("Recul gauche min.","Min. left setback"),right_setback:tr("Recul droit min.","Min. right setback")};
  const set = patch=>change({...draft,confirmed:false,
    ...(draft.zoning?.plan && [...plotKeys,"note"].some(k=>k in patch)?{zoning:{...draft.zoning,confirmed:false}}:{}),...patch});
  const update=links=>change({...draft,links});
  const identified = plotKeys.every(key=>draft[key]?.trim());
  const textField = key=><label key={key} className="min-w-0">{labels[key]}
    <input type="text" style={field} className={input} maxLength={140} data-testid={"reg-"+key}
      value={draft[key] || ""} onChange={e=>set({[key]:e.target.value})}/>
  </label>;
  return <>
    <details className="min-w-0 space-y-3 rounded-lg border p-3 text-xs" style={border}>
      <summary className="cursor-pointer text-sm font-medium" data-testid="reg-panel">
        {tr("Réglementation marocaine","Moroccan regulations")}
        {draft.city && <span style={muted}> · {draft.city}</span>}
      </summary>
      <p style={muted}>{tr("Précisez seulement les données connues. Le dialogue utilise ces éléments pour signaler les points à vérifier sur l’esquisse.",
        "Add the information you know. The guided review uses it to flag points to check on the sketch.")}</p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {["city","zone","phase","lot"].map(textField)}
      </div>
      <div className="grid gap-2 sm:grid-cols-[1fr_2fr_2fr]">
        <label className="min-w-0">{tr("Type de lot","Lot type")}
          <select className={input} style={field} value={draft.usage || ""} data-testid="reg-usage"
            onChange={e=>set({usage:e.target.value})}>
            <option value="">{tr("À préciser","Unknown")}</option>
            <option value="R+2">R+2</option>
            <option value="R+2 C">R+2 · {tr("Commerce","Shop")}</option>
            <option value="R+3">R+3</option>
            <option value="R+3 C">R+3 · {tr("Commerce","Shop")}</option>
          </select>
        </label>
        {["reference","note"].map(textField)}
      </div>
      <ZoningReview {...{draft,tr,endpoint,set}}/>
      <details className="border-t pt-2" style={border}>
        <summary className="cursor-pointer font-medium">{tr("Cotes du plan approuvé","Approved plan dimensions")}</summary>
        <label className="block my-2 max-w-lg">
          {tr("Surélévation du sol fini du RDC par rapport au repère de hauteur (mm)",
              "Finished ground floor above the height datum (mm)")}
          <input className={input} style={field} type="text" inputMode="numeric" maxLength={5}
            data-testid="reg-ground-rise" value={draft.groundRise || ""} placeholder={tr("0 supposé","Assumed 0")}
            onChange={e=>set({groundRise:e.target.value})}/>
          <span className="block pt-1" style={muted}>{tr(
            "Avec un cahier, SMK recalcule les hauteurs. Un niveau inférieur au repère demande une étude séparée.",
            "With specifications, SMK recalculates heights. A lower ground floor needs a separate study.")}</span>
        </label>
        <div className="my-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {heightFields.map(([key,min,max,fr,en])=>{
            const raw=draft[key] || "";
            return <label key={key} className="min-w-0">{tr(fr,en)} (mm)
              <input type="text" inputMode="numeric" className={input} style={field}
                data-testid={"reg-"+key} value={raw} placeholder={min+"–"+max}
                aria-invalid={!heightValid(raw.trim(),min,max)} onChange={e=>set({[key]:e.target.value})}/>
            </label>;
          })}
          <p className="col-span-full text-xs" style={muted}>{tr(
            "Plages du modèle en mm. Sans saisie, dalle supposée de 180 en L ou 200 en U, finitions et objectif à confirmer. Une cote donnée sert à l’étude de hauteur. La dalle est aussi reprise dans la coupe en L.",
            "Model ranges in mm. Defaults are 180 for L or 200 for U. Confirm finishes and target. Entered slab depth is used in the height study and the L section.")}</p>
          {Object.entries(dimensions).map(([key,label])=>{
            const raw = draft.measurements?.[key] || "";
            return <label key={key} className="min-w-0">{label} (m)
              <input type="text" inputMode="decimal" maxLength={10} data-testid={"reg-"+key} className={input} style={field}
                value={raw} aria-invalid={!!raw.trim() && metres(raw)===null}
                onChange={e=>set({measurements:{...draft.measurements,[key]:e.target.value}})}/>
            </label>;
          })}
        </div>
        <label className="block max-w-sm">{tr("Emprise maximale du RDC (%)","Maximum ground coverage (%)")}
          <input type="text" inputMode="decimal" maxLength={7} data-testid="reg-coverage" className={input} style={field}
            value={draft.max_coverage_pct || ""} onChange={e=>set({max_coverage_pct:e.target.value})}/>
        </label>
        <p className="my-2" style={muted}>{tr(
          "Reculs et emprise du RDC, vus depuis la rue. Les murs sont inclus, la cour ouverte au RDC est déduite. Confirmez seulement si ces définitions correspondent au document local.",
          "Ground-floor setbacks and footprint seen from the street. Walls are included and an open ground court is excluded. Confirm only if your local document uses these definitions.")}</p>
        <label className="flex items-start gap-2"><input type="checkbox" data-testid="reg-confirm" checked={!!draft.confirmed}
          disabled={!valid || !identified} onChange={e=>set({confirmed:e.target.checked})}/>
          {tr("J’ai relu les cotes et l’identification de la parcelle sur le document approuvé.",
            "I checked the dimensions and lot details against the approved document.")}</label>
        {!identified && <p className="mt-1" style={muted}>
          {tr("Pour confirmer, renseignez la commune, la zone, le lot, la tranche, le type et la référence.",
            "To confirm, enter municipality, zone, lot, phase, type and reference.")}</p>}
      </details>
      <Library endpoint={endpoint} tr={tr} selected={draft.source_ids || []} change={ids=>change({...draft,source_ids:ids})}/>
      <LinkedClauses {...{draft,update,tr}}/>
      <p style={muted}>{tr("Sur un PDF local, les clauses explicites en texte natif peuvent être reliées au lot après relecture. Les scans, guides et références du catalogue restent indicatifs.",
        "Explicit local text clauses can be linked after review. Scans, guides and catalogue references are informational.")}
        {" "}<a className="underline" target="_blank" rel="noopener noreferrer" href="https://aum.docurbainonline.com/index.php?lang=fr">{tr("Géoportail de Marrakech","Marrakech planning portal")}</a>
      </p>
      <RegulationReader {...{draft,update}} endpoint={endpoint} tr={tr} reference={draft.reference}
        selected={draft.source_ids || []} choose={id=>set({source_ids:[...(draft.source_ids || []),id]})}
        cite={reference=>set({reference})}/>
    </details>
    {outdated(draft) && <p role="alert" style={danger}>{tr("La parcelle ou la source a changé. Retirez les liens précédents et vérifiez les extraits à nouveau.",
      "Parcel or source changed. Remove previous links and recheck excerpts.")}</p>}
    {!valid && !outdated(draft) && <p role="alert" style={danger}>{zoneError(draft,tr)||tr("Vérifiez les cotes du plan. Valeurs positives limitées à 1 000 m ou 100 %, avec trois décimales au plus.",
      "Check plan dimensions. Use positive values up to 1,000 m or 100%, with at most three decimals.")}</p>}
    {dirty && <PrimaryBtn testId="reg-apply" disabled={!valid} onClick={apply}>
      {tr("Actualiser l’analyse de la parcelle","Refresh lot review")}</PrimaryBtn>}
  </>;
}

export function RegulationFindings({checks,index,label,tr}) {
  const rows = checks?.filter(c=>index==null || c.variant==null || c.variant===index);
  if (!rows?.length) return null;
  const states = {review:tr("À relire","Review"),missing:tr("À compléter","Missing"),warning:tr("Alerte","Warning"),
    checked:tr("Comparé","Compared"),excluded:tr("Écarté","Excluded")};
  const blockers = rows.filter(c=>c.blocking);
  const others = rows.filter(c=>!c.blocking);
  const alerts = others.filter(c=>c.status==="warning");
  const renderCheck = (c,i)=><li key={i} className="border-t pt-2 [overflow-wrap:anywhere]" style={border}>
    <strong>{index==null && Number.isInteger(c.variant) &&
      tr("Variante ","Option ")+String.fromCharCode(65+c.variant)+" · "}{c.label}</strong> ·{" "}
    <span style={c.blocking || c.status==="warning" ? danger : muted}>
      {c.blocking ? tr("Bloquant","Blocked") : states[c.status] || states.review}
    </span>
    <p>{c.detail}</p>
    {c.evidence && <details><summary className="cursor-pointer">{tr("Relire le justificatif","Review evidence")}</summary>
      {c.evidence.table&&<p dir="auto">{c.evidence.table.header} · l. {c.evidence.table.header_line}</p>}
      <p dir="auto">{c.evidence.excerpt}</p>
      {c.evidence.zoning&&<p>{c.evidence.zoning.act} · {tr("Relecture du ","Reviewed on ")}{c.evidence.zoning.checked_on}</p>}
      <p>{Object.values(c.evidence.plot).join(" · ")}</p>
      <p>SHA-256 · {c.evidence.fingerprint}</p></details>}
    {c.source && <p style={muted}>{tr("Source","Source")} · {c.source}</p>}
  </li>;
  return <div className="space-y-1 border-l-2 pl-3 text-xs" style={{borderColor:"var(--org-accent)"}} data-testid="reg-checks">
    {!!blockers.length && <div role="alert" data-testid="reg-blockers">
      <strong className="text-sm">{tr("Contradictions à résoudre","Conflicts to resolve")} ({blockers.length})</strong>
      <ul className="mt-2 space-y-2">{blockers.map(renderCheck)}</ul>
    </div>}
    {!!others.length && <details>
      <summary className="cursor-pointer text-sm font-medium">
        {tr("Contrôles de la parcelle","Lot checks")}{label && " · "+label} ({others.length})
      </summary>
      <ul className="mt-2 space-y-2">{others.map(renderCheck)}</ul>
    </details>}
    {!!alerts.length && <p style={danger}>{alerts.length} {(alerts.length===1 ? tr("alerte à vérifier","warning to check") : tr("alertes à vérifier","warnings to check"))} · {alerts[0].label}</p>}
    <p style={muted}>{tr("Vérifications indicatives. La conformité reste à établir par l’architecte.",
      "Indicative checks. The architect must still establish compliance.")}</p>
  </div>;
}
