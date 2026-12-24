import { useState } from "react";

export const families = {
  living: ["Vie", "Living", "#ECD8BA"], private: ["Privé", "Private", "#DDD5DE"],
  service: ["Service", "Service", "#CFDED9"], circulation: ["Circulation", "Circulation", "#EEE9E0"],
  outdoor: ["Extérieur", "Outdoor", "#DCE4C9"], other: ["Autre", "Other", "#E1E2E7"],
};
const muted = { color: "var(--ink-muted)" };

export default function ZoneDiagram({ plan, fr }) {
  const { width, depth, cells } = plan;
  const [active, focus] = useState(null);
  const format = n => n.toLocaleString(fr ? "fr-FR" : "en-GB", { maximumFractionDigits: 2 });
  const dim = format(width) + " × " + format(depth) + " m";
  return <section data-testid="design-plan" className="space-y-3 rounded-xl border p-4" style={{borderColor:"var(--org-border)"}}>
    <div className="flex flex-wrap justify-between gap-2">
      <h3 className="font-semibold">{fr ? "Étude de surfaces" : "Area study"} · {dim}</h3>
      <span>{format(plan.area)} m² · {fr ? "dont extérieur" : "including outdoor space"} {format(plan.outdoor)} m²</span>
    </div>
    <div className="grid min-w-0 items-center gap-4 lg:grid-cols-[1.4fr_1fr]">
      <svg viewBox={[-width*.005, -depth*.005, width*1.01, depth*1.01].join(" ")}
        className="w-full max-h-96" role="img" aria-label={(fr ? "Plan indicatif " : "Concept plan ") + dim}>
        {cells.map(c => <g key={c.number} opacity={active && active !== c.number ? .48 : 1}
          onMouseEnter={() => focus(c.number)} onMouseLeave={() => focus(null)}>
          <title>{c.name} · {format(c.area)} m²</title>
          <rect x={c.x} y={depth-c.y-c.h} width={c.w} height={c.h} fill={families[c.group][2]}
            stroke="#451119" strokeWidth={active === c.number ? 2.5 : 1} vectorEffect="non-scaling-stroke" />
          <text x={c.x+c.w/2} y={depth-c.y-c.h/2} fill="#451119" textAnchor="middle" dominantBaseline="central"
            fontWeight="600" fontSize={Math.min(width/25, depth/16, c.w/2, c.h/2)}>{String(c.number).padStart(2, "0")}</text>
        </g>)}
      </svg>
      <ol className="min-w-0 space-y-1">{cells.map(c => <li key={c.number}>
        <button type="button" className="flex w-full items-center gap-2 rounded p-1 text-left" aria-pressed={active === c.number}
          onClick={() => focus(active === c.number ? null : c.number)} style={active === c.number ? {outline:"1px solid var(--org-accent)"} : undefined}>
          <span className="shrink-0 rounded px-1.5 text-xs" style={{ background: families[c.group][2], color: "#451119" }}>{String(c.number).padStart(2, "0")}</span>
          <span className="min-w-0 flex-1 break-words">{c.name}
            <small className="block" style={muted}>{format(c.w)} × {format(c.h)} m</small></span>
          <span className="tabular-nums">{format(c.area)} m²</span>
        </button>
      </li>)}</ol>
    </div>
    <p className="text-xs" style={muted}>{fr ?
      "Étude indicative à vérifier par Khaoula. Surfaces nettes hors murs. La forme du terrain, les accès, les ouvertures et les autres consignes ne sont pas modélisés." :
      "Concept for Khaoula’s review. Net areas exclude walls. Site boundaries, access, openings and other instructions are not modelled."}</p>
  </section>;
}
