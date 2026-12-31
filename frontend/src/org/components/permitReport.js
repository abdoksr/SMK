import { fields, kinds, number, phases, profile, progressLabels, references, reviewOf, ruleLabels } from "./permitModel";

export function notes(fr) {
  const tr=(a,b)=>fr?a:b;
  return {
    intro:tr("Grille de travail du studio. L’architecte vérifie les dispositions en vigueur et les pièces auprès des autorités compétentes. SMK ne certifie pas la conformité et ne dépose aucune demande.",
      "Internal worksheet. The architect checks current rules and documents with the relevant authorities. SMK does not certify compliance or file an application."),
    measure:tr("Emprise rectangulaire extérieure × nombre de niveaux, sans déductions. Les ratios sont indicatifs. À la hauteur des niveaux, ajoutez le décalage signé du RDC et la hauteur supplémentaire en toiture, même si ces valeurs sont nulles.",
      "Gross rectangular footprint × storeys, without deductions. Ratios are indicative. Add the signed ground level offset and extra roof height to the storey stack, entering zero explicitly when applicable."),
    rules:tr("Ne comparez que des définitions identiques. Saisissez les seuils dans les unités indiquées, avec trois décimales au maximum. Le calcul utilise les valeurs avant arrondi. Une modification du lot annule les confirmations.",
      "Only compare like definitions. Use the units shown and up to three decimals. Limits are checked before rounding. Editing site details clears confirmations."),
    checklist:tr("Repères inspirés du guide 2025, § 3.5, complétés par les contrôles du studio. Vérifiez la liste actuelle sur Rokhas. Pour chaque pièce relue, notez sa référence. Justifiez toute exclusion.",
      "Based on the 2025 guide, § 3.5, with internal checks. Confirm the current list on Rokhas. Enter a reference for each reviewed item and explain each exclusion."),
    private:tr("Saisies locales effacées en quittant l’étude. Le brouillon contient vos notes en clair. Évitez les noms et données personnelles. Gardez une copie privée avant de modifier le plan.",
      "Entries are cleared when leaving this study. Drafts contain plain-text notes. Avoid names and personal data. Keep a private copy before editing the design."),
  };
}

export function showMargin({margin,unit},fr) {
  if(margin===null) return "—";
  const amount=Math.abs(margin);
  const label=margin<0 ? (fr?"Dépassement":"Outside by") : (fr?"Marge":"Margin");
  const val=amount>0 && amount<0.001 ? "< "+number(0.001,fr):number(amount,fr);
  return [label,val,unit==="%"?(fr?"pts":"pp"):unit].join(" ").trim();
}

function escape(value) {
  return String(value || "—").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
}

const styles=`
*{box-sizing:border-box}body{margin:0;color:#253438;background:#ecefeb;font:14px/1.45 Arial,sans-serif}
article{background:white;max-width:860px;margin:20px auto;padding:36px 44px}
header{display:flex;justify-content:space-between;align-items:center;gap:16px;border-bottom:1px solid #536e73;padding-bottom:12px}
h1,h2,p{margin:0}h1{font-size:26px;margin:16px 0 6px;font-weight:500;line-height:1.15}
h2{font-size:15px;margin-top:18px;margin-bottom:6px;color:#39585c;break-after:avoid}
header strong{letter-spacing:.15em;font-size:17px}
small,p,footer{font-size:12px;color:#52686a}small{display:block}
dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:14px 0}
dt,th{text-transform:uppercase;letter-spacing:.06em;font-size:10px;color:#536b6e}
dd{margin:1px 0 0;font-weight:600}
div,tr,footer{break-inside:avoid}
dd,td,th,div,p,span,small{overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse;table-layout:fixed;text-align:left;font-size:13px;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid #c9d2d0;padding:7px 5px;vertical-align:top}
th{background:#f3f5f3}td:first-child{padding-left:0}td.ref{width:30%}
.warn{color:#8a3c22;font-weight:600}
.summary{background:#f5f2ed;border-left:3px solid #49686c;padding:11px 14px;margin:15px 0 10px}
footer{border-top:1px solid #536e73;padding-top:10px;margin-top:18px}
a{color:#39585c}
@media(max-width:600px){article{margin:0;padding:18px}table,tbody,thead,tr,th,td{display:block}thead{display:none}td{padding:2px 0;border:none}td:first-child{font-weight:bold}td.ref{width:auto}tr{padding:9px 0;border-bottom:1px solid #c9d2d0}td[data-caption]::before{content:attr(data-caption) " · ";color:#536b6e}dl{grid-template-columns:repeat(2,minmax(0,1fr))}}
@page{size:A4;margin:13mm}
@media print{body{background:white;font-size:9pt;print-color-adjust:exact}article{padding:0;margin:0;max-width:none}article+article{break-before:page}td,th{padding:4pt;font-size:8pt}dt,th{font-size:7pt}small,p,footer{font-size:8pt}h1{font-size:17pt}h2{font-size:11pt;margin-top:10pt}a{text-decoration:none}table{display:table}tbody{display:table-row-group}thead{display:table-header-group}tr{display:table-row}th,td{display:table-cell;border-bottom:1px solid #c9d2d0}td[data-caption]::before{content:none}}
`;

