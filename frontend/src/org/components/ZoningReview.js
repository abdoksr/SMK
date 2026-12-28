import {useState} from "react";
import api from "@/org/lib/api";

const style={borderColor:"var(--org-border)",color:"var(--ink)",background:"var(--surface)"};
const danger={color:"var(--danger)"};
const input="mt-1 block min-w-0 w-full rounded-lg border px-2 py-2 text-sm";
const clean=s=>(s||"").trim();
const code=s=>clean(s).toLowerCase().replace(/\s+/g," ");
const keyNames=["plan","act","approved_on","note_date","checked_on","expires_on","note_zone","note_lot"];
export const zoneMatch=(a,b)=>!!code(a)&&code(a)===code(b);
export const zoningOf=z=>z?.plan ? {
  ...Object.fromEntries(keyNames.filter(k=>k!=="expires_on"||z[k]).map(k=>[k,clean(z[k])])),
  confirmed:!!z.confirmed
}:null;
export const changedZone=(z,link)=>{
  const approved=link?.zoning;
  if (!z?.plan) return !!approved;
  return !approved || !z.confirmed || keyNames.some(k=>clean(approved[k])!==clean(z[k]));
};
export function zoneError(draft,tr,verify=true){
  const z=zoningOf(draft.zoning);
  if(!z) return "";
  if(!["city","zone","lot","phase","usage","reference","note"].every(k=>clean(draft[k])))
    return tr("Complétez les sept rubriques du terrain et de la note.","Complete the seven parcel and note fields.");
  if(keyNames.some(k=>k!=="expires_on"&&!z[k]))
    return tr("Renseignez l’acte, les dates, la zone et le lot relus.","Enter the instrument, dates, zone and lot from the note.");
  if(!zoneMatch(z.note_zone,draft.zone)||!zoneMatch(z.note_lot,draft.lot))
    return tr("La zone ou le lot relus diffèrent de la parcelle.","The zone or lot on the note differs from the parcel.");
  if(z.approved_on>z.note_date||z.note_date>z.checked_on|| (z.expires_on && z.expires_on<z.checked_on))
    return tr("Vérifiez l’ordre des dates et la fin de validité.","Check the sequence of dates and the expiry date.");
  if(verify&&!z.confirmed) return tr("Confirmez la relecture du plan et de la note.","Confirm the plan and note review.");
  return "";
}
export function ZoningReview({tr,draft,endpoint,set}){
  const [plans,show]=useState([]);
  const [loading,wait]=useState(false);
  const [error,fail]=useState(false);
  const z=draft.zoning||{};
  const ref=plans.find(p=>p.plan===z.plan);
  async function load(){
    if(loading||plans.length)return;
    wait(true); fail(false);
    try{
      const {data}=await api.get(endpoint+"regulations",{timeout:30000});
      if(!data?.plans?.length)throw Error();
      show(data.plans);
    }catch{fail(true);}finally{wait(false);}
  }
  function update(patch){
    set({zoning:{...z,confirmed:false,...patch}});
  }
  const problem=zoneError(draft,tr,false);
  const field=(key,label,type="text")=><label className="min-w-0">{label}
    <input type={type} style={style} className={input} data-testid={"reg-z-"+key} value={z[key]||""}
      maxLength={100} onChange={e=>update({[key]:e.target.value})}/>
  </label>;
  return <details className="border-t pt-2" style={style} onToggle={e=>{if(e.currentTarget.open)load();}}>
    <summary className="cursor-pointer font-medium" data-testid="reg-zone-review">
      {tr("Vérifier le plan et la note du lot","Check the plan and parcel note")}
      {z.plan && (z.confirmed?tr(" · relus"," · reviewed"):tr(" · à compléter"," · incomplete"))}
    </summary>
    <p className="my-2">{tr("Pour utiliser un tableau par zone, comparez d’abord le plan approuvé et la note de renseignements. La carte est indicative.",
      "Before using a zoning table, compare the approved plan with the planning note. The map is indicative.")}</p>
    <label>{tr("Document d’urbanisme","Planning document")}
      <select className={input} style={style} data-testid="reg-z-plan" value={z.plan||""}
        onChange={e=>set({zoning:e.target.value?{plan:e.target.value}:undefined})}>
        <option value="">{tr("Étude sans contrôle du plan","Study without plan cross-check")}</option>
        {plans.map(plan=><option value={plan.plan} key={plan.plan}>{plan.city} · {plan.label}</option>)}
        <option value="other">{tr("Autre plan documenté","Other documented plan")}</option>
      </select>
    </label>
    {loading&&<p role="status">{tr("Lecture du répertoire…","Loading directory…")}</p>}
    {error&&<button type="button" className="underline" onClick={load}>{tr("Réessayer de charger les fiches","Retry loading plans")}</button>}
    {ref&&<div className="my-2 space-y-1" data-testid="reg-z-source">
      <p>{ref.city} · {ref.act} · {ref.approved_on}{ref.bulletin && " · BO "+ref.bulletin+" · "+ref.published_on}</p>
      <a className="underline" target="_blank" rel="noopener noreferrer" href={ref.url}>
        {tr("Voir la carte de l’Agence urbaine de Marrakech","Open the Marrakech planning agency map")}</a>
      <p>{tr("Répertoire consulté le ","Directory consulted on ")}{ref.snapshot}{tr(". Vérifiez les éventuelles modifications.",". Check for amendments.")}</p>
    </div>}
    {z.plan && <div className="space-y-2 mt-3">
      {z.plan==="other" && <p>{tr("Ce plan nécessite une vérification manuelle auprès de l’agence concernée.",
        "Confirm this plan manually with the local authority.")}</p>}
      <div className="grid gap-2 sm:grid-cols-2">
        {field("act",tr("N° de l’acte relu","Instrument number as printed"))}
        {field("approved_on",tr("Date d’approbation","Approval date"),"date")}
        {field("note_zone",tr("Zone sur la note","Zone on note"))}
        {field("note_lot",tr("Lot sur la note","Lot on note"))}
        {field("note_date",tr("Date de la note","Note date"),"date")}
        {field("expires_on",tr("Fin de validité si indiquée","Expiry if stated"),"date")}
        {field("checked_on",tr("Date de vérification","Review date"),"date")}
      </div>
      <label className="flex items-start gap-2">
        <input type="checkbox" data-testid="reg-z-confirm" disabled={!!problem} checked={!!z.confirmed}
          onChange={e=>update({confirmed:e.target.checked})}/>
        {tr("J’ai recoupé le lot, la zone, les modifications et les exceptions sur les documents en vigueur.",
            "I checked the lot, zone, amendments and exceptions in the applicable documents.")}
      </label>
      {problem&&<p style={danger}>{problem}</p>}
      <p>{tr("Le studio reste responsable du périmètre et de la validité du plan.",
        "The studio must establish the scope and legal validity of the plan.")}</p>
    </div>}
  </details>;
}
