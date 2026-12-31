// Local comparisons for the rectangular, vertically aligned LevelStudy stack.
// Thresholds are user-sourced. A match is arithmetic only, never approval.
import { sha256 } from "@noble/hashes/sha256";
import { bytesToHex } from "@noble/hashes/utils";

export const references = [
  ["Taamir", "https://taamir.gov.ma/"],
  ["Rokhas", "https://rokhas.ma/"],
  ["Guide 2025 · § 3.5", "https://www.auejsb.ma/sites/default/files/2026-09/Guide-Procedures-Relatives-Autorisations-Urbanisme-2025-Fr.pdf#page=38"],
];

export const fields = {
  city:["Commune", "Municipality"],
  lot:["Référence du lot", "Lot reference"],
  zone:["Zone et secteur", "Zone and district"],
  plot:["Superficie du terrain (m²)", "Site area (m²)"],
  datum:["RDC par rapport au repère (m)", "Ground floor relative to datum (m)"],
  roof:["Supplément de toiture (m)", "Extra roof height (m)"],
};
export const profile = {
  registration:[["Statut foncier","Land registration"],["immatriculé","registered"],["non immatriculé","unregistered"]],
  operation:[["Nature des travaux","Type of work"],["construction neuve","new building"],["modification ou renouvellement","alteration or renewal"]],
};
export const kinds = {local:["Document local","Local document"],national:["Texte national","National rule"]};
export const limits = [
  ["levels", "Niveaux hors sous-sol","Storeys above ground", "", "max"],
  ["height", "Hauteur au repère","Height from datum","m","max"],
  ["coverage","Emprise brute / terrain","Gross footprint / site","%","max"],
  ["density","Surfaces brutes cumulées / terrain","Gross floor area / site","×","max"],
  ["flight","Largeur de volée","Flight width","mm","min"],
  ["going","Giron","Going","mm","min"],
  ["rise","Hauteur de marche","Riser height","mm","max"],
];

export const ruleLabels = {
  unmeasured:["Mesure à compléter","Measurement pending"],
  missing:["Seuil absent","No threshold"],
  invalid:["Valeur à corriger","Invalid value"],
  context:["Lot à préciser","Lot details needed"],
  evidence:["Référence à préciser","Citation needed"],
  unchecked:["À confirmer","Review needed"],
  exceeded:["Écart confirmé par le calcul","Numerical mismatch"],
  match:["Comparaison favorable","Within entered limit"],
};

export const phases = [["Terrain et implantation","Site and siting"],["Pièces du dépôt","Application documents"],["Avant délivrance","Before issue"]];
export const progressLabels = {
  review:["À examiner","Review"],
  missing:["Manquant","Missing"],
  issue:["À corriger","Correction needed"],
  seen:["Pièce relue","Reviewed"],
  exempt:["Non applicable","Not applicable"],
};
export function evidenceItems({registration,operation}) {
  const title = registration==="1" ? ["Plan des limites de l’ANCFCC","ANCFCC boundary plan"]
    : registration==="2" ? ["Levé topographique","Topographic survey"] : ["Plan des limites ou levé selon le statut","Boundary plan or survey by registration"];
  return [
    [0,"ownership","Justificatif de propriété","Ownership record"],
    [0,"boundary",...title],
    [0,"location","Plan de situation","Location plan",true],
    [0,"site","Implantation, reculs et servitudes","Siting, setbacks and easements"],
    [1,"request","Demande signée et mandat éventuel","Signed application and mandate if any"],
    [1,"architect","Contrat de l’architecte","Architect agreement",true],
    [1,"plans","Plans, façades et coupes coordonnés","Coordinated plans, elevations and sections"],
    ...(operation==="1" ? [] : [[1,"existing","Autorisations et plans antérieurs ou relevé","Earlier permits and drawings or survey",true]]),
    [1,"fire","Sécurité incendie et visas applicables","Fire safety and applicable endorsements"],
    [1,"energy","Performance énergétique","Energy performance",true],
    [2,"form","Fiche de renseignements signée","Signed information sheet"],
    [2,"engineering","Plans techniques de structure","Structural plans"],
    [2,"alignment","Constat d’alignement","Alignment record",true],
    [2,"telecom","Dossier de raccordement télécom","Telecom connection file",true],
    [2,"log","Cahier de chantier","Site log"],
    [2,"fees","Reçus de règlement","Payment receipts"],
    [2,"local","Compléments demandés localement","Additional local requests",true],
  ];
}

