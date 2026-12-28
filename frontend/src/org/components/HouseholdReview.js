import React from "react";

const border = {borderColor:"var(--org-border)"};
export default function HouseholdReview({choice,choices,tr,fr}) {
  const r=choice.household;
  if (!r) return null;
  const area=n=>n.toLocaleString(fr?"fr-FR":"en-GB",{minimumFractionDigits:2,maximumFractionDigits:2})+" m²";
  const labels={
    guest:tr("Accès invités indépendant de la cuisine","Guest access clear of kitchen"),
    screened:tr("Entrée protégée des regards","Screened entrance"),
    living_kitchen_m2:tr("Séjour et cuisine les plus spacieux ensemble","Largest combined living and kitchen area"),
    common_wet_m2:tr("Meilleure superposition des pièces d’eau","Most overlap between wet rooms"),
    dual:tr("Plus de parcours d’air sans porte à ouvrir","More air paths without opening doors"),
    direct:tr("Plus de pièces de vie avec baie directe","More living spaces with direct windows")
  };
  return <details className="rounded-lg border p-3 text-sm" style={border} data-testid="guide-household">
    <summary className="cursor-pointer font-medium">{tr("Comparer les usages de la maison","Compare household uses")} · {area(r.living_kitchen_m2)} {tr("séjour et cuisine","living and kitchen")}</summary>
    <div className="space-y-2 mt-3">
      <div className="grid gap-2 md:grid-cols-3">
        {choices.map(c=>c.household && <div key={c.label} className="min-w-0 border rounded-md p-2" style={border}>
          <strong>{c.label}</strong> · {area(c.household.living_kitchen_m2)}
          <p>{tr("Salon familial","Family room")} · {c.household.family_levels.join(", ") || "—"}</p>
          <p>{tr("Entrée protégée","Screened entrance")} · {c.household.screened?tr("oui","yes"):tr("à revoir","review")}</p>
          <p>{tr("Trajet invités","Guest route")} · {c.household.guest_path.join(" → ") ||
            tr("Accès sans traverser la cuisine à vérifier","Check a route avoiding the kitchen")}</p>
          {c.household.advantages.map(a=><p key={a} className="mt-1 font-medium" style={{color:"var(--org-accent)"}}>{labels[a]}</p>)}
        </div>)}
      </div>
      <p>{tr("Distributions distinctes des étages selon les usages et les baies","Distinct upper layouts by use and window exposure")} · {r.upper_patterns}</p>
      {r.levels.map(l=><p key={l.label}><strong>{l.label}</strong> · {tr("Palier","Landing")} {area(l.hall_m2)}
        {l.rooms>0 && <> · {l.bedrooms} {tr("ch.","bed.")} · {l.direct}/{l.rooms} {tr("avec baie","with window")} · {tr("Deux expositions reliées sans porte","Dual exposure without door")} {l.dual} · {tr("via porte","via door")} {l.via_door}</>}</p>)}
      <p>{tr("Surface commune en superposant salles d’eau et buanderie","Shared projected area of bathrooms and laundry")} · {area(r.common_wet_m2)}. {tr("Pièces d’eau sans baie","Windowless bathrooms")} · {r.wet_blind}.</p>
      <p className="text-xs" style={{color:"var(--ink-muted)"}}>{!r.street_orientation && tr("Orientation sur rue à préciser. ","Confirm street orientation. ")}
        {tr("Indications géométriques. Vérifier les vues depuis les voisins, les débits d’air et le passage des gaines avec Khaoula.",
          "Geometry only. Review overlooking, airflow and service ducts with the architect.")}</p>
    </div>
  </details>;
}
