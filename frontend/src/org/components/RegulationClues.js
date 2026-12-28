import {useEffect, useState} from "react";

const fields = {
  stair_width:["Largeur minimale de volée","Minimum flight width"],
  stair_rise:["Hauteur maximale de marche","Maximum riser height"],
  stair_going:["Giron minimal","Minimum going"],
  window_width:["Largeur brute minimale de baie de fenêtre","Minimum rough window opening width"],
  levels:["Niveaux","Storeys"], height:["Hauteur","Height"], setback:["Recul ou retrait","Setback"],
  street:["Voie","Street"], coverage:["Emprise","Footprint"],
  court:["Cour ou patio","Courtyard"], area:["Surface","Area"],
  cos:["COS","Floor area ratio"], projection:["Saillie","Projection"],
  ventilation:["Gaine ou conduit d’aération","Ventilation duct"],
  glazing_ratio:["Baies vitrées · indicateur thermique","Glazing ratio · thermal indicator"],
  opening_ratio:["Fraction associée à une baie","Ratio near an opening"],
  table:["Association incertaine","Unclear association"],
};
const warnings = {
  TABLE:["Vérifier les colonnes","Check columns"],
  HEADER_UNIT:["Unité lue dans le titre","Unit from header"],
  NO_UNIT:["Unité absente","Missing unit"],
  UNIT_CONFLICT:["Unité incertaine ou incompatible avec le libellé","Unclear unit or unit inconsistent with the label"],
  NUMBER_RISK:["Nombre incomplet ou écriture ambiguë, valeur écartée","Incomplete or ambiguous number, value withheld"],
  NEGATION:["Négation ou restriction à relire","Review negation or restriction"],
  COMPARISON:["Vérifier le sens de la comparaison et le cas d’égalité","Check comparison direction and equality"],
  LOST_COLUMNS:["Colonnes perdues à la lecture. Aucune valeur attribuée.","Lost column boundaries. No values assigned."],
  RATIO_REVIEW:["Relire le rapport et la surface de référence sur l’original","Check ratio and reference area on the original"],
  UNALIGNED:["Chiffres et libellés à rapprocher sur l’original","Check labels and values on original"],
  TRUNCATED:["Repères limités, vérifier la page entière","Clue limit reached, read the entire page"],
  WRAPPED:["Phrase sur deux lignes","Wrapped sentence"],
  NO_ARTICLE:["Article non repéré sur cette page","No article found on this page"],
  OCR:["Vérifier le scan","Check scan"],
  CONDITIONAL:["Condition ou intervalle possible","Possible condition or range"],
  MULTIPLE:["Plusieurs valeurs pour ce thème, vérifier le secteur et les exceptions",
    "Several values for this topic, check area and exceptions"],
};

// A local link to the exact file, including scans and sources absent from
// the catalogue. No PDF content is stored after a new file replaces it.
export function useLocalPdf(file) {
  const [pdf,setPdf] = useState(null);
  useEffect(()=>{
    if (!file || !URL.createObjectURL) return;
    const url=URL.createObjectURL(file.slice(0,file.size,"application/pdf"));
    setPdf({file,url});
    return ()=>URL.revokeObjectURL(url);
  },[file]);
  return pdf?.file===file ? pdf?.url : null;
}

export function Clues({page,tr,border,muted,citation}) {
  if (!page.prescriptions?.length) return null;
  return <div className="space-y-2" data-testid={"reg-clues-"+page.page}>
    <p style={muted}>{tr("Repères chiffrés à vérifier. Aucun seuil appliqué. Les titres précédents aident à retrouver le passage sur la page.",
      "Check these numeric clues. No limit applied. Preceding headings help locate the passage on this page.")}</p>
    {page.prescriptions.map((h,i)=><div key={i} className="border-t pt-1" style={border}>
      <strong>{tr(...(fields[h.field] || fields.table))}</strong>
      {h.qualifier==="minimum" && <> · {tr("minimum lu","minimum stated")}</>}
      {h.qualifier==="maximum" && <> · {tr("maximum lu","maximum stated")}</>}
      {h.value && <bdi> · {h.value} {h.unit}</bdi>}
      <span style={muted}> · p. {page.page} · l. {h.line}{h.nearby_article && <> · <bdi>{h.nearby_article}</bdi>
        {h.article_line && <> (l. {h.article_line})</>}</>}
        {h.nearby_section && <> · § <bdi>{h.nearby_section}</bdi> (l. {h.section_line})</>}
      </span>
      {h.header && <p dir="auto" className="whitespace-pre-wrap" style={muted}>{h.header}</p>}
      <p dir="auto" className="max-h-48 overflow-auto whitespace-pre-wrap break-words">{h.excerpt}</p>
      {h.warnings?.length>0 && <p style={muted}>{h.warnings.map(code=>tr(...(warnings[code] || fields.table))).join(" · ")}</p>}
      {h.context && h.context!==h.excerpt && <details className="mt-1">
        <summary className="cursor-pointer">{tr("Lire les lignes voisines","Read surrounding lines")}</summary>
        <p dir="auto" className="max-h-60 overflow-auto whitespace-pre-wrap break-words">{h.context}</p>
      </details>}
      {citation(page,h)}
    </div>)}
    {page.prescriptions.length>=40 && <p style={muted}>{tr("Affichage limité à 40 repères par page.","Up to 40 clues per page.")}</p>}
  </div>;
}
