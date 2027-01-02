import {useState} from "react";
import api from "@/org/lib/api";
import { GhostBtn, PrimaryBtn } from "./kit";

export function withHinge(payload,tag,side){
  const hinges={...payload.hinges};
  if(side==="auto")delete hinges[tag];
  else hinges[tag]=side;
  return {...payload,hinges};
}

export default function StudioDoor({floor,fr,run,busy,path,payload,apply,approved}){
  const [selected,select]=useState("");
  const [candidate,review]=useState(null);
  const t=(a,b)=>fr?a:b;
  const door=floor.doors.find(d=>d.tag===selected)||floor.doors[0];
  if(!door||!payload.studio||!approved)return null;
  const current=door.hinge==="left";
  const forced=payload.hinges?.[door.tag];
  function check(side){
    const next=withHinge(payload,door.tag,side);
    review(null);
    run(async()=>{
      const {data}=await api.post(path+"/levels/review",next);
      review({next,data});
    });
  }
  const measurable=floor.measurements?.rooms;
  const room=d=>measurable?.find(r=>r.cell===d.cell)?.name;
  return <div className="min-w-0 space-y-2 border-t pt-3" style={{borderColor:"var(--org-border)"}}>
    <label className="block text-xs font-semibold">{t("Vérifier un pivot","Review one hinge")}
      <select className="mt-1 min-h-11 w-full min-w-0 rounded-lg border px-2 text-sm" disabled={busy}
        style={{background:"var(--surface)",borderColor:"var(--org-border)"}}
        value={door.tag} data-testid="studio-door" onChange={e=>{select(e.target.value);review(null);}}>
        {floor.doors.map(d=><option key={d.tag} value={d.tag}>{d.tag} · {room(d)||d.cell} · {d.hinge==="left"?t("Gauche","Left"):t("Droite","Right")}</option>)}
      </select>
    </label>
    <p>{forced?t("Pivot choisi manuellement","Manual hinge"):t("Proposition automatique","Suggested hinge")}
      {" · "}{door.width_mm} / {door.clear_mm} mm
      {door.obstacle_mm!=null&&" · "+t("Distance entre débattement et mobilier","Swing to furniture")+" "+door.obstacle_mm+" mm"}</p>
    {!door.preferred&&<p>{t("Revoir le pivot selon la circulation, la vue et le mobilier.","Review the swing against the approach, sight line and furniture.")}</p>}
    {door.alternatives>1?<GhostBtn testId="studio-flip" disabled={busy} onClick={()=>check(current?"right":"left")}>
      {current?t("Tester les gonds à droite","Test right hinges"):t("Tester les gonds à gauche","Test left hinges")}</GhostBtn>
      :<p>{t("Le pivot opposé rencontre un obstacle. Revoir la position de la porte.","Opposite swing obstructed. Review the opening position.")}</p>}
    {forced&&<GhostBtn testId="studio-auto" disabled={busy} onClick={()=>check("auto")}>{t("Retester le choix automatique","Retest automatic choice")}</GhostBtn>}
    {candidate&&<div role="status" className="space-y-2 break-words rounded-lg p-2" style={{background:"var(--bg)"}}>
      {candidate.data.feasible&&candidate.data.token?<>
        {candidate.data.checks.map((message,i)=><p key={i}>{message}</p>)}
        <PrimaryBtn testId="studio-accept-door" disabled={busy} onClick={()=>apply(candidate.next,candidate.data)}>
          {t("Confirmer cette variante","Confirm this option")}</PrimaryBtn></>
        :<p>{candidate.data.issues?.[0]?.message||t("Pivot incompatible. Plan conservé.","Incompatible hinge. Current plan retained.")}</p>}
      <GhostBtn disabled={busy} onClick={()=>review(null)}>{t("Annuler","Cancel")}</GhostBtn>
    </div>}
  </div>;
}
