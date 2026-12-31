import { useMemo, useRef, useState } from "react";
import { ClipboardCheck, Download, FolderOpen } from "lucide-react";
import { GhostBtn, PrimaryBtn } from "./kit";
import { downloadLocal } from "./studyFiles";
import {
  blankReview, fields, kinds, number, phases, profile, progressLabels, readDraft,
  references, reviewKey, reviewOf, ruleLabels, saveDraft, updateRule, updateSite,
} from "./permitModel";
import PermitClauses from "./PermitClauses";
import { notes, permitHtml, showMargin } from "./permitReport";

const border={borderColor:"var(--org-border)"};
const muted={color:"var(--ink-muted)"};
const strong={color:"var(--org-accent)"};
const danger={color:"var(--danger)"};
const fieldStyle={...border,color:"var(--ink)",background:"var(--surface)"};
const field="block w-full min-w-0 rounded-lg border px-2 py-2 text-sm";
const layout="grid min-w-0 gap-3 sm:grid-cols-2 lg:grid-cols-3";
const numberIds=["datum","roof","plot"];

function Input({label,id,value,onChange,decimal=false,max=100,invalid=false,placeholder=""}) {
  return <label className="block min-w-0 space-y-1">
    <span className="text-xs font-medium">{label}</span>
    <input className={field} style={fieldStyle} data-testid={"permit-"+id}
      value={value} inputMode={decimal?"decimal":"text"} autoComplete="off"
      maxLength={decimal?12:max} aria-invalid={invalid} placeholder={placeholder}
      onChange={e=>onChange(e.target.value)}/>
  </label>;
}

function Pick({label,id,value,choices,onChange}) {
  return <label className="block min-w-0 space-y-1">
    <span className="text-xs font-medium">{label}</span>
    <select value={value} className={field} style={fieldStyle} data-testid={"permit-"+id}
      onChange={e=>onChange(e.target.value)}>
      {choices.map(([val,text])=><option key={val} value={val}>{text}</option>)}
    </select>
  </label>;
}

function RuleRow({row,fr,onChange}) {
  const {id,label,op,unit,actual,ref,status,margin}=row;
  const tr=(a,b)=>fr?a:b;
  const lang=fr?0:1;
  const enabled=["match","exceeded","unchecked"].includes(status);
  const title=label[lang];
  return <div role="group" aria-label={title} className="min-w-0 space-y-2 border-t pt-3" style={border}>
    <div className="grid min-w-0 items-center gap-2 sm:grid-cols-3">
      <div>
        <div className="text-xs font-medium">{title}</div>
        <span className="text-base font-semibold tabular-nums">{number(actual,fr)} {unit}</span>
      </div>
      <Input label={(op==="min"?"Minimum":"Maximum")+(unit?" ("+unit+")":"")}
        id={"threshold-"+id} value={ref.value} decimal invalid={status==="invalid"}
        onChange={value=>onChange({value})}/>
      <div data-testid={"permit-state-"+id} className="text-xs font-medium"
        style={["exceeded","invalid"].includes(status)?danger:status==="match"?strong:muted}>
        {ruleLabels[status][lang]}
        {margin!==null && <p className="mt-1">{showMargin(row,fr)}</p>}
      </div>
    </div>
    {(ref.value || ref.kind || ref.document || ref.page) && <div className="space-y-2 rounded-lg p-2" style={{background:"var(--bg)"}}>
      <div className={layout}>
        <Pick id={"kind-"+id} label={tr("Portée","Scope")} value={ref.kind}
          choices={[["",tr("Choisir","Select")],...Object.entries(kinds).map(([v,l])=>[v,l[lang]])]}
          onChange={kind=>onChange({kind})}/>
        <Input label={tr("Document et version","Document and version")} id={"document-"+id}
          value={ref.document} onChange={document=>onChange({document})}/>
        <Input label={tr("Page ou article","Page or article")} id={"page-"+id} value={ref.page}
          onChange={page=>onChange({page})}/>
      </div>
      <label className="flex items-start gap-2 text-xs">
        <input type="checkbox" className="mt-0.5" disabled={!enabled}
          checked={enabled && ref.checked} data-testid={"permit-check-"+id}
          onChange={e=>onChange({checked:e.target.checked})}/>
        {tr("J’ai vérifié pour ce lot la valeur, l’unité, le mode de calcul et les exceptions.",
          "I checked the value, unit, calculation method and exceptions for this lot.")}
      </label>
    </div>}
  </div>;
}