const mapRows=(items,key,defaults)=>Object.fromEntries(items.map(row=>[row[key],{...defaults}]));
export function blankReview() {
  return {
    site:Object.fromEntries([...Object.keys(fields),...Object.keys(profile)].map(k=>[k,""])),
    rules:mapRows(limits,0,{value:"",kind:"",document:"",page:"",checked:false}),
    files:mapRows(evidenceItems({}),1,{status:"review",note:""}),
  };
}

// A site or document change invalidates previous decisions. Keep existing
// notes to spare the architect retyping but do not infer fresh approval.
function resetFiles(files) {
  return Object.fromEntries(Object.entries(files).map(([id,f])=>[id,{...f,
    status:["seen","exempt"].includes(f.status)?"review":f.status}]));
}
export function updateSite(state,id,value) {
  const rules=Object.fromEntries(Object.entries(state.rules).map(([k,r])=>[k,{...r,checked:false}]));
  const files=resetFiles(state.files);
  if(id==="operation" || id==="registration") {
    files[id==="operation"?"existing":"boundary"]={status:"review",note:""};
  }
  return {site:{...state.site,[id]:value},rules,files};
}
export function updateRule(state,id,changes) {
  const next={...state.rules[id],checked:false,...changes};
  return {...state,rules:{...state.rules,[id]:next}};
}

