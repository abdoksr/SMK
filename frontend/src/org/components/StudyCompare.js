import { useState } from "react";
import api from "@/org/lib/api";
import { GhostBtn } from "./kit";

const border={borderColor:"var(--org-border)"};
const inks=["#A37943","#1D7774"];
const drawings=plan=>plan.kind==="levels"?plan.floors:[plan];

export function Overlay({a,b,fr}) {
  const [mix,blend]=useState(50);
  const plans=[a,b];
  const points=plans.flatMap(p=>p.cells.flatMap(c=>c.polygon));
  const range=k=>{
    const coords=points.map(v=>v[k]);
    return [Math.min(...coords),Math.max(...coords)];
  };
  const [x,r]=range(0),[y,t]=range(1);
  const margin=Math.max(r-x,t-y,1)*.06;
  const labels=fr?["A · Initial","B · Comparé"]:["A · Initial","B · Comparison"];
  return <div className="space-y-2" data-testid="history-overlay">
    <div className="flex flex-wrap justify-between font-semibold">
      {labels.map((s,i)=><span key={s} style={{color:inks[i]}}>{s} · {(plans[i].usable_area??plans[i].area).toFixed(2)} m²</span>)}
    </div>
    <svg className="mx-auto max-h-[26rem] w-full rounded-lg bg-[#FDFBF7]" aria-label={fr?"Superposition en mm":"Overlay in mm"}
      viewBox={[x-margin,-t-margin,r-x+margin*2,t-y+margin*2].join(" ")} role="img">
      {plans.map((p,i)=><g key={i} transform="scale(1 -1)" opacity={(i?mix:100-mix)/65}
        stroke={inks[i]} fill="none" strokeWidth={1.6} strokeDasharray={i?undefined:"5 4"}>
        {p.cells.map(c=><polygon key={c.number} points={c.polygon.map(pt=>pt.join(",")).join(" ")}
          vectorEffect="non-scaling-stroke" fill={inks[i]} fillOpacity={.035}>
          <title>{c.name} · {c.area} m²</title>
        </polygon>)}
        {Object.entries(p.geometry).map(([k,v])=>Array.isArray(v)&&v.map((line,j)=>
          <polyline key={k+j} points={line.map(pt=>pt.join(",")).join(" ")} vectorEffect="non-scaling-stroke"/>))}
      </g>)}
    </svg>
    <input type="range" aria-label={fr?"Opacité A et B":"Blend A and B"} min="0" max="100" value={mix}
      className="w-full" onChange={e=>blend(Number(e.target.value))}/>
    <p className="text-xs">{fr?"Même origine en mm. Le curseur isole chaque dessin. Aucun recalage automatique.":"Common origin in mm. Slide to isolate each drawing. No automatic registration."}</p>
  </div>;
}

export default function StudyCompare({items,run,path,fr,busy}) {
  const [ids,choose]=useState(["",""]);
  const [pair,show]=useState(null);
  const [floor,select]=useState(0);
  const tr=(a,b)=>fr?a:b;
  const plans=pair?.map(drawings);
  const ok=plans?.every(stack=>stack[floor]?.geometry && stack[floor]?.cells?.every(c=>c.polygon));
  return <details className="min-w-0 space-y-3 rounded-lg border p-3" style={border} data-testid="history-compare">
    <summary className="cursor-pointer font-medium">{tr("Comparer deux études","Compare studies")}</summary>
    <div className="grid gap-2 sm:grid-cols-2">{ids.map((id,i)=><select key={i} className="w-full rounded-lg border bg-transparent p-2" style={border}
      aria-label={i?"B":"A"} data-testid={"history-version-"+i} value={id}
      onChange={e=>{show(null);choose(ids.map((v,n)=>n===i?e.target.value:v));}}>
      <option value="">{i?"B":"A"} · {tr("Choisir une version","Choose version")}</option>
      {items.map((r,j)=><option key={r.id} value={r.id} disabled={r.id===ids[1-i]}>
        {items.length-j} · {r.layout==="dxf"?"DXF":r.layout==="levels"?tr("Niveaux","Levels"):r.revision?"R"+r.revision:tr("Plan","Plan")} · {r.area} m² · {new Date(r.created).toLocaleString(fr?"fr-MA":"en-GB")}
      </option>)}
    </select>)}</div>
    <GhostBtn testId="compare-show" disabled={busy||!ids.every(Boolean)||ids[0]===ids[1]} onClick={()=>run(async()=>{
      show(null);
      const res=await Promise.all(ids.map(id=>api.get(path+"/history/"+id)));
      select(0);show(res.map(r=>r.data.plan));
    })}>{tr("Superposer","Overlay")}</GhostBtn>
    {pair && <>
      {plans.some(p=>p.length>1) && <div className="flex gap-2">{Array.from({length:Math.max(...plans.map(p=>p.length))},(_,i)=>
        <button type="button" key={i} className="rounded border px-2 py-1" style={border}
          aria-pressed={floor===i} onClick={()=>select(i)}>{i?"R+"+i:tr("RDC","Ground floor")}</button>)}</div>}
      {ok ? <Overlay key={floor} a={plans[0][floor]} b={plans[1][floor]} fr={fr}/> :
        <p>{tr("Deux dessins cotés en mm sont nécessaires à ce niveau.","This floor needs two measured drawings in mm.")}</p>}
    </>}
  </details>;
}
