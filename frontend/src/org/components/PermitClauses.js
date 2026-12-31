import { useState } from "react";
import { GhostBtn } from "./kit";
import { limits, kinds, parseMilli } from "./permitModel";

// Recognise only complete, unqualified French lines. No attempt is made to
// infer zone applicability, to resolve cross-references or to identify legal
// coefficients from acronyms whose methods can differ from gross footprints.
const labels=new Map([
  ["nombre maximal de niveaux","levels"],["nombre maximum de niveaux","levels"],
  ["hauteur maximale","height"],["hauteur maximale de construction","height"],
  ["hauteur maximale de la construction","height"],
  ["emprise au sol maximale","coverage"],["taux maximal d'emprise au sol","coverage"],
  ["largeur minimale de volee","flight"],["largeur minimale de la volee","flight"],
  ["giron minimal","going"],["hauteur maximale de marche","rise"],
]);
const normalized=line=>line.normalize("NFD").replace(/[\u0300-\u036f]/g,"")
  .toLowerCase().trim().replace(/’/g,"'").replace(/[ \t\u00a0\u202f]+/g," ");

export function parseClauses(raw) {
  if(typeof raw!=="string" || !raw.trim() || raw.length>1400) return null;
  const found={};
  for(const line of raw.trim().split(/\r?\n/)) {
    if(!line.trim()) continue;
    const match=/^([a-z ']+?) *[:=] *(\d{1,5}(?:[.,]\d{1,3})?) *(mm|cm|m|%)?\.?$/.exec(normalized(line));
    if(!match) return null;
    const id=labels.get(match[1]), rawValue=parseMilli(match[2]), unit=match[3];
    if(!id || found[id] || !(rawValue>0)) return null;
    let scaled=rawValue;
    if(id==="levels") {
      if(unit || rawValue%1000!==0) return null;
    } else if(id==="coverage") {
      if(unit!=="%" || rawValue>100000) return null;
    } else {
      if(!["m","cm","mm"].includes(unit)) return null;
      scaled=rawValue*({m:1000,cm:10,mm:1})[unit]/(id==="height"?1000:1);
    }
    const value=String(scaled/1000);
    if(!Number.isSafeInteger(scaled) || parseMilli(value)!==scaled) return null;
    found[id]=value;
  }
  return Object.keys(found).length?found:null;
}

const field="block w-full min-w-0 rounded-lg border px-2 py-2 text-sm";
const style={borderColor:"var(--org-border)",background:"var(--surface)",color:"var(--ink)"};

export default function PermitClauses({fr,apply}) {
  const [lines,edit]=useState("");
  const [kind,pick]=useState("");
  const [document,cite]=useState("");
  const [page,locate]=useState("");
  const [added,record]=useState(0);
  const detected=parseClauses(lines);
  const tr=(a,b)=>fr?a:b;
  const ready=detected && kind && document.trim() && page.trim();
  function useValues() {
    if(!ready || !apply(detected,{kind,document,page})) return;
    edit("");pick("");cite("");locate("");record(Object.keys(detected).length);
  }
  return <details className="min-w-0 space-y-2 rounded-lg border p-3 text-xs" style={style}>
    <summary className="cursor-pointer font-medium" data-testid="permit-extract">
      {tr("Relever des seuils dans un extrait français","Read limits from a French excerpt")}
    </summary>
    <p>{tr("Collez les lignes complètes d’un même article, avec leurs unités. Consultez le texte entier pour les renvois et exceptions. Cette aide de saisie laisse les contrôles à confirmer.",
      "Paste complete lines with units from the same article. Check the full text for exceptions and cross-references. These values still need review.")}</p>
    <label className="block min-w-0">
      {tr("Extrait local, non enregistré","Local excerpt, not retained")}
      <textarea data-testid="permit-lines" className={field} style={style} rows={3} maxLength={1400}
        placeholder={"Hauteur maximale : … m\nGiron minimal : … cm"} value={lines}
        onChange={e=>{edit(e.target.value);record(0);}}/>
    </label>
    {lines.trim() && !detected && <p role="status">{tr(
      "Extrait ambigu ou non reconnu. Vérifiez les conditions, doublons, unités et références sur l’original. Aucune valeur transférée.",
      "Ambiguous or unsupported excerpt. Check the original for conditions, duplicates, units and references. No values transferred.")}</p>}
    {detected && <>
      <ul className="space-y-1">
        {limits.filter(([id])=>detected[id]).map(([id,f,e,unit])=>
          <li key={id}>{tr(f,e)} · {fr?detected[id].replace(".",","):detected[id]} {unit}</li>)}
      </ul>
      <div className="grid min-w-0 gap-2 sm:grid-cols-3">
        <label>{tr("Portée","Scope")}
          <select value={kind} onChange={e=>pick(e.target.value)} className={field} style={style} data-testid="permit-source-kind">
            <option value="">{tr("Choisir","Select")}</option>
            {Object.entries(kinds).map(([v,l])=><option key={v} value={v}>{l[fr?0:1]}</option>)}
          </select>
        </label>
        <label>{tr("Document et version","Document and version")}
          <input value={document} onChange={e=>cite(e.target.value)} autoComplete="off" maxLength={100}
            className={field} style={style} data-testid="permit-source-document"/>
        </label>
        <label>{tr("Page ou article","Page or article")}
          <input value={page} onChange={e=>locate(e.target.value)} autoComplete="off" maxLength={100}
            className={field} style={style} data-testid="permit-source-page"/>
        </label>
      </div>
      <GhostBtn testId="permit-transfer" disabled={!ready} onClick={useValues}>
        {tr("Reporter pour relecture","Copy for review")}
      </GhostBtn>
    </>}
    {added>0 && <p role="status">{tr("Seuils à confirmer dans la grille","Limits to confirm in the table")} · {added}</p>}
  </details>;
}
