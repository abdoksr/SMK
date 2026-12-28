import {useEffect, useState} from "react";

const fields = {
  levels:["Niveaux","Storeys"], height:["Hauteur","Height"], setback:["Recul ou retrait","Setback"],
  street:["Voie","Street"], coverage:["Emprise","Footprint"],
  court:["Cour ou patio","Courtyard"], area:["Surface","Area"],
  cos:["COS","Floor area ratio"], projection:["Saillie","Projection"],
  table:["Association incertaine","Unclear association"],
};
const warnings = {
  TABLE:["Vérifier les colonnes","Check columns"],
  HEADER_UNIT:["Unité lue dans le titre","Unit from header"],
  NO_UNIT:["Unité absente","Missing unit"],
  UNIT_CONFLICT:["Unités différentes","Units differ"],
  UNALIGNED:["Chiffres et libellés à rapprocher sur l’original","Check labels and values on original"],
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
    <p style={muted}>{tr("Repères chiffrés à vérifier. Aucun seuil appliqué. L’article indiqué est le repère précédent sur cette page.",
      "Check these numeric clues. No limit applied. The article shown is the preceding marker on this page.")}</p>
    {page.prescriptions.map((h,i)=><div key={i} className="border-t pt-1" style={border}>
      <strong>{tr(...(fields[h.field] || fields.table))}</strong>
      {h.value && <bdi> · {h.value} {h.unit}</bdi>}
      <span style={muted}> · p. {page.page} · l. {h.line}{h.nearby_article && <> · <bdi>{h.nearby_article}</bdi></>}</span>
      {h.header && <p dir="auto" className="whitespace-pre-wrap" style={muted}>{h.header}</p>}
      <p dir="auto" className="whitespace-pre-wrap">{h.excerpt}</p>
      {h.warnings?.length>0 && <p style={muted}>{h.warnings.map(code=>tr(...(warnings[code] || fields.table))).join(" · ")}</p>}
      {citation(page,h)}
    </div>)}
    {page.prescriptions.length>=40 && <p style={muted}>{tr("Affichage limité à 40 repères par page.","Up to 40 clues per page.")}</p>}
  </div>;
}