function Checklist({items,fr,change}) {
  const tr=(a,b)=>fr?a:b;
  const lang=fr?0:1;
  return <div className="min-w-0 space-y-2">
    <p className="text-xs" style={muted}>{notes(fr).checklist}</p>
    {phases.map((title,i)=>{
      const list=items.filter(item=>item.phase===i);
      return <details key={i} open={i===0} className="min-w-0 space-y-3 rounded-lg border p-3" style={border}>
        <summary data-testid={"permit-phase-"+i} className="cursor-pointer font-medium">
          {title[lang]} · {list.filter(x=>x.done).length}/{list.length}
        </summary>
        {list.map(item=><div key={item.id} className="grid min-w-0 gap-2 border-t pt-2 sm:grid-cols-2" style={border}>
          <Pick label={item.label[lang]} id={"item-"+item.id} value={item.status}
            choices={Object.entries(progressLabels).filter(([id])=>id!=="exempt" || item.optional)
              .map(([id,l])=>[id,l[lang]])}
            onChange={status=>change(item.id,{status,note:["exempt","seen"].includes(status) &&
              ["exempt","seen"].includes(item.status) ? "" : item.note})}/>
          <Input id={"note-"+item.id} label={item.status==="exempt"?tr("Motif de l’exclusion","Reason for exclusion"):
            item.status==="seen"?tr("Référence de la pièce","Document reference"):tr("Note ou action","Note or action")}
            value={item.note} max={180} invalid={item.needsNote} onChange={note=>change(item.id,{note})}/>
          {item.needsNote && <p className="text-xs sm:col-span-2" style={danger}>
            {tr("Sans justification, ce point reste ouvert.","This item stays open without evidence.")}</p>}
        </div>)}
      </details>;
    })}
  </div>;
}

