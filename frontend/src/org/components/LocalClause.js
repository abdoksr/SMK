import {useEffect, useState} from "react";
import {zoningOf,changedZone,zoneError} from "./ZoningReview";
import api from "@/org/lib/api";
import { GhostBtn } from "./kit";

const fields=["city","zone","phase","lot","usage","reference","note"];
const names={
  stair_width:["Largeur minimale de volée","Minimum flight width"],
  stair_rise:["Hauteur maximale de marche","Maximum riser height"],
  stair_going:["Giron minimal","Minimum going"],
  window_width:["Largeur brute minimale de baie de fenêtre","Minimum rough window opening width"],
  height:["Hauteur totale maximale","Maximum total height"],
  coverage:["Emprise maximale du RDC","Maximum ground coverage"],
  court_area:["Surface minimale de cour","Minimum courtyard area"],
  court_span:["Petit côté minimal de cour","Minimum short side of courtyard"],
  front_setback:["Recul minimal sur rue","Minimum street setback"],
  back_setback:["Recul minimal au fond","Minimum rear setback"],
  left_setback:["Recul minimal à gauche","Minimum left setback"],
  right_setback:["Recul minimal à droite","Minimum right setback"]
};
const input="rounded-lg border p-2 w-full text-sm";
const style={borderColor:"var(--org-border)",color:"var(--ink)",background:"var(--surface)"};
const danger={color:"var(--danger)"};
const plotOf=draft=>Object.fromEntries(fields.map(k=>[k,(draft[k]||"").trim()]));
export const outdated=draft=>draft.links?.some(link=>changedZone(draft.zoning,link)||fields.some(k=>link.plot[k]!==plotOf(draft)[k]));

