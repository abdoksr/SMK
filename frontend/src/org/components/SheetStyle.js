import { useState } from "react";
import { Armchair, Layers, Ruler } from "lucide-react";
import SheetDrawing from "./SheetDrawing";

const border = { borderColor:"var(--org-border)" };
const muted = { color:"var(--ink-muted)" };

export function sheetViews(tr) {
  return {
    presentation:{icon:Armchair, label:tr("Présentation","Presentation"),
      detail:tr("Plan meublé en couleur, sans cotes intérieures.","Furnished colour plan without internal dimensions.")},
    technique:{icon:Ruler, label:tr("Technique","Technical"),
      detail:tr("Plan sobre avec les chaînes de cotes à l’extérieur.","Line drawing with external dimension chains.")},
    classic:{icon:Layers, label:tr("Classique","Classic"),
      detail:tr("Plan coté d’origine avec les repères des pièces.","Original dimensioned drawing with room markers.")},
  };
}

export function SheetSelector({tr,selected,choose,busy,warning,prefix="guide"}) {
  const views=sheetViews(tr);
  return <div className="space-y-2">
    <div role="group" aria-label={tr("Style de planche","Sheet style")} data-testid={prefix+"-sheets"}
      className="flex flex-wrap gap-1 rounded-lg border p-1 sm:inline-flex" style={border}>
      {Object.entries(views).map(([value,{label,icon:Icon}])=>{
        const active=selected===value;
        return <button key={value} type="button" data-testid={prefix+"-sheet-"+value}
          aria-pressed={active} disabled={busy} onClick={()=>{if (!active) choose(value);}}
          className="flex flex-1 flex-col items-center justify-center gap-1 rounded-md px-1 py-2 text-xs font-medium sm:flex-row sm:gap-2 sm:px-3 sm:text-sm"
          style={active ? {background:"var(--org-accent)",color:"white"} : muted}>
          <Icon size={15} aria-hidden="true"/><span>{label}</span>
        </button>;
      })}
    </div>
    <p role="status" className="text-xs" style={muted} data-testid={prefix+"-sheet-detail"}>
      {warning || views[selected].detail}
    </p>
  </div>;
}

// Use the same selection for the preview and each export. The SVG is
// transient rendering data, never a field in the approved programme.
export function hasSheetPair(plan) {
  const sheets = plan?.workspace?.sheets;
  return ["presentation", "technique"].every(key=>
    typeof sheets?.[key]==="string" && /^\s*<svg[\s>]/i.test(sheets[key]));
}

export function useSheetStyle(plan, prefix, busy) {
  const [preferred,choose] = useState("presentation");
  const available = hasSheetPair(plan);
  return {prefix,busy,choose,available,selected:available ? preferred : "classic"};
}

export function sheetFile(fmt, style) {
  if (fmt==="ifc" || style==="classic") return {endpoint:fmt,extension:"."+fmt};
  return {endpoint:fmt+"?sheet_style="+style, extension:"-"+style+"."+fmt};
}

export function StudySheet({plan,sheet,tr}) {
  const {available,selected,prefix} = sheet;
  if (!available) return <p role="status" data-testid={prefix+"-sheet-detail"} className="text-xs" style={muted}>
    {tr("Seule la planche classique est disponible pour cette étude.",
      "Only the classic sheet is available for this study.")}
  </p>;
  return <>
    <SheetSelector {...sheet} tr={tr}/>
    {selected!=="classic" && <div className="min-w-0 space-y-2" data-testid={prefix+"-sheet-preview"}>
      <SheetDrawing key={selected} svg={plan.workspace.sheets[selected]} tr={tr} zoomId={prefix+"-sheet-zoom"}
        label={[sheetViews(tr)[selected].label,plan.level?.label].filter(Boolean).join(" · ")}/>
    </div>}
  </>;
}