function Panel({floors,fr,fingerprint,canExport,scoped,dirty}) {
  const tr=(a,b)=>fr?a:b;
  const lang=fr?0:1;
  const [values,set]=useState(blankReview);
  const [tab,go]=useState("rules");
  const [error,warn]=useState("");
  const [info,tell]=useState("");
  const picker=useRef(null);
  const pending=useRef(null);
  const [loading,reading]=useState(false);
  const {site}=values;
  const review=reviewOf(floors,values);
  const {metrics,items,rows,done,problems}=review;
  const help=notes(fr);
  const mismatches=rows.filter(r=>r.status==="exceeded").length;
  const invalid=Object.values(metrics.invalid).some(Boolean);
  function update(next) {
    if(dirty)dirty.current=true;
    warn("");tell("");set(next);
  }
  function load(file) {
    const fail=()=>{reading(false);warn(tr("Fichier illisible ou format non reconnu.","Unreadable file or invalid format."));};
    if (!scoped || !file || loading) return;
    warn("");tell("");
    if (!/\.json$/i.test(file.name) || file.size>65536 || !file.size) return fail();
    if(JSON.stringify(values)!==JSON.stringify(blankReview()) &&
      !window.confirm(tr("Remplacer les saisies de cette fiche par le brouillon local ?",
        "Replace the current review with this local draft?"))) return;
    reading(true);
    const reader=new FileReader();
    pending.current=reader;
    reader.onerror=fail;
    reader.onload=()=>{
      if(pending.current!==reader) return;
      reading(false);
      try {
        update(readDraft(reader.result,fingerprint));
        tell(tr("Brouillon repris. Les sources et les pièces sont à confirmer de nouveau.",
          "Draft opened. Confirm the references and documents again."));
      } catch(e) {
        if(e.message==="stale") warn(tr("Projet ou géométrie différents. Cette fiche ne peut pas être reprise.",
          "Project or geometry changed. This draft cannot be used."));
        else fail();
      }
    };
    reader.readAsText(file);
  }
  function transfer(found,source) {
    const ids=Object.keys(found);
    if(ids.some(id=>Object.values(values.rules[id]).some(Boolean)) &&
      !window.confirm(tr("Remplacer les seuils correspondants et retirer leurs confirmations ?",
        "Replace matching limits and remove their confirmations?"))) return false;
    update(ids.reduce((state,id)=>updateRule(state,id,{...source,value:found[id]}),values));
    return true;
  }
  function save(draft) {
    if(!canExport || loading || (draft && !scoped)) return;
    try {
      if(draft) {
        downloadLocal(new Blob([saveDraft(fingerprint,values)],{type:"application/json"}),"SMK-Brouillon-permis.json");
      } else {
        const html=permitHtml(floors,values,fingerprint,fr);
        downloadLocal(new Blob([html],{type:"text/html;charset=utf-8"}),"SMK-Revue-permis.html");
      }
      warn("");
      if(draft&&dirty)dirty.current=false;
      tell(draft?tr("Conservez le fichier privé avec ce projet.","Keep this private file with this project."):
        tr("Ouvrez la fiche HTML puis choisissez Imprimer pour créer un PDF.","Open the HTML report and select Print to save a PDF."));
    } catch {
      warn(tr("Impossible de créer le fichier dans ce navigateur.","Cannot create the file in this browser."));
    }
  }
  return <details className="min-w-0 space-y-3 rounded-lg border p-3 text-sm" style={border} data-testid="permit-review">
    <summary className="cursor-pointer font-medium" data-testid="permit-toggle">
      {tr("Permis de construire · Maroc","Building permit · Morocco")}
      <span className="ml-2 text-xs" style={muted}>{done}/{items.length} {tr("points traités","items addressed")}</span>
    </summary>
    <p className="text-xs" style={muted}>{help.intro}</p>
    <div className="flex flex-wrap gap-2" role="group" aria-label={tr("Revue du dossier","Permit review")}>
      {[["rules",tr("Lot et seuils","Site and limits")],["file",tr("Pièces du dossier","Documents")]].map(([key,title])=>
        <button key={key} type="button" aria-pressed={tab===key} data-testid={"permit-tab-"+key}
          style={tab===key?{...strong,borderColor:"var(--org-accent)"}:border}
          className="rounded-lg border px-3 py-2 text-sm font-medium" onClick={()=>go(key)}>{title}</button>)}
    </div>
    <div role="status" data-testid="permit-summary" className="space-y-1 rounded-lg p-3 text-xs" style={{background:"var(--bg)"}}>
      <p className="font-semibold" style={review.blocked || invalid || problems?danger:strong}>
        {tr("Seuils comparés","Limits compared")} {rows.length-review.pending}/{rows.length}
        {" · "}{tr("Écarts","Mismatches")} {mismatches}
        {" · "}{tr("Pièces à obtenir ou corriger","Missing or flagged items")} {problems}
      </p>
      {!review.context && <p>{tr("Précisez la commune, le lot et la zone avant de confirmer un seuil.",
        "Enter the municipality, lot and zone before confirming a limit.")}</p>}
      {(!site.registration || !site.operation) && <p>{tr("Précisez le statut foncier et les travaux pour adapter la liste.",
        "Specify registration and work type to adapt the list.")}</p>}
      {(invalid || review.blocked>mismatches) && <p style={danger}>{metrics.plotTooSmall ?
        tr("Le terrain est plus petit que l’emprise brute. Vérifiez la surface.","The site is smaller than the footprint. Check the area."):
        tr("Corrigez les valeurs signalées dans Lot et seuils.","Check the flagged values under Site and limits.")}</p>}
    </div>
    <fieldset disabled={loading} className="min-w-0 space-y-3">
      {tab==="rules" ? <>
        <div className={layout}>
          {Object.entries(fields).map(([id,label])=><Input key={id} id={id} label={label[lang]} value={site[id]}
            decimal={numberIds.includes(id)} invalid={!!metrics.invalid[id]}
            onChange={value=>update(updateSite(values,id,value))}/>)}
          {Object.entries(profile).map(([id,options])=><Pick key={id} id={id} label={options[0][lang]}
            value={site[id]} choices={options.map((l,i)=>[i?String(i):"",i?l[lang]:tr("À préciser","Not specified")])}
            onChange={value=>update(updateSite(values,id,value))}/>)}
        </div>
        <div className="rounded-lg border p-3 text-xs" style={border}>
          <p data-testid="permit-metrics" className="mb-1 font-medium">
            {tr("Emprise","Footprint")} {number(metrics.footprint,fr)} m² · {tr("Cumul brut","Gross total")} {number(metrics.gross,fr)} m²
            {" · "}{tr("Hauteur des niveaux","Storey stack")} {number(metrics.stack,fr)} m
          </p>
          <p style={muted}>{help.measure}</p>
        </div>
        <p className="text-xs" style={muted}>{help.rules}</p>
        <PermitClauses key={JSON.stringify(site)} fr={fr} apply={transfer}/>
        {rows.map(r=><RuleRow key={r.id} fr={fr} row={r} onChange={patch=>update(updateRule(values,r.id,patch))}/>)}
      </> : <Checklist items={items} fr={fr} change={(id,patch)=>update({...values,files:{...values.files,
        [id]:{...values.files[id],...patch}}})}/>}
    </fieldset>
    <div className="flex min-w-0 flex-wrap gap-2 border-t pt-3" style={border}>
      <PrimaryBtn testId="permit-report" disabled={!canExport || loading} onClick={()=>save(false)}>
        <ClipboardCheck size={15}/>{tr("Fiche imprimable","Print report")}</PrimaryBtn>
      {scoped && <>
        <GhostBtn testId="permit-save" disabled={!canExport || loading} onClick={()=>save(true)}>
          <Download size={15}/>{tr("Brouillon JSON","JSON draft")}</GhostBtn>
        <GhostBtn testId="permit-load" disabled={loading} onClick={()=>picker.current?.click()}>
          <FolderOpen size={15}/>{tr("Reprendre","Open draft")}</GhostBtn>
        <input type="file" className="hidden" accept=".json,application/json" ref={picker} data-testid="permit-input"
          aria-label={tr("Brouillon local","Local draft")}
          onChange={e=>{load(e.target.files?.[0]);e.target.value="";}}/>
      </>}
    </div>
    {!canExport && <p className="text-xs">{tr("Autorisez l’export de l’étude pour télécharger les fichiers.",
      "Allow export of this study before downloading files.")}</p>}
    {error && <p role="alert" style={danger}>{error}</p>}
    {info && <p role="status">{info}</p>}
    <p className="text-xs" style={muted}>{help.private}</p>
    <p className="flex flex-wrap gap-3 text-xs" style={strong}>
      {references.map(([label,url])=><a target="_blank" rel="noopener noreferrer" key={url} href={url} className="underline">{label} ↗</a>)}
    </p>
  </details>;
}

export default function PermitReview({floors,fr,scope="",canExport=false,dirty}) {
  const fingerprint=useMemo(()=>Array.isArray(floors) && floors.length>=2 && floors.length<=3 &&
    floors.every((f,i)=>f?.level?.index===i && f?.geometry?.walls?.length) ? reviewKey(floors,scope):null,[floors,scope]);
  return fingerprint ? <Panel key={fingerprint} {...{floors,fr,fingerprint,canExport,dirty}} scoped={!!scope}/> : null;
}