// A static print file, no remote assets, no script and no uploaded documents.
export function permitHtml(floors,values,fingerprint,fr) {
  const tr=(a,b)=>fr?a:b;
  const ix=fr?0:1;
  const {metrics,rows,items,pending,done,problems}=reviewOf(floors,values);
  const site=values.site;
  const n=val=>number(val,fr);
  const help=notes(fr);
  const esc=escape;
  const date=new Date().toLocaleDateString(fr?"fr-FR":"en-GB",{dateStyle:"long"});
  const name=tr("Préparation du permis","Permit preparation");
  const field=(title,text)=>`<div><dt>${esc(title)}</dt><dd>${esc(text)}</dd></div>`;
  const header=(chapter,title)=>`<header><strong>SMK</strong><small>${date} · ${esc(fingerprint.slice(0,12))} · ${chapter} / 02</small></header><h1>${title}</h1>
    <p>${tr("Maroc · Revue interne","Morocco · Internal review")} · ${esc(site.city)} · ${tr("Lot","Lot")} ${esc(site.lot)} · Zone ${esc(site.zone)}</p>`;
  const footer=`<footer>${help.intro}</footer>`;
  const missing=[...Object.keys(fields),...Object.keys(profile)].filter(k=>!site[k].trim() || metrics.invalid[k]);
  const intro=`<div class="summary">${tr("Seuils comparés","Limits compared")} ${rows.length-pending}/${rows.length} ·
    ${tr("Écarts","Mismatches")} ${rows.filter(r=>r.status==="exceeded").length} · ${tr("Saisies du lot à compléter ou corriger","Site fields missing or invalid")} ${missing.length}
    ${missing.length?`<small>${missing.map(k=>(fields[k]||profile[k][0])[ix]).join(" · ")}</small>`:""}</div>`;
  const plot=`<dl>${["plot","datum","roof"].map(k=>field(fields[k][ix],site[k])).join("")}
    ${field(tr("Emprise brute","Footprint"),n(metrics.footprint)+" m²")}
    ${field(tr("Cumul brut","Gross total"),n(metrics.gross)+" m²")}
    ${field(tr("Hauteur des niveaux","Storey stack"),n(metrics.stack)+" m")}</dl>`;
  const actual=fr?"Mesuré":"Measured", limit=fr?"Seuil":"Limit";
  const checks=rows.map(r=>{
    const ref=r.ref;
    const source=[kinds[ref.kind]?.[ix],ref.document,ref.page].filter(Boolean).join(" · ");
    return `<tr><td>${r.label[ix]} <small>${r.op}. ${r.unit}</small></td>
      <td data-caption="${actual}">${n(r.actual)}</td><td data-caption="${limit}">${esc(ref.value)}</td>
      <td class="${["invalid","exceeded"].includes(r.status)?"warn":""}">${ruleLabels[r.status][ix]}<small>${esc(showMargin(r,fr))}</small></td>
      <td class="ref">${esc(source)}</td></tr>`;
  }).join("");
  const lists=phases.map((title,i)=>{
    const entries=items.filter(item=>item.phase===i);
    return `<h2>${i+1} · ${title[ix]} · ${entries.filter(t=>t.done).length}/${entries.length}</h2>
      <table><thead><tr><th style="width:39%">${tr("Point de contrôle","Item")}</th><th style="width:22%">${tr("État","Status")}</th><th>${tr("Référence ou suite","Evidence or action")}</th></tr></thead><tbody>
      ${entries.map(item=>`<tr><td>${item.label[ix]}</td><td class="${item.needsNote || ["missing","issue"].includes(item.status)?"warn":""}">
      ${item.needsNote?tr("À justifier","Evidence needed"):progressLabels[item.status][ix]}</td><td>${esc(item.note)}</td></tr>`).join("")}</tbody></table>`;
  }).join("");
  return `<!doctype html><html lang="${fr?"fr":"en"}"><head><meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
  <meta name="viewport" content="width=device-width,initial-scale=1"><title>SMK · ${name}</title><style>${styles}</style></head>
  <body><article>${header("01",name)}${intro}${plot}<p>${help.measure}</p>
  <h2>${tr("Géométrie de référence","Reference geometry")}</h2>
  <table><thead><tr><th>${tr("Niveau","Storey")}</th><th>${tr("Enveloppe (m)","Envelope (m)")}</th><th>${tr("Altitude (m)","Elevation (m)")}</th><th>${tr("Surface utile (m²)","Usable area (m²)")}</th></tr></thead><tbody>
  ${floors.map(f=>`<tr><td>${esc(f.level.label)}</td><td>${n(f.width)} × ${n(f.depth)} m</td><td data-caption="${tr("Altitude","Elevation")}">${n(f.level.elevation_mm/1000)} m</td><td>${n(f.usable_area)} m²</td></tr>`).join("")}</tbody></table>
  <h2>${tr("Comparaisons documentées","Documented comparisons")}</h2>
  <table><thead><tr><th style="width:23%">${tr("Critère","Check")}</th><th style="width:13%">${actual}</th><th style="width:13%">${limit}</th><th style="width:22%">${tr("Résultat","Result")}</th><th>Source</th></tr></thead>
  <tbody>${checks}</tbody></table><p style="margin-top:10px">${help.rules}</p>${footer}</article>
  <article>${header("02",tr("Suivi des pièces","Document follow-up"))}
  <div class="summary">${tr("Points traités","Items addressed")} ${done}/${items.length} · ${tr("Manquants ou à corriger","Missing or flagged")} ${problems}
  <small>${Object.keys(profile).map(k=>profile[k][0][ix]+" · "+(site[k]?profile[k][Number(site[k])][ix]:"—")).join(" / ")}</small></div>
  <p>${help.checklist}</p>${lists}
  <p style="margin-top:12px">${references.map(([label,href])=>`<a href="${href}" rel="noreferrer">${label}</a>`).join(" · ")}</p>${footer}</article></body></html>`;
}
