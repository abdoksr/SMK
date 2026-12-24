import { useMemo, useRef, useState } from "react";
import { Redo2, Undo2 } from "lucide-react";
import { StudioDrawing } from "./StudioPlan";

const border = {borderColor:"var(--org-border)"};
const ink = {color:"var(--ink-muted)"};
const field = {...border, color:"var(--ink)", background:"var(--surface)"};
const control = "min-w-0 rounded-lg border px-3 py-2 text-sm disabled:opacity-50";
const sign = n => (n>0 ? "+" : "")+n;
const points = path => path.map(([x,y])=>x+","+y).join(" ");

function rectangle(points) {
  const xs = new Set(points.map(p=>p[0])), ys = new Set(points.map(p=>p[1]));
  return xs.size===2 && ys.size===2 ? [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)] : null;
}

// Handles reference the immutable source. All dimensions and geometry are
// recomputed by SMK, including verification of each pair of adjoining rooms.
export function handles(plan, fr) {
  const tr = (a,b)=>fr?a:b;
  const names = Object.fromEntries(plan.cells.map(c=>[c.number,c.name]));
  const label = {door:tr("Porte","Door"), window:tr("Fenêtre","Window"), partition:tr("Cloison","Partition")};
  const items = [];
  function add(kind, ref, rooms, b, axis) {
    const title = label[kind]+" "+ref;
    items.push({key:kind+"-"+ref.replace("/","-"),rooms,title,axis,b,
      name:title+" · "+rooms.map(n=>names[n]).join(" / ")});
  }
  const rooms = plan.cells.filter(c=>!["entry","kitchen","corridor"].includes(c.role))
    .map(c=>({n:c.number,b:rectangle(c.polygon)})).filter(c=>c.b);
  const thickness = Math.round(plan.envelope.partition*1000);
  for (const wall of plan.geometry.partitions || []) {
    const b = rectangle(wall);
    if (!b) continue;
    const axis = b[2]-b[0]===thickness ? 0 : 1;
    if (b[axis+2]-b[axis]!==thickness || b[3-axis]-b[1-axis]<800) continue;
    const adjacent = rooms.filter(r=>r.b[1-axis]===b[1-axis] && r.b[3-axis]===b[3-axis]);
    const left = adjacent.find(r=>r.b[axis+2]===b[axis]);
    const right = adjacent.find(r=>r.b[axis]===b[axis+2]);
    if (left && right) add("partition",left.n+"/"+right.n,[left.n,right.n],b,axis);
  }
  plan.openings.filter(o=>o.kind!=="open").forEach((o,i)=>{
    if (o.sliding) return;
    const [x,y,r,t] = o.box;
    add(o.kind,String(i+1),[o.a,o.b].filter(Boolean),o.box,+(t-y>r-x));
  });
  return items;
}

