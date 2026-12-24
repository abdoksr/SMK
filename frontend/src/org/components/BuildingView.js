import { useState, useEffect, useRef } from "react";
import { orientation, renderPrisms } from "./buildingRenderer";
import { GhostBtn } from "./kit";
import NativeComparison from "./NativeComparison";

const border={borderColor:"var(--org-border)"};
const limit=(n,min,max)=>Math.min(max,Math.max(min,n));

export default function BuildingView({scene,fr,prefix=""}) {
  const tr=(a,b)=>fr?a:b;
  const [opened,show]=useState(false);
  const [view,set]=useState(orientation);
  const [floor,select]=useState(-1);
  const [spread,explode]=useState(false);
  const [cut,slice]=useState(false);
  const ref=useRef(null);
  const drag=useRef(null);
  const count=scene.quantities.storeys;
  const level=floor>=count?-1:floor;
  const q=scene.quantities;
  const pan=(a,e)=>set(v=>({...v,azimuth:v.azimuth+a,tilt:limit(v.tilt+e,8,88)}));
  useEffect(()=>{
    if(!opened || !ref.current)return;
    const frame=requestAnimationFrame(()=>{
      const ctx=ref.current?.getContext("2d");
      if(ctx)renderPrisms(ctx,scene,view,level,spread,cut);
    });
    return ()=>cancelAnimationFrame(frame);
  },[scene,view,level,spread,cut,opened]);
  const measures=[
    ["area_m2",tr("Surface utile","Net floor area"),"m²"],["slab_m2",tr("Dalles nettes","Net slabs"),"m²"],
    ["wall_m3",tr("Murs","Walls"),"m³"],["partition_m3",tr("Cloisons","Partitions"),"m³"],
    ["doors",tr("Portes","Doors")],["windows",tr("Fenêtres","Windows")],
    ["spaces",tr("Espaces","Spaces")],["stairs",tr("Escaliers","Stairs")],
  ];
  return <details data-testid={prefix+"bim"} onToggle={e=>show(e.currentTarget.open)} className="min-w-0 rounded-lg border p-3" style={border}>
    <summary className="cursor-pointer font-semibold">{tr("Maquette 3D et quantités","3D model and quantities")} · IFC4</summary>
    {opened && <div className="mt-3 min-w-0 space-y-3 text-xs">
      <div className="flex flex-wrap items-center gap-3">
        {count>1 && <>
          <select style={border} value={level} onChange={e=>select(Number(e.target.value))} aria-label={tr("Étage visible","Visible storey")}
            data-testid={prefix+"bim-level"} className="rounded border bg-transparent p-1.5">
            <option value="-1">{tr("Ensemble","Whole building")}</option>
            {Array.from({length:count},(_,i)=><option key={i} value={i}>{i?"R+"+i:tr("RDC","Ground")}</option>)}
          </select>
          {level===-1 && <label><input type="checkbox" data-testid={prefix+"bim-spread"} checked={spread} onChange={e=>explode(e.target.checked)}/> {tr("Écarter les étages","Separate storeys")}</label>}
        </>}
        <label><input type="checkbox" checked={cut} data-testid={prefix+"bim-cut"} onChange={e=>slice(e.target.checked)}/> {tr("Couper les murs à 1,25 m","Cut walls at 1.25 m")}</label>
        <GhostBtn testId={prefix+"bim-reset"} onClick={()=>{select(-1);explode(false);slice(false);set(orientation);}}>{tr("Réinitialiser","Reset")}</GhostBtn>
      </div>
      <canvas ref={ref} width={1100} height={720} tabIndex={0} className="mx-auto block w-full max-w-[47rem] cursor-grab touch-none rounded-lg"
        aria-label={tr("Maquette 3D, flèches pour pivoter","3D model, arrow keys to rotate")} data-testid={prefix+"bim-canvas"}
        onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);drag.current=[e.clientX,e.clientY];}}
        onPointerMove={e=>{
          if(!drag.current||!e.currentTarget.hasPointerCapture(e.pointerId))return;
          const [x,y]=drag.current;drag.current=[e.clientX,e.clientY];pan((e.clientX-x)*.5,(e.clientY-y)*.4);
        }} onLostPointerCapture={()=>{drag.current=null;}}
        onKeyDown={e=>{
          const shift=({ArrowLeft:[-10,0],ArrowRight:[10,0],ArrowUp:[0,8],ArrowDown:[0,-8]})[e.key];
          if(shift){e.preventDefault();pan(...shift);}
        }}/>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>{tr("Glisser pour pivoter · vue sans échelle","Drag to orbit · not to scale")}</span>
        <label className="flex items-center gap-2">Zoom <input type="range" min=".6" max="2.5" step=".05" value={view.zoom}
          onChange={e=>set({...view,zoom:Number(e.target.value)})}/></label>
      </div>
      <h4 className="font-semibold">{tr("Quantités estimées · bâtiment entier","Estimated quantities · whole building")}</h4>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">{measures.map(([key,name,unit])=><div className="rounded border p-2" key={key} style={border}>
        <dt style={{color:"var(--ink-muted)"}}>{name}</dt>
        <dd className="text-sm font-semibold tabular-nums">{q[key].toLocaleString(fr?"fr-FR":"en-GB",{maximumFractionDigits:2})} {unit}</dd>
      </div>)}</dl>
      {Number.isInteger(q.walls) && <NativeComparison key={JSON.stringify(q)} {...{fr,q,prefix}}/>}
      <ul className="ml-4 list-disc" style={{color:"var(--ink-muted)"}}>{scene.assumptions.map((s,i)=><li key={i}>{s}</li>)}</ul>
    </div>}
  </details>;
}
