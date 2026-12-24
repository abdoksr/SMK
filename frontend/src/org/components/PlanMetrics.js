import { HabitatQuality } from "./HabitatQuality";
import { formatArea } from "./StudioPlan";

const border = {borderColor:"var(--org-border)"};
const muted = {color:"var(--ink-muted)"};
const metrics = [
  ["area","Surfaces","Area fit",40],
  ["daylight","Lumière naturelle","Daylight",20],
  ["privacy","Intimité","Privacy",15],
  ["circulation","Circulation","Circulation",15],
  ["storage","Rangements","Storage",10],
];

// Compare all returned options on the same scale. Never invent missing scores.
export function PlanMetrics({variants, index, fr, testId="design-metrics"}) {
  if (!variants?.some(v=>v.metrics)) return null;
  const tr = (a,b) => fr ? a : b;
  const fmt = value => Number.isFinite(value) ? value.toLocaleString(fr?"fr-FR":"en-GB",
    {maximumFractionDigits:1}) : "—";
  const emphasis = i=>i===index ? {color:"var(--org-accent)",fontWeight:600} : undefined;
  return <div data-testid={testId} className="min-w-0 space-y-2">
    <HabitatQuality variants={variants} index={index} fr={fr}/>
    <div className="overflow-x-auto">
      <table className="w-full text-right text-xs tabular-nums sm:text-sm">
        <caption className="pb-2 text-left font-semibold">
          {tr("Comparaison des variantes sur 100","Option comparison out of 100")}
        </caption>
        <thead><tr style={muted}>
          <th className="text-left" scope="col">{tr("Critère","Criterion")}</th>
          {variants.map((v,i)=><th key={v.id} scope="col" className="pl-2" style={emphasis(i)}
            aria-current={i===index?"true":undefined}>
            {tr("Variante ","Option ")}{i+1}
          </th>)}
        </tr></thead>
        <tbody>{metrics.map(([key,a,b,weight])=><tr key={key} className="border-t" style={border}>
          <th className="text-left py-1.5 font-normal" scope="row">{tr(a,b)} <span style={muted} className="whitespace-nowrap">· {weight} %</span></th>
          {variants.map((v,i)=><td key={v.id} className="pl-2" style={emphasis(i)}>{fmt(v.metrics?.[key])}</td>)}
        </tr>)}</tbody>
        <tfoot className="border-t font-semibold" style={border}><tr>
          <th scope="row" className="pt-2 text-left">{tr("Score global","Overall score")}</th>
          {variants.map((v,i)=><td key={v.id} className="pl-2 pt-2" style={emphasis(i)}>{fmt(v.score)}</td>)}
        </tr></tfoot>
      </table>
    </div>
    <p style={muted} className="text-xs">{tr(
      "Les pourcentages indiquent le poids de chaque critère. La lumière est estimée selon la largeur des fenêtres et la surface des pièces. L’ensoleillement et la conformité restent à étudier.",
      "Percentages show the weight of each criterion. Daylight is estimated from window widths and room areas. Sunlight and compliance require separate checks.")}</p>
  </div>;
}

export function CourtyardAreas({variant, fr}) {
  if (!variant?.courtyard || !Number.isFinite(variant.indoor_area)) return null;
  return <div className="text-xs" style={muted}>
    {fr ? "Intérieur" : "Indoors"} · {formatArea(variant.indoor_area,fr)} m²
    {Number.isFinite(variant.outdoor) && <> · Patio · {formatArea(variant.outdoor,fr)} m²</>}
  </div>;
}