export default function DirectEdit({source,locked,envelope,fr,busy,onDraft}) {
  const tr = (a,b)=>fr?a:b;
  const items = useMemo(()=>handles(source,fr),[source,fr]);
  const [selected,select] = useState("");
  const [input,write] = useState("");
  const [past,remember] = useState([{}]);
  const [future,restore] = useState([]);
  const drag = useRef(null);
  const moves = past[past.length-1];
  const current = items.find(h=>h.key===selected) || items[0];
  const blocked = item => item.rooms.some(n=>locked.includes(n)) || (envelope && item.rooms.length===1);
  const summary = state => items.filter(h=>state[h.key]).map(h=>h.title+" "+sign(state[h.key])+" mm").join(", ");
  const valid = /^[+-]?[0-9]{1,5}$/.test(input);
  const pending = !!input && (!valid || Number(input)!==(moves[current?.key] || 0));
  const allowed = item => !!moves[item.key] || Object.keys(moves).length<4;
  const preview = item => item===current && valid ? Number(input) : moves[item.key] || 0;
  const limited = current && !allowed(current);
  const lockedNow = current && blocked(current);
  function update(state, history, forward) {
    remember(history); restore(forward);
    write(""); onDraft(summary(state));
  }
  function apply(item,offset) {
    if (blocked(item) || !allowed(item) || busy) return;
    const state = {...moves};
    if (offset) state[item.key] = offset;
    else delete state[item.key];
    update(state,[...past.slice(-49),state],[]);
  }
  function choose(key) {
    if (pending) onDraft(summary(moves));
    select(key); write("");
  }
  function draft(value) {
    write(value);
    onDraft(!value || (/^[+-]?[0-9]{1,5}$/.test(value) && Number(value)===(moves[current.key] || 0))
      ? summary(moves) : "");
  }
  function start(e,item) {
    if (busy || drag.current || e.button!==0) return;
    choose(item.key);
    if (blocked(item) || !allowed(item)) return;
    const ctm = e.currentTarget.parentNode.getScreenCTM();
    if (!ctm) return;
    const inverse = ctm.inverse();
    const coordinate = ev=>{
      const point = new DOMPoint(ev.clientX,ev.clientY).matrixTransform(inverse);
      return item.axis ? point.y : point.x;
    };
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = {id:e.pointerId, origin:coordinate(e), coordinate};
  }
  function move(e,item,end) {
    const state = drag.current;
    if (!state || state.id!==e.pointerId) return;
    const delta = Math.round((state.coordinate(e)-state.origin)/10)*10;
    const value = Math.max(-99999,Math.min(99999,(moves[item.key] || 0)+delta));
    if (end) {
      drag.current=null;
      if (delta) apply(item,value);
      else draft("");
    } else draft(String(value));
  }
  function cancel(e) {
    if (drag.current?.id===e.pointerId) {
      drag.current=null;
      draft("");
    }
  }
  if (!current) return <p>{tr("Aucun élément compatible.","No compatible element.")}</p>;
  const radius = Math.max(source.width,source.depth)*16;
  const overlay = <g transform={"translate(0 "+source.depth*1000+") scale(1 -1)"}>
    {items.map(h=>{
      const [x,y,r,t] = h.b;
      const value = preview(h);
      const color = blocked(h) ? "#948982" : h===current ? "#8F501C" : "#226862";
      const cx=(x+r)/2, cy=(y+t)/2;
      return <g key={h.key} transform={h.axis?"translate(0 "+value+")":"translate("+value+" 0)"}>
        <rect x={x} y={y} width={r-x} height={t-y} stroke={color} strokeWidth={h===current?3:1.5}
          vectorEffect="non-scaling-stroke" fill={color} fillOpacity={value ? .35 : .12}/>
        <circle cx={cx} cy={cy} r={radius} fill={color} stroke="#fff" vectorEffect="non-scaling-stroke"/>
        <text x={cx} y={-cy} transform="scale(1 -1)" textAnchor="middle" dominantBaseline="central"
          fill="#fff" fontSize={radius*1.5}>{h.axis?"↕":"↔"}</text>
        <rect data-testid={"direct-"+h.key} x={Math.min(x,cx-radius*1.6)} y={Math.min(y,cy-radius*1.6)}
          width={Math.max(r-x,radius*3.2)} height={Math.max(t-y,radius*3.2)} fill="transparent"
          style={{touchAction:"none",cursor:blocked(h)?"not-allowed":h.axis?"ns-resize":"ew-resize"}}
          onPointerDown={e=>start(e,h)} onPointerMove={e=>move(e,h,false)} onPointerUp={e=>move(e,h,true)}
          onPointerCancel={cancel} onLostPointerCapture={cancel}>
          <title>{h.name}</title>
        </rect>
      </g>;
    })}
  </g>;
  return <section data-testid="direct-editor" className="min-w-0 space-y-3 rounded-xl border p-3" style={border}>
    <p className="text-xs" style={ink}>{tr(
      "Faites glisser une flèche par pas de 10 mm ou entrez un décalage précis depuis la source. Repères provisoires, quatre déplacements maximum. Vérifiez ensuite le dessin.",
      "Drag an arrow in 10 mm steps or enter an exact offset from the source. Temporary guides, up to four moves. Check the drawing afterwards.")}</p>
    <StudioDrawing plan={source} fr={fr} prefix="direct-" overlay={overlay}/>
    <div className="flex flex-wrap items-end gap-2">
      <label className="min-w-0 flex-auto space-y-1 text-xs">
        <span>{tr("Élément","Element")}</span>
        <select className={"block w-full "+control} data-testid="direct-select" style={field}
          value={current.key} onChange={e=>choose(e.target.value)}>
          {items.map(h=><option key={h.key} value={h.key}>{h.name}{blocked(h)?tr(" · verrouillé"," · locked"):""}</option>)}
        </select>
      </label>
      <label className="space-y-1 text-xs">
        <span>{tr("Décalage en mm","Offset in mm")}</span>
        <input data-testid="direct-offset" className={"block w-32 "+control} style={field}
          value={input} placeholder={sign(moves[current.key]||0)} maxLength={6} disabled={lockedNow || limited}
          onChange={e=>draft(e.target.value)} aria-invalid={!!input && !valid}
          onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();if(valid && pending)apply(current,Number(input));}}}/>
      </label>
      <button type="button" className={control} data-testid="direct-add" style={border}
        disabled={busy || !valid || !pending || lockedNow || limited} onClick={()=>apply(current,Number(input))}>
        {tr("Appliquer le décalage","Apply offset")}</button>
    </div>
    <p className="text-xs" style={ink} role="status">{lockedNow ? tr(
      "Déverrouillez les pièces ou la façade concernées ci-dessous.", "Unlock the affected rooms or façade below.") :
      limited ? tr("Limite de quatre éléments. Annulez ou remettez un élément à zéro.",
        "Four elements maximum. Undo or reset a move to zero.") :
      input && !valid ? tr("Saisissez un nombre entier de millimètres.","Enter whole millimetres.") :
      (current.axis ? tr("+ vers le nord, − vers le sud","North +, south −") :
        tr("+ vers l’est, − vers l’ouest","East +, west −"))+" · "+sign(preview(current))+" mm"}</p>
    <div className="flex flex-wrap gap-2">
      <button type="button" className={control} data-testid="direct-undo" style={border}
        disabled={past.length<2 && !pending} onClick={()=>pending ? draft("") :
          update(past[past.length-2],past.slice(0,-1),[moves,...future])}>
        <Undo2 size={15} className="inline"/> {tr("Annuler","Undo")}</button>
      <button type="button" className={control} data-testid="direct-redo" style={border}
        disabled={!future.length || pending} onClick={()=>update(future[0],[...past,future[0]],future.slice(1))}>
        <Redo2 size={15} className="inline"/> {tr("Rétablir","Redo")}</button>
    </div>
    <p data-testid="direct-moves" className="text-xs font-medium" aria-live="polite">{summary(moves)}</p>
    {pending && <p className="text-xs">{tr("Appliquez votre décalage pour le vérifier.","Apply your offset to check it.")}</p>}
  </section>;
}