const present=v=>!!v.trim();
export function parseMilli(raw, signed=false) {
  const s=raw.trim().replace(",",".");
  if (!/^-?\d{1,7}(?:\.\d{1,3})?$/.test(s) || (!signed && s.startsWith("-"))) return null;
  return Math.round(Number(s)*1000);
}
export function number(value,fr,dp=3) {
  if(!Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(fr?"fr-FR":"en-GB",{maximumFractionDigits:dp}).format(value);
}

const safePositive=n=>Number.isSafeInteger(n) && n>0;
const mm=x=>Number.isFinite(x) && x>0 && Math.abs(1000*x-Math.round(1000*x))<0.00001 ? Math.round(1000*x):null;
export function measurements(floors,site) {
  const stairs=floors.map(f=>f.level?.stairs||{});
  const spans=floors.map(f=>[mm(f.width),mm(f.depth)]);
  const aligned=spans.every(([w,d])=>safePositive(w*d) && w===spans[0][0] && d===spans[0][1]);
  const footprint=aligned ? spans[0][0]*spans[0][1] : null;
  const plot=parseMilli(site.plot), datum=parseMilli(site.datum,true), roof=parseMilli(site.roof);
  const summed=stairs.reduce((n,s)=>n+s.floor_height_mm,0);
  let z=0;
  const vertical=floors.every((f,i)=>{
    const good=f.level?.elevation_mm===z && safePositive(stairs[i].floor_height_mm);
    z+=stairs[i].floor_height_mm;
    return good;
  });
  const badHeight=vertical && datum!==null && roof!==null && summed+datum+roof<=0;
  const plotTooSmall=!!footprint && plot>0 && footprint>plot*1000;
  const invalid={
    plot:present(site.plot) && (!(plot>0) || plotTooSmall),
    datum:(present(site.datum) && datum===null) || badHeight,
    roof:present(site.roof) && roof===null,
  };
  const lower=stairs.slice(0,-1);
  function min(key) {
    return lower.length && lower.every(x=>safePositive(x[key])) ? [Math.min(...lower.map(x=>x[key])),1] : null;
  }
  const ratio=!!footprint && plot>0 && !plotTooSmall;
  const values={
    levels:[floors.length,1],
    coverage:ratio ? [100*footprint,plot*1000]:null,
    density:ratio ? [floors.length*footprint,plot*1000]:null,
    height:vertical && datum!==null && roof!==null && !badHeight ? [summed+datum+roof,1000]:null,
    flight:min("flight_width_mm"),going:min("going_mm"),
    rise:vertical && lower.length && lower.every(x=>safePositive(x.risers)) ?
      lower.map(x=>[x.floor_height_mm,x.risers]).reduce((a,b)=>a[0]*b[1]>=b[0]*a[1]?a:b):null,
  };
  return {values,invalid,plotTooSmall,footprint:aligned ? footprint/1e6:null,
    gross:aligned ? floors.length*footprint/1e6:null,stack:vertical ? summed/1000:null};
}

export function reviewOf(floors,{site,rules,files}) {
  const metrics=measurements(floors,site);
  const context=["city","lot","zone"].every(k=>present(site[k]));
  const rows=limits.map(([id,fr,en,unit,op])=>{
    const ref=rules[id], pair=metrics.values[id], val=parseMilli(ref.value);
    const invalid=!(val>0) || (id==="levels" && val%1000!==0) || (id==="coverage" && val>100000);
    // Rational cross-products preserve exact equality, including a riser
    // calculated from storey height rather than its rounded screen label.
    const delta=pair && !invalid ? (val*pair[1]-1000*pair[0])*(op==="max"?1:-1) : null;
    const invalidMeasure=(id==="height" && (metrics.invalid.datum || metrics.invalid.roof)) ||
      (["coverage","density"].includes(id) && metrics.invalid.plot);
    const status=invalidMeasure ? "invalid" : !present(ref.value)?"missing":
      invalid || (pair && (!Number.isSafeInteger(delta) || !Number.isSafeInteger(val*pair[1])))?"invalid":
      !pair?"unmeasured":!context?"context":!ref.kind || !present(ref.document) || !present(ref.page)?"evidence":
      !ref.checked?"unchecked":delta<0?"exceeded":"match";
    return {id,label:[fr,en],unit,op,ref,status,actual:pair ? pair[0]/pair[1]:null,
      margin:status==="match"||status==="exceeded"?delta/(pair[1]*1000):null};
  });
  const items=evidenceItems(site).map(([phase,id,fr,en,optional])=>{
    const {status,note}=files[id];
    const needsNote=["seen","exempt"].includes(status) && !present(note);
    return {id,phase,label:[fr,en],optional,status,note,needsNote,done:!needsNote && ["seen","exempt"].includes(status)};
  });
  const blocked=rows.filter(v=>v.status==="exceeded"||v.status==="invalid").length;
  const pending=rows.filter(v=>v.margin===null).length;
  return {metrics,rows,items,blocked,pending,context,done:items.filter(i=>i.done).length,
    problems:items.filter(i=>["issue","missing"].includes(i.status)).length};
}

export function reviewKey(floors,scope) {
  // Do not export the project identifier, coordinates, SVG, IFC or floor data.
  const key=JSON.stringify([scope,floors.map(f=>[f.id,f.width,f.depth,f.level,f.geometry,f.cells,f.openings])],
    (_,value)=>value && typeof value==="object" && !Array.isArray(value)
      ? Object.fromEntries(Object.keys(value).sort().map(k=>[k,value[k]])) : value);
  const bytes=new Uint8Array(key.length*2);
  for(let i=0;i<key.length;i++) {
    bytes[2*i]=key.charCodeAt(i)&255;
    bytes[2*i+1]=key.charCodeAt(i)>>>8;
  }
  return bytesToHex(sha256(bytes));
}
const format="smk-permit-review-1";
export const saveDraft=(key,data)=>JSON.stringify({format,key,data},null,2);
function requireValue(test) {
  if(!test) throw new Error("format");
}
export function readDraft(raw,key) {
  const rec=JSON.parse(raw);
  requireValue(rec?.format===format && rec.data);
  if(rec.key!==key) throw new Error("stale");
  // Whitelist the shape and strings. No stored verdict, no HTML, no API calls.
  const target=blankReview();
  function copy(dst,src) {
    requireValue(src && typeof src==="object" && !Array.isArray(src) && Object.keys(src).length===Object.keys(dst).length);
    for(const k of Object.keys(dst)) {
      requireValue(Object.prototype.hasOwnProperty.call(src,k));
      const v=src[k];
      if(typeof dst[k]==="object") copy(dst[k],v);
      else {
        requireValue(typeof v===typeof dst[k]);
        if(typeof v==="string") {
          const max=k==="note"?180:["value","datum","plot","roof"].includes(k)?12:100;
          requireValue(v.length<=max && !/[\u202A-\u202E\u2066-\u2069]/.test(v) && !Array.from(v).some(ch=>ch.charCodeAt(0)<32));
        }
        dst[k]=v;
      }
    }
  }
  copy(target,rec.data);
  for(const k of Object.keys(profile)) requireValue(["","1","2"].includes(target.site[k]));
  for(const row of Object.values(target.rules)) {
    requireValue(["","local","national"].includes(row.kind));
    row.checked=false;
  }
  for(const [,id,,,optional] of evidenceItems({})) {
    const status=target.files[id].status;
    requireValue(Object.keys(progressLabels).includes(status) && (status!=="exempt" || optional));
  }
  target.files=resetFiles(target.files);
  return target;
}
