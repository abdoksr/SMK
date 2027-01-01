import {useMemo} from "react";
import {passage,probes} from "./passage";
import {datum} from "./maquette";
import {sectionSpaces} from "../levelVolume";

export default function ModelTools({model,view,settings,change,fr,locked,pick,views}){
  const t=(a,b)=>fr?a:b;
  const {axis,index}=view,{probe,roomNo,furnished}=settings;
  const scan=useMemo(()=>view.study&&!axis&&probe?passage(model,index,probe,furnished):null,
    [model,view.study,index,axis,probe,furnished]);
  const options=views.filter(v=>v.study);
  if(!options.length)return null;
  const current=scan?.spaces.find(s=>s.number===roomNo);
  const cells=model.floors[index]?.cells||[];
  const name=n=>cells.find(c=>c.number===n)?.name||n;
  const {offset,limit,nominal}=datum(model,view,settings);
  const rooms=axis?sectionSpaces(model,axis,offset):[];
  const row="flex flex-wrap gap-1 items-center";
  const border={borderColor:"var(--org-border)"};
  function button(id,label,pressed,fn){
    return <button key={id} type="button" className="min-h-10 rounded-lg border px-2.5 py-1 text-xs font-medium disabled:opacity-40"
      disabled={locked} style={pressed?{...border,background:"var(--org-accent)",color:"white"}:border}
      data-testid={"render-"+id} aria-pressed={pressed} onClick={fn}>{label}</button>;
  }
  return <section className="space-y-2 rounded-xl border p-2" style={border} data-testid="render-model-tools">
    <div className={row}>
      <strong className="mr-1">{t("Maquette 3D","3D study")}</strong>
      {options.map(v=>button(v.id,v.axis?(v.axis==="x"?"A–A":"B–B"):(v.index?"R+"+v.index:t("RDC","Ground")),view.id===v.id,()=>pick(v.id)))}
      {view.study&&button("back-studio",t("Façade","Facade"),false,()=>pick("entry"))}
    </div>
    {view.study&&(axis?<div className="space-y-2">
      <label className="block">{axis==="x"?t("Distance depuis l’ouest","Distance from west"):t("Distance depuis le sud","Distance from south")} · {offset} mm
        <input data-testid="render-cut" className="block w-full min-h-9" disabled={locked}
          type="range" min="5" max="995" step="1" value={settings.cut??Math.round(nominal*1000/limit)} onChange={e=>change({cut:+e.target.value})}/>
      </label>
      <div className={row}>
        {button("datum",t("Coupe du PDF","PDF cut")+" · "+nominal+" mm",offset===nominal,()=>change({cut:null}))}
        {button("straight",t("Vue frontale","Front view"),settings.tilt===-9,()=>change({turn:axis==="x"?20:-17,tilt:-9,zoom:1}))}
      </div>
      {model.floors.map((f,i)=><div key={i}><b>{i?"R+"+i:t("RDC","Ground")}</b>
        {" · "+(rooms.filter(r=>r.z===i*model.H).map(r=>r.name).join(" / ")||"—")}</div>)}
      <p>{t("Les faces brunes indiquent les éléments sectionnés. Mobilier simplifié, hors habillages de façade.","Brown faces mark cut elements. Furniture is simplified. Sections exclude applied facade finishes.")}</p>
    </div>:<div className="space-y-2">
      <div className={row}>
        {button("top",t("Vue haute","High view"),settings.tilt===35,()=>change({turn:0,tilt:35,zoom:1}))}
        {button("fit-out",t("Mobilier","Furniture"),furnished,()=>change({furnished:!furnished}))}
        <strong className="ml-1">{t("Gabarit","Probe")}</strong>
        {button("clear-scan",t("Aucun","Off"),!probe,()=>change({probe:0,roomNo:null}))}
        {probes.map(n=>button("probe-"+n,n/10+" cm",probe===n,()=>change({probe:n,tilt:35,turn:0,zoom:1})))}
      </div>
      {!!probe&&<div aria-live="polite">
        {scan?<><b>{t("Zones rejointes","Zones reached")} · {scan.spaces.filter(s=>s.length!=null).length}/{scan.spaces.length}</b>
          <div className="flex flex-wrap gap-2 items-center pt-1">
            <label className="min-w-0 flex-1">{t("Tracer vers","Trace to")}
              <select data-testid="render-destination" className="block w-full min-w-0 rounded-lg border px-1 py-2 text-xs" disabled={locked}
                style={{...border,background:"var(--surface)",color:"var(--ink)"}} value={current?.number??""} onChange={e=>change({roomNo:+e.target.value||null})}>
                <option value="">{t("Choisir une pièce","Select a room")}</option>
                {scan.spaces.map(s=><option key={s.number} value={s.number}>{name(s.number)}{s.length===null?t(" · non rejointe"," · not reached"):""}</option>)}
              </select>
            </label>
            {!!current&&<b data-testid="render-distance">{current.length==null?t("Aucun tracé","No route"):(current.length/1000).toLocaleString(fr?"fr-FR":"en",{minimumFractionDigits:2})+" m"}</b>}
          </div>
          <p className="mt-1">{index?t("Départ au palier.","Start at landing."):t("Départ dans l’entrée.","Start inside the entrance.")} {t("En vert, positions du centre du carré. Tracé orthogonal vers un point proche du repère de pièce.","Green shows square centre positions. Grid route towards a point near the room label.")}</p>
        </>:<p>{t("Départ impossible à localiser pour ce gabarit.","No starting position found for this size.")}</p>}
        <p>{t("Simulation en plan au pas de 5 cm, portes ouvertes, sans débattement ni contrôle en hauteur. À vérifier sur le projet.","5 cm grid, doors open, no door swing or vertical checks. Verify on the project.")}</p>
      </div>}
      {!probe&&<p>{t("Murs ouverts à 1,25 m. Choisissez un gabarit carré pour examiner les passages avec ou sans mobilier.","Walls cut at 1.25 m. Choose a square probe to explore routes with or without furniture.")}</p>}
    </div>)}
  </section>;
}