// Draw only previous strokes absent from the revised plan. Both layers use the
// same coordinate system and scale, so a difference cannot be hidden by fitting.
export function CompareRevision({source,plan,fr}) {
  const [show,setShow] = useState(false);
  const overlay = <g transform={"translate(0 "+source.depth*1000+") scale(1 -1)"} fill="none"
    stroke="#B04D1B" strokeWidth="2" strokeDasharray="5 3" data-testid="direct-before">
    {["walls","partitions","limits","windows","doors","fixtures","sanitary"].map(layer=>{
      const after = new Set((plan.geometry[layer]||[]).map(points));
      const Path = ["walls","partitions"].includes(layer) ? "polygon" : "polyline";
      return <g key={layer}>{(source.geometry[layer]||[]).map((path,i)=>
        after.has(points(path)) ? null : <Path vectorEffect="non-scaling-stroke" key={i} points={points(path)}/>)}</g>;
    })}
  </g>;
  return <div className="space-y-2">
    <label className="inline-flex items-center gap-2 text-sm">
      <input type="checkbox" data-testid="direct-overlay" checked={show} onChange={e=>setShow(e.target.checked)}/>
      {fr?"Superposer les anciens tracés en pointillés orange":"Overlay previous strokes in dashed orange"}
    </label>
    {show && <StudioDrawing prefix="comparison-" plan={plan} fr={fr} overlay={overlay}/>}
  </div>;
}