export function LocalClause({endpoint,tr,row,draft,update,fingerprint}) {
  const {proof,targets,unit}=row.local;
  const [state,edit]=useState({target:targets.length===1 ? targets[0] : "",edition:"",readback:"",checked:false});
  const [busy,wait]=useState(false);
  const [error,fail]=useState("");
  const [active,setActive]=useState(null);
  const plot=plotOf(draft);
  const zoning=zoningOf(draft.zoning);
  const current=JSON.stringify([plot,zoning]);
  const {target,edition,readback,checked}=state;
  const list=draft.links || [];
  const done=list.some(l=>l.target===target && l.fingerprint===fingerprint && l.page===row.page && l.line===row.line);
  const ready=Object.values(plot).every(Boolean)&&!zoneError(draft,tr)&&(!row.zone||zoning);
  const set=patch=>{edit({...state,checked:false,...patch});fail("");};
  useEffect(()=>{
    const job=new AbortController();
    setActive(job);
    edit(s=>({...s,checked:false}));
    return ()=>job.abort();
  },[current,proof,draft]);
  async function attach() {
    const job=active;
    if (!job || job.signal.aborted || !checked) return;
    wait(true);fail("");
    try {
      const {data}=await api.post(endpoint+"regulations/link",{...state,plot,proof,...(zoning?{zoning}:{})},
        {timeout:15000,signal:job.signal});
      if (!job.signal.aborted) update([...list,data]);
    } catch(e) {
      const message=e.response?.data?.detail;
      if (!job.signal.aborted) fail(typeof message==="string" ? message : tr("Liaison impossible. Relisez la page.","Could not link. Check the page."));
    } finally {wait(false);}
  }
  return <details className="my-2 rounded-lg border p-2" style={style}>
    <summary className="cursor-pointer font-medium">{done ? tr("Seuil lié au lot","Limit linked") :
      tr("Comparer ce seuil à l’esquisse","Compare this limit with the sketch")}</summary>
    {!ready ? <p>{tr("Complétez la parcelle et la note. Pour un tableau, ouvrez « Vérifier le plan et la note du lot ».",
      "Complete the parcel and note. For a table, check the plan and parcel note first.")}</p> :
    <fieldset disabled={busy} className="mt-2 space-y-2">
      <p>{Object.values(plot).join(" · ")}</p>
      <label className="block">{tr("Mesure sur l’esquisse","Drawing measurement")}
        <select style={style} className={input} value={target} onChange={e=>set({target:e.target.value})}>
          {targets.length>1 && <option value="">{tr("Choisir le côté depuis la rue","Choose side from street")}</option>}
          {targets.map(key=><option key={key} value={key}>{tr(...names[key])}</option>)}
        </select>
      </label>
      <p>{target==="height" ? tr("Hauteurs cumulées, volume de terrasse inclus.","Summed storeys including rooftop enclosure.") :
        target==="window_width" ? tr("Largeur brute de la baie la plus étroite sur le plan. Surface vitrée et ventilation à vérifier séparément.",
          "Narrowest rough window opening on the plan. Check glazing area and ventilation separately.") :
        target==="stair_rise" ? tr("À chaque niveau, hauteur à franchir divisée par le nombre de contremarches. Comparaison avant arrondi.",
          "Storey height divided by riser count on each level. Compared before rounding.") :
        target.startsWith("stair_") ? tr("Valeur minimale sur les volées montantes de chaque variante. Vérifier les finitions sur la coupe.",
          "Minimum across ascending flights of each variant. Check finishes on the section.") :
        target==="coverage" ? tr("Murs inclus, cour ouverte au RDC déduite.","Including walls and excluding the open ground courtyard.") :
        target.startsWith("court") ? tr("Vide rectangulaire continu depuis le niveau de départ de la cour.","Continuous rectangular void from first courtyard level.") :
        tr("Du bord du terrain à l’enveloppe du RDC, terrain rectangulaire.","Rectangular plot boundary to ground-floor envelope.")}</p>
      <label className="block">{tr("Règlement local, édition et date de référence","Local code, edition and reference date")}
        <input style={style} className={input} data-testid="reg-edition" maxLength={120} value={edition} onChange={e=>set({edition:e.target.value})}/>
      </label>
      <label className="block">{tr("Valeur relue sur l’original","Value checked on original")} ({unit})
        <input style={style} className={input} data-testid="reg-readback" maxLength={10} inputMode="decimal" value={readback} onChange={e=>set({readback:e.target.value})}/>
      </label>
      <label className="flex gap-2 items-start">
        <input type="checkbox" data-testid="reg-checked" checked={checked} onChange={e=>set({checked:e.target.checked})}/>
        {tr("J’ai vérifié l’article, sa validité pour ce lot, les exceptions, l’unité et la méthode de mesure.",
          "I checked this article, its applicability to this lot, exceptions, units and measurement method.")}
      </label>
      <GhostBtn testId="reg-link" disabled={!checked || done || !target || edition.trim().length<3 || !readback.trim() || list.length>=12}
        onClick={attach}>{tr("Lier au lot","Link to lot")}</GhostBtn>
      {error && <p role="alert" style={danger}>{error}</p>}
    </fieldset>}
  </details>;
}

export function LinkedClauses({draft,update,tr}) {
  if (!draft.links?.length) return null;
  return <div className="space-y-2 break-words" data-testid="reg-linked">
    <strong>{tr("Seuils locaux relus","Reviewed local limits")} · {draft.links.length}/12</strong>
    {draft.links.map((r,i)=><div key={r.receipt} className="border-t pt-2" style={style}>
      <p>{tr(...names[r.target])} · {r.value} {r.unit} · {r.edition} · {r.article} · p. {r.page} · l. {r.line} · PDF {r.fingerprint.slice(0,16)}</p>
      {r.document_pages>1&&<p>{tr("Recherche de renvois dans le PDF","PDF cross-reference screening")} · {r.document_pages} pages</p>}
      {r.table&&<p dir="auto">{r.table.header} · {tr("colonne","column")} {r.table.column}</p>}
      <p dir="auto">{r.excerpt}</p>
      <GhostBtn onClick={()=>update(draft.links.filter((_,j)=>i!==j))}>{tr("Retirer le lien","Remove link")}</GhostBtn>
    </div>)}
    <p>{tr("Liens limités à cette étude. Charger un autre PDF conserve les extraits liés pour la comparaison.",
      "Links apply to this study. Reading a different PDF keeps linked excerpts for comparison.")}</p>
  </div>;
}
