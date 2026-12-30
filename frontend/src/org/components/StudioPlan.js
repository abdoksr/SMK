import { useState } from "react";
import BuildingView from "./BuildingView";
import { StudySheet } from "./SheetStyle";
import { families } from "./ZoneDiagram";

const border = { borderColor: "var(--org-border)" };
const muted = { color: "var(--ink-muted)" };
const wine = "#451119";
const points = path => path.map(([x,y]) => x + "," + y).join(" ");
const number = n => String(n).padStart(2, "0");
const format = (n,fr) => Number(n).toLocaleString(fr ? "fr-FR" : "en-GB", { maximumFractionDigits: 3 });
export const formatArea = (n,fr) => Number(n).toLocaleString(fr ? "fr-FR" : "en-GB",
  { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function Envelope({ envelope, fr }) {
  const { width, depth, wall, partition, min_door } = envelope;
  const dim = number => number == null ? "—" : format(number,fr);
  const items = [
    [fr ? "Murs" : "Walls", wall],
    [fr ? "Cloisons" : "Partitions", partition],
    [fr ? "Passage minimal" : "Minimum clear opening", min_door],
  ];
  return <div data-testid="design-envelope" className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
    <strong>{fr ? "Enveloppe extérieure" : "Outer envelope"} · {dim(width)} × {dim(depth)} m</strong>
    {items.filter(([,value]) => value != null).map(([label,value]) =>
      <span key={label} style={muted}>{label} {format(value*1000,fr)} mm</span>)}
  </div>;
}

// The preview and the exports share the same mm coordinates. Only the SVG Y axis is inverted.
export function StudioDrawing({ plan, fr, active, measured, prefix, overlay }) {
  const { geometry, cells } = plan;
  const architecture = plan.kind === "architecture";
  const title = architecture ? (fr ? "Esquisse, nord en haut" : "Sketch, north up") :
    (fr ? "Esquisse du studio, nord en haut" : "Studio sketch, north up");
  const w = plan.width*1000, d = plan.depth*1000, u = Math.max(w,d)/35;
  const layers = [
    ["stair_treads", "#4A4642", .85], ["stair_rails", "#342E2D", 1.25], ["stair_route", "#171615", 1.55],
    ["limits", "#8B735A", .9], ["fixtures", "#786553", 1], ["sanitary", "#446D68", 1],
    ["walls", "#3B3130", 1], ["partitions", "#3B3130", 1], ["windows", "#226862", 1.15], ["doors", wine, 1.2],
  ];
  return <svg data-testid={prefix+(architecture ? "architecture-svg" : "studio-svg")} className={measured ? "w-full min-w-[52rem] rounded-lg bg-[#FDFBF7]" : "w-full max-h-[30rem] rounded-lg bg-[#FDFBF7]"}
    role="img" aria-label={title +
      " · " + format(w,fr) + " × " + format(d,fr) + " mm"}
    viewBox={[-u*3.3,-u*3.3,w+u*6.3,d+u*4.4].join(" ")}>
    <g transform={"translate(0 " + d + ") scale(1 -1)"}>
      {cells.map(c => <polygon key={c.number} points={points(c.polygon)}
        fill={c.role==="stairs" ? "#fff" : (families[c.group] || families.other)[2]} opacity={active && active !== c.number ? .32 : .9}>
        <title>{c.name} · {formatArea(c.area,fr)} m²</title>
      </polygon>)}
      {layers.map(([key,color,size]) => {
        const solid = key === "walls" || key === "partitions";
        return <g key={key} data-layer={key} stroke={color} fill={solid ? color : "none"}
          strokeWidth={size} strokeLinejoin="round" strokeDasharray={key === "limits" ? "4 3" : undefined}>
          {geometry[key]?.map((path,i) => solid ?
            <polygon vectorEffect="non-scaling-stroke" points={points(path)} key={i}/> :
            <polyline vectorEffect="non-scaling-stroke" points={points(path)} key={i}
              fill={key==="stair_route" && path[0].every((v,j)=>v===path[path.length-1][j]) ? color : "none"}/>)}
        </g>;
      })}
    </g>
    <g textAnchor="middle" fill={wine} fontSize={u*1.25} fontWeight="600">
      {measured ? plan.dimensions.slice(2).map(([vertical,start,end,axis],i) => {
        // Same dimension records as the CAD exporter, in model-space mm.
        const mid = (start+end)/2, length = Math.abs(end-start), tick = u*.18;
        const x = vertical ? axis : mid, y = d-(vertical ? mid : axis);
        return <g data-layer="dimensions" key={i} transform={"translate("+x+" "+y+") rotate("+(vertical?-90:0)+")"}>
          <g stroke={wine} strokeWidth={u*.035}>
            <line x1={-length/2} x2={length/2}/>
            {[-length/2,length/2].map(t => <line key={t} x1={t-tick} y1={tick} x2={t+tick} y2={-tick}/>)}
          </g>
          <text dominantBaseline="central" stroke="#FDFBF7" strokeWidth={u*.17} paintOrder="stroke"
            fontSize={Math.min(u*.56, length/4)}>{format(length,fr)}</text>
        </g>;
      }) : cells.map(c => <g key={c.number} transform={"translate(" + c.label[0] + " " + (d-c.label[1]) + ")"}>
        <circle r={u} fill={active===c.number ? "#946234" : wine}/>
        <text dominantBaseline="central" fontSize={u} fill="#fff">{number(c.number)}</text>
      </g>)}
      <g stroke={wine} strokeWidth={u*.045}>
        <line x1="0" y1={-u} x2={w} y2={-u}/>
        <line x1={-u} y1="0" x2={-u} y2={d}/>
        {[0,w].map(x => <line key={x} x1={x} y1={-u*1.5} x2={x} y2={-u*.2}/>)}
        {[0,d].map(y => <line key={y} x1={-u*1.5} y1={y} x2={-u*.2} y2={y}/>)}
      </g>
      <text x={w/2} y={-u*1.5}>{format(w,fr)} mm</text>
      <text transform={"translate(" + (-u*1.5) + " " + d/2 + ") rotate(-90)"}>{format(d,fr)} mm</text>
      <g transform={"translate(" + (w+1.5*u) + " 0)"}>
        <text>N</text>
        <polygon points={points([[0,u*.4],[u*.65,u*2.7],[0,u*2.2],[-u*.65,u*2.7]])}/>
      </g>
    </g>
    {overlay}
  </svg>;
}

export default function StudioPlan({ plan, fr, prefix="", sheet }) {
  const classic = !sheet || sheet.selected==="classic";
  const [active, focus] = useState(null);
  const [measured, measure] = useState(false);
  const architecture = plan.kind === "architecture";
  const tr = (a,b) => fr ? a : b;
  return <section data-testid={prefix+"design-plan"} className="min-w-0 space-y-3 rounded-xl border p-3 sm:p-4" style={border}>
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h3 className="font-semibold">{architecture ? tr("Esquisse préliminaire", "Preliminary sketch") :
        tr("Studio · Esquisse automatique", "Studio · Automatic sketch")}</h3>
      <strong>{formatArea(plan.level ? plan.usable_area : plan.area,fr)} {plan.level ? tr("m² hors escalier et trémie","m² excluding stairs and opening") : plan.courtyard ? tr("m² avec patio","m² including patio") : tr("m² utiles","m² net")}</strong>
    </div>
    {plan.courtyard && Number.isFinite(plan.indoor_area) && <p className="text-xs" style={muted}>
      {tr("Intérieur","Indoors")} · {formatArea(plan.indoor_area,fr)} m²
      {Number.isFinite(plan.outdoor) && <> · Patio · {formatArea(plan.outdoor,fr)} m²</>}
    </p>}
    {plan.footprint?.shape && <p className="text-xs" style={muted}>
      {tr("Enveloppe en ","Footprint shape ")}{plan.footprint.shape} · {tr("Retrait","Notch")}{" "}
      {format(plan.footprint.notch_width_mm,fr)} × {format(plan.footprint.notch_depth_mm,fr)} mm
    </p>}
    {sheet && <StudySheet {...{plan,sheet,tr}}/>}
    {classic && <div className="grid min-w-0 items-center gap-4 lg:grid-cols-[1.4fr_1fr]">
      <div className="min-w-0 space-y-2">
        {architecture && plan.dimensions?.length > 2 && <label className="flex items-center gap-2 text-xs">
          <input type="checkbox" data-testid={prefix+"architecture-dimensions"} checked={measured}
            onChange={e => measure(e.target.checked)}/>
          {tr("Afficher les cotes intérieures (mm)", "Show internal dimensions (mm)")}
        </label>}
        <div className="overflow-x-auto">
          <StudioDrawing prefix={prefix} plan={plan} fr={fr} active={active} measured={measured}/>
        </div>
      </div>
      <table className="w-full table-fixed text-right text-xs tabular-nums sm:text-sm">
        <caption className="pb-2 text-left font-semibold">{plan.level ? tr("Emprises, escalier compris, en m²","Areas including stair footprint in m²") : plan.courtyard ? tr("Programme avec patio en m²","Schedule including patio in m²") :
          tr("Surfaces utiles en m²","Net areas in m²")}</caption>
        <thead style={muted}><tr>
          <th scope="col" className="w-1/2 text-left">{tr("Espace","Room")}</th>
          <th scope="col" className="break-words">{tr("Demandé","Requested")}</th>
          <th scope="col" className="break-words">{tr("Obtenu","Drawn")}</th>
        </tr></thead>
        <tbody>{plan.cells.map(c => <tr key={c.number} className="border-t" style={border}>
          <th scope="row" className="py-2 text-left font-normal">
            <button type="button" onClick={() => focus(active===c.number ? null : c.number)}
              className="flex w-full items-center gap-1.5 text-left" aria-pressed={active===c.number}>
              <span className="shrink-0 rounded px-1 text-xs" style={{background:(families[c.group] || families.other)[2],color:wine}}>{number(c.number)}</span>
              <span className="min-w-0 break-words">{c.name}</span>
            </button>
          </th>
          <td>{c.automatic ? "—" : formatArea(c.requested,fr)}</td><td className="font-semibold">{formatArea(c.area,fr)}</td>
        </tr>)}</tbody>
        <tfoot className="border-t font-semibold" style={border}><tr>
          <th scope="row" className="pt-2 text-left">Total</th>
          <td className="pt-2">{plan.cells.some(c=>c.automatic) ? "—" : formatArea(plan.requested_area,fr)}</td>
          <td className="pt-2">{formatArea(plan.area,fr)}</td>
        </tr></tfoot>
      </table>
    </div>}
    {Array.isArray(plan.workspace?.comfort) && <>
      <details data-testid={prefix+"comfort"} className="rounded-lg border p-3 text-sm" style={border}>
        <summary className="cursor-pointer font-semibold">{tr("Contrôle d’usage","Use review")} · {plan.workspace.comfort.length} {plan.workspace.comfort.length===1 ? tr("point à examiner","item to review") : tr("points à examiner","items to review")}</summary>
        <p className="mt-2 text-xs" style={muted}>{tr(
          "Hypothèse de travail de 80 × 80 cm devant les équipements. Éclairage, ventilation et intimité à vérifier sur site. Hors contrôle réglementaire.",
          "Assumed working clearance of 80 × 80 cm at fixtures. Review daylight, ventilation and privacy on site. No code certification.")}</p>
        {plan.workspace.comfort.map((c,i)=><div className="mt-2 border-l-2 pl-2 text-xs" key={i}
          style={{borderColor:c.severity==="critical"?"var(--danger)":"var(--org-accent)"}}>
          <strong>{c.location}</strong> · {c.message} {c.suggestion}
        </div>)}
      </details>
      {plan.workspace.scene && <BuildingView scene={plan.workspace.scene} fr={fr} prefix={prefix}/>}
      {!plan.level && !plan.workspace.scene && <p role="alert">{tr("Maquette 3D indisponible. Vérifier les ouvertures.","3D model unavailable. Check openings.")}</p>}
    </>}
    {classic && plan.cells.some(c=>c.automatic) && <p className="text-xs" style={muted}>
      {tr("— · surface calculée automatiquement ou total avec des surfaces calculées.",
        "— · automatically sized or total includes automatically sized spaces.")}
    </p>}
    {architecture ? <p className="text-xs" style={muted}>
      {classic ? tr("Nord en haut. Les pointillés délimitent les usages sans cloison. Sélectionnez une pièce du tableau pour la repérer. Esquisse à vérifier par Khaoula, hors exécution.",
        "North up. Dashed lines mark open areas. Select a room in the table to locate it. Subject to review by Khaoula. Not for construction.") :
        tr("La vue Classique permet de repérer chaque pièce. Esquisse à vérifier par Khaoula, hors exécution.",
          "Use Classic to locate individual rooms. Subject to review by Khaoula. Not for construction.")}
    </p> : <>
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
      <li>{tr("Entrée nord","North entry")} · {format(plan.entrance,fr)} mm</li>
      <li>{tr("Porte de la salle d’eau","Bathroom door")} · {format(plan.door,fr)} mm</li>
      <li>{tr("Fenêtre sud","South window")} · {format(plan.south_window,fr)} mm</li>
    </ul>
    <p className="text-xs" style={muted}>{tr(
      "Les pointillés séparent les usages sans cloison. L’esquisse suppose deux fenêtres hautes au nord et une porte coulissante pour la salle d’eau. Khaoula doit vérifier les passages, le site et les autres contraintes. Hors exécution.",
      "Dashed lines separate open areas. The sketch assumes two high windows to the north and a sliding bathroom door. Khaoula should check clearances, site conditions and remaining constraints. Not for construction."
    )}</p>
    </>}
  </section>;
}
