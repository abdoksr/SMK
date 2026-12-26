import { Component, lazy, Suspense, useState } from "react";
import { downloadLocal } from "./studyFiles";

const SpaceCanvas = lazy(() => import("./SpaceCanvas"));
const border = { borderColor: "var(--org-border)" };
const actionClass = "rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-50 hover:bg-[var(--bg)]";

class ViewerBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

// The space model comes from the same confirmed revision as the SVG. Keep
// downloading the local IFC input possible even on devices without WebGL2.
export default function SpacePreview({ model, fr }) {
  const [open, setOpen] = useState(false);
  const tr = (a,b) => fr ? a : b;
  const unavailable = <p role="status">{tr(
    "Vue 3D indisponible. Le plan 2D et les exports restent accessibles.",
    "3D unavailable. The 2D plan and exports are still available."
  )}</p>;
  return <section className="space-y-2 rounded-lg border p-3" style={border} data-testid="guide-spaces">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <button type="button" data-testid="spaces-toggle" aria-expanded={open}
        className={actionClass} style={border} onClick={() => setOpen(!open)}>
        {open ? tr("Fermer la 3D","Close 3D") : tr("Voir les volumes en 3D","Explore spaces in 3D")}
      </button>
      <button type="button" className={actionClass} style={border} data-testid="spaces-json"
        onClick={() => downloadLocal(new Blob([JSON.stringify(model)], {type:"application/json"}), "smk-espaces.json")}>
        {tr("Espaces · JSON pour IFC","Spaces · JSON for IFC")}
      </button>
    </div>
    <p className="text-xs" style={{color:"var(--ink-muted)"}}>{tr(
      "Volumes indicatifs de plancher à plancher, hors terrasse ouverte. Murs et réseaux non représentés.",
      "Conceptual floor-to-floor volumes, excluding open terrace. Walls and services are omitted."
    )}</p>
    {open && (!window.WebGL2RenderingContext ? unavailable : <ViewerBoundary fallback={unavailable}>
      <Suspense fallback={<p role="status">{tr("Chargement de la 3D…","Loading 3D…")}</p>}>
        <SpaceCanvas model={model} fr={fr} fallback={unavailable}/>
      </Suspense>
    </ViewerBoundary>)}
  </section>;
}
