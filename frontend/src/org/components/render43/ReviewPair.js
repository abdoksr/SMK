import {useState} from "react";

export default function ReviewPair({pair,fr,accept,reject,disabled}){
  const [cut,slide]=useState(50),[ok,check]=useState(false);
  const t=(a,b)=>fr?a:b;
  const {result,source,shot}=pair;
  return <section className="space-y-2 rounded-lg border p-3" data-testid="render-pair" aria-live="polite">
    <strong>{t("Comparaison avec la vue brute","Compare with unedited image")}</strong>
    <div style={{aspectRatio:"8/5"}} className="relative overflow-hidden rounded-lg">
      <img className="w-full" src={source.url} alt={t("Brut","Original")}/>
      <img className="absolute inset-0 w-full" src={shot.url} alt={t("Retouche","Edit")} style={{clipPath:"inset(0 "+(100-cut)+"% 0 0)"}}/>
      {result.zones.map(({x,y,delta,loss})=><span key={x+8*y} aria-hidden="true"
        title={(loss?t("Disparition","Loss"):t("Ajout","Addition"))+" · "+delta+" %"}
        style={{position:"absolute",left:x*12.5+"%",top:y*20+"%",width:"12.5%",height:"20%",
          boxShadow:"inset 0 0 0 2px "+(loss?"#ffbb56":"#61e1f7"),background:"#0002"}}/>)}
      <span className="absolute inset-y-0 border-white border-l-2" style={{left:cut+"%"}}/>
    </div>
    <label className="block">{t("Finition IA à gauche · original à droite","AI finish left · original right")}
      <input type="range" className="w-full" value={cut} onChange={e=>slide(+e.target.value)}/>
    </label>
    {result.enough?<p>{t("Contours disparus","Missing edges")} {result.missing} % · {t("nouveaux contours","new edges")} {result.added} %</p>
      :<p>{t("Contraste insuffisant pour mesurer les contours.","Not enough edges to measure.")}</p>}
    {result.zones.length>0&&<p data-testid="render-zones">{result.zones.length} / 40 · {t("Zones à revoir. Orange pour les pertes de contours, bleu pour les ajouts.","Areas to check. Orange marks losses, blue marks additions.")}</p>}
    <p>{t("Repérage indicatif à 320 × 200 px. Un changement de texture peut déclencher une alerte. Un défaut local peut passer inaperçu.","Coarse check at 320 × 200 px. Texture can cause an alert and local changes can escape detection.")}</p>
    {result.pass?<label className="block"><input type="checkbox" data-testid="render-attest" checked={ok} onChange={e=>check(e.target.checked)}/> {t("J’ai vérifié le cadrage, les baies, les murs, les volumes et le mobilier fixe.","I checked camera, openings, walls, volumes and fixed furniture.")}</label>:
      <strong className="block">{t("Ajout bloqué. Vérifier la source ou refaire la finition.","Blocked. Check the original or redo the finish.")}</strong>}
    <div className="flex flex-wrap gap-2">
      {result.pass&&<button type="button" className="min-h-10 rounded border px-3 disabled:opacity-40" data-testid="render-accept" disabled={disabled||!ok} onClick={accept}>{t("Conserver les deux vues","Keep both views")}</button>}
      <button type="button" className="min-h-10 rounded border px-3" data-testid="render-reject" onClick={reject}>{t("Écarter la retouche","Reject edit")}</button>
    </div>
  </section>;
}
