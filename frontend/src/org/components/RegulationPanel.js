import { useState } from "react";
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

// Keep tentative editing (including French decimals) separate from the signed review.
export function territoryPayload(draft) {
  const data = {};
  for (const key of [...plotKeys,"note"]) if (draft[key]?.trim()) data[key] = draft[key].trim();
  if (draft.source_ids?.length) data.source_ids = draft.source_ids;
  for (const [key,raw] of Object.entries(draft.measurements || {})) {
    if (!raw.trim()) continue;
    const value = metres(raw);
    if (value===null) return null;
    if (!data.measurements) data.measurements = {};
    data.measurements[key] = value;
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

function RegulationReader({endpoint,tr}) {
  const [file,select] = useState(null);
  const [start,page] = useState("1");
  const [reading,setReading] = useState(null);
  const [lang,ocr] = useState("fra+ara");
  const [error,fail] = useState("");
  const [loading,wait] = useState(false);
  function pick(file) {
    select(null); setReading(null); fail(""); page("1");
    if (!file) return;
    if (!/\.pdf$/i.test(file.name) || !file.size || file.size>pdfLimit) {
      fail(tr("Choisissez un PDF non vide de 16 Mio maximum.","Choose a non-empty PDF up to 16 MiB."));
    } else select(file);
  }
  async function read(first) {
    if (!file || loading) return;
    wait(true); fail(""); page(String(first)); setReading(null);
    try {
      const {data} = await api.post(endpoint+"regulations/read",file,{
        params:{start:first,count:3,ocr_lang:lang},timeout:150000,headers:{"Content-Type":"application/pdf"},
      });
      if (!data?.pages?.length) throw new Error();
      setReading(data);
    } catch (e) {
      const message = e.response?.data?.detail;
      fail(typeof message==="string" ? message : tr("Lecture impossible. Vérifiez la page et le PDF.","Could not read this PDF. Check the page and file."));
    } finally { wait(false); }
  }
  return <details className="border-t pt-2" style={border}>
    <summary className="cursor-pointer font-medium">{tr("Lire un PDF réglementaire","Read a regulation PDF")}</summary>
    <p className="my-2" style={muted}>{tr("Français et arabe, 16 Mio maximum. « Lire » envoie le PDF au serveur du studio pour consulter jusqu’à trois pages. Cette lecture reste séparée du cahier des charges.",
      "French and Arabic, up to 16 MiB. Read sends the file to the studio server to display up to three pages. This is separate from your project brief.")}</p>
    <fieldset disabled={loading} className="min-w-0 space-y-2">
      <input type="file" accept="application/pdf,.pdf" data-testid="reg-file" className="w-full min-w-0"
        aria-label={tr("PDF réglementaire","Regulation PDF")} onChange={e=>pick(e.target.files?.[0])}/>
      {file && <div className="flex flex-wrap items-end gap-2">
        <label>{tr("À partir de la page","Start page")}
          <input type="number" min={1} step={1} value={start} onChange={e=>page(e.target.value)}
            className={input+" max-w-28"} style={field} data-testid="reg-page"/>
        </label>
        <label>{tr("Langue du scan","Scan language")}
          <select data-testid="reg-ocr" value={lang} onChange={e=>{ocr(e.target.value);setReading(null);fail("");}}
            className={input+" max-w-52"} style={field}>
            <option value="fra+ara">{tr("Français et arabe","French and Arabic")}</option>
            <option value="fra">{tr("Français","French")}</option>
            <option value="ara">{tr("Arabe","Arabic")}</option>
          </select>
        </label>
        <GhostBtn testId="reg-read" disabled={!Number.isSafeInteger(Number(start)) || Number(start)<1}
          onClick={()=>read(Number(start))}>{tr("Lire","Read")}</GhostBtn>
      </div>}
      {loading && <p role="status">{tr("Lecture en cours. Un scan peut prendre jusqu’à deux minutes.","Reading. A scan can take up to two minutes.")}</p>}
      {error && <p role="alert" style={danger}>{error}</p>}
      {reading && <div className="space-y-2" data-testid="reg-reading">
        <p style={muted}>{tr("Extraits indicatifs à vérifier dans l’original.","Check these indicative excerpts against the original.")}</p>
        {reading.partial && <p style={danger}>{tr("Lecture partielle. Poursuivez à la page indiquée ou vérifiez les erreurs ci-dessous.","Partial reading.")}</p>}
        {!!reading.matches?.length && <p>{tr("Textes possibles","Possible matches")} · {reading.matches.map(m=>m.id+" · "+m.title).join(" / ")}</p>}
        {reading.pages.map(d=><details key={d.page} className="rounded-lg border p-2" style={border}>
          <summary className="cursor-pointer">p. {d.page} / {reading.total} · {method(d.source,tr)}</summary>
          {d.reason && <p style={danger}>{unreadable(d.reason,tr)}</p>}
          <div className="max-h-60 space-y-2 overflow-y-auto">
            {d.signals?.map((s,i)=><p key={i} dir="auto"><strong>{s.reference}</strong> {s.excerpt}</p>)}
            {d.text && <p dir="auto" className="whitespace-pre-wrap [overflow-wrap:anywhere]" style={muted}>{d.text}</p>}
          </div>
        </details>)}
        {reading.next && <GhostBtn testId="reg-next" onClick={()=>read(reading.next)}>
          {tr("Continuer à la page ","Continue on page ")}{reading.next}</GhostBtn>}
      </div>}
    </fieldset>
  </details>;
}

export default function RegulationPanel({endpoint,tr,draft,change,dirty,apply,valid}) {
  const labels = {city:tr("Commune","Municipality"),zone:tr("Zone","Zone"),lot:tr("Lot","Lot"),
    phase:tr("Tranche","Phase"),reference:tr("Plan approuvé, référence et page","Approved plan reference and page"),
    note:tr("Note de renseignements urbanistiques","Planning information note")};
  const dimensions = {max_height:tr("Hauteur maximale","Maximum height"),road_width:tr("Emprise de la voie","Street width"),
    court_width:tr("Largeur de cour","Court width"),court_depth:tr("Profondeur de cour","Court depth")};
  const set = patch=>change({...draft,confirmed:false,...patch});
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
            <option value="R+3 C">R+3 · {tr("Commerce","Shop")}</option>
          </select>
        </label>
        {["reference","note"].map(textField)}
      </div>
      <details className="border-t pt-2" style={border}>
        <summary className="cursor-pointer font-medium">{tr("Cotes du plan approuvé","Approved plan dimensions")}</summary>
        <div className="my-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {Object.entries(dimensions).map(([key,label])=>{
            const raw = draft.measurements?.[key] || "";
            return <label key={key} className="min-w-0">{label} (m)
              <input type="text" inputMode="decimal" maxLength={10} data-testid={"reg-"+key} className={input} style={field}
                value={raw} aria-invalid={!!raw.trim() && metres(raw)===null}
                onChange={e=>set({measurements:{...draft.measurements,[key]:e.target.value}})}/>
            </label>;
          })}
        </div>
        <label className="flex items-start gap-2"><input type="checkbox" data-testid="reg-confirm" checked={!!draft.confirmed}
          disabled={!valid || !identified} onChange={e=>set({confirmed:e.target.checked})}/>
          {tr("J’ai relu les cotes et l’identification de la parcelle sur le document approuvé.",
            "I checked the dimensions and lot details against the approved document.")}</label>
        {!identified && <p className="mt-1" style={muted}>
          {tr("Pour confirmer, renseignez la commune, la zone, le lot, la tranche, le type et la référence.",
            "To confirm, enter municipality, zone, lot, phase, type and reference.")}</p>}
      </details>
      <Library endpoint={endpoint} tr={tr} selected={draft.source_ids || []} change={ids=>change({...draft,source_ids:ids})}/>
      <RegulationReader endpoint={endpoint} tr={tr}/>
    </details>
    {!valid && <p role="alert" style={danger}>{tr("Vérifiez les cotes du plan. Saisissez une valeur positive de 1 000 m maximum avec trois décimales au plus.",
      "Check plan dimensions. Use a positive value up to 1,000 m with at most three decimal places.")}</p>}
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
