const muted = {color:"var(--ink-muted)"};

export function HabitatQuality({variants, index, fr}) {
  const variant = variants[index];
  const study = variant?.comfort_study;
  if (study?.version!==1) return null;
  const tr = (a,b)=>fr?a:b;
  const {through_air:air, exposed, daylight, bedrooms, unbuffered} = study;
  const move = variant.coordination?.privacy_adjustment;
  const targets = {bed:tr("Lit","Bed"), shower:tr("Douche","Shower"), toilet:tr("WC","Toilet")};
  const sides = {east:"est", west:"ouest", north:"nord", south:"sud"};
  const label = air.state==="open" ? tr("Passages ouverts","Open passages") :
    air.state==="doors" ? tr("Portes à ouvrir","Doors must be open") : tr("Trajet non identifié","No path identified");
  const left = variants.map(v=>v.comfort_study?.exposed.length);
  const better = left.every(Number.isFinite) ? left.indexOf(Math.min(...left)) : -1;
  return <details data-testid="design-comfort" key={variant.id} className="rounded-lg border p-3 text-xs break-words" style={{borderColor:"var(--org-border)"}}>
    <summary className="cursor-pointer font-medium">
      {tr("Intimité, lumière et aération","Privacy, light and airflow")} · {tr("Variante ","Option ")}{index+1}
    </summary>
    <div className="mt-3 space-y-3 leading-relaxed">
      <div>
        <strong>{tr("Intimité","Privacy")}</strong>
        {move?.checked && <p data-testid="privacy-move" style={{color:"var(--org-accent)"}}>
          {move.detail} {tr("Équipements visibles","Visible fixtures")} · {move.before.length} → {move.after.length}
        </p>}
        {exposed.length===0 && <p>{tr("Aucune vue directe détectée sur les équipements étudiés.","No direct view detected to the studied fixtures.")}</p>}
        {exposed.map((r,i)=><p key={i}>{targets[r.kind]} · {r.room} · {tr("visible depuis ","visible from ")}
          {r.sources.map(s=>s==="entry"?tr("l’entrée","the entrance"):tr("l’espace de vie","the living area")).join(tr(" et "," and "))}</p>)}
        {better>=0 && left[better]<exposed.length && <p>
          {tr("Pour plus d’intimité, comparer avec la variante ","For more privacy compare with option ")}{better+1}
          {" ("}{left[better]} {tr("au lieu de","instead of")} {exposed.length}{")."}
        </p>}
      </div>
      {bedrooms>0 && <div><strong>{tr("Séparation jour / nuit","Day and night zoning")}</strong>
        <p>{unbuffered.length ? tr("Accès à revoir · ","Review access · ")+unbuffered.join(", ") :
          tr("Les chambres sont desservies sans traverser les pièces de jour.","Bedrooms can be reached without crossing daytime rooms.")}</p>
      </div>}
      <div><strong>{tr("Aération traversante potentielle","Potential cross-ventilation")}</strong>
        <p>{label}{air.path.length>0 && " · "+air.facades.map(f=>fr?sides[f]:f).join(" / ")}</p>
        {air.path.length>0 && <p>{air.path.join(" → ")}</p>}
      </div>
      <div><strong>{tr("Vue sur une baie de la pièce","View of the room’s own window")}</strong>
        {daylight.map((r,i)=><p key={i}>{r.room} · {r.direct ?
          r.percentage.toLocaleString(fr?"fr-FR":"en-GB")+" %" : tr("sans baie propre","no dedicated window")}</p>)}
      </div>
      <p style={muted}>{tr(
        "Les pourcentages mesurent les points d’une grille 5 × 5 qui voient une fenêtre en plan. Les vues sont testées portes ouvertes. Le trajet entre façades opposées suppose des fenêtres ouvrantes. Ensoleillement, hauteurs, vis-à-vis extérieurs et débits d’air restent à étudier.",
        "Percentages count points in a 5 × 5 grid with a window in sight. Views assume open doors. Paths between opposite façades assume operable windows. Review sunlight, heights, external overlooking and airflows separately.")}</p>
    </div>
  </details>;
}
