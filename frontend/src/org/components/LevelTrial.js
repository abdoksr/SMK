import {useState} from "react";
import {reviewKey} from "./permitModel";
import {downloadLocal} from "./studyFiles";
import {GhostBtn} from "./kit";

const bounds={baseline:[1,60000],study:[1,60000],correction:[0,60000],changes:[0,5000]};
const initial={baseline:"",study:"",correction:"",changes:"",sample:"demo",decision:"",tool:""};
const oneOf=(value,options)=>typeof value==="string"&&options.includes(value);
const schema="smk-trial-35";
function valid(row) {
  return row?.schema===schema&&typeof row.project==="string"&&/^[a-f0-9]{64}$/.test(row.project)&&
    oneOf(row.sample,["demo","real"])&&oneOf(row.decision,["yes","no"])&&
    oneOf(row.tool,["none","archicad","autocad","other"])&&
    oneOf(row.layers,["match","changed","unknown"])&&
    Object.entries(bounds).every(([k,[min,max]])=>Number.isSafeInteger(row[k])&&row[k]>=min&&row[k]<=max);
}

export function makeTrial(scope,values,report) {
  if(!scope)return null;
  const row={schema,project:reviewKey([],"smk35/trial/"+scope),
    sample:values.sample,decision:values.decision,tool:values.tool,
    layers:report?.ok===true?"match":report?.ok===false?"changed":"unknown"};
  for(const k of Object.keys(bounds)){
    if(!/^\d{1,5}$/.test(values[k]))return null;
    row[k]=Number(values[k]);
  }
  return valid(row)?row:null;
}

export function trialTotals(rows) {
  if(!rows.length||rows.length>50||!rows.every(valid))throw Error("format");
  const real=rows.filter(v=>v.sample==="real");
  if(new Set(real.map(v=>v.project)).size!==real.length)throw Error("duplicate");
  const sum=k=>real.reduce((n,r)=>n+r[k],0);
  const old=sum("baseline"),now=sum("study")+sum("correction");
  return {projects:real.length,excluded:rows.length-real.length,changes:sum("changes"),
    accepted:real.filter(v=>v.decision==="yes").length,external:real.filter(v=>v.tool!=="none").length,
    minutes:old-now,gain:old?Math.round((1-now/old)*1000)/10:null};
}

export default function LevelTrial({fr,scope,report,canExport}){
  const [values,set]=useState(initial), [summary,show]=useState(null), [error,warn]=useState("");
  const tr=(a,b)=>fr?a:b;
  const row=makeTrial(scope,values,report);
  const labels={baseline:tr("Durée habituelle, corrections comprises (min)","Usual time including corrections (min)"),
    study:tr("Étude avec SMK (min)","Study with SMK (min)"),correction:tr("Reprise et corrections (min)","Rework and corrections (min)"),
    changes:tr("Nombre de corrections","Number of corrections")};
  const field="mt-1 block w-full min-w-0 rounded-lg border p-2 text-sm";
  const border={borderColor:"var(--org-border)",background:"var(--surface)"};
  function control(key,label,opts) {
    return <label className="min-w-0" key={key}>{label}
      <select style={border} className={field} data-testid={"trial-"+key} value={values[key]}
        onChange={e=>set({...values,[key]:e.target.value})}>
        {Object.entries(opts).map(([v,name])=><option key={v} value={v}>{name}</option>)}
      </select>
    </label>;
  }
  async function load(e){
    const files=Array.from(e.target.files||[]);e.target.value="";
    if(!files.length)return;
    warn("");show(null);
    try{
      if(files.length>50||files.some(f=>!f.size||f.size>3000))throw Error("size");
      show(trialTotals(await Promise.all(files.map(async f=>JSON.parse(await f.text())))));
    }catch(err){
      warn(err.message==="duplicate"?tr("Doublon. Sélectionnez une seule fiche par projet.",
        "Duplicate. Select one record per project."):tr("Sélectionnez 1 à 50 relevés SMK valides.","Choose 1 to 50 valid SMK trial records."));
    }
  }
  return <details className="mt-3 space-y-3 border-t pt-3 text-xs" style={{borderColor:"var(--org-border)"}}>
    <summary className="cursor-pointer font-semibold" data-testid="trial-toggle">{tr("Mesurer la reprise en cabinet","Record a practice trial")}</summary>
    <p>{tr("Comparez un même périmètre sur dix projets distincts. Notez toutes les reprises, y compris les refus. Le fichier local contient une empreinte de projet sans nom ni plan. Il reste confidentiel.",
      "Compare equivalent tasks across ten distinct projects. Record all rework, including rejected studies. Local files contain a project fingerprint without names or plans. Keep them private.")}</p>
    <div className="grid min-w-0 items-end gap-3 sm:grid-cols-2">
      {control("sample",tr("Contexte","Context"),{demo:tr("Essai simulé","Demo"),real:tr("Projet réel anonymisé","Anonymised real project")})}
      {control("tool",tr("Reprise constatée","Observed external test"),{"":"—",none:tr("Non testée","Untested"),archicad:"Archicad",autocad:"AutoCAD",other:tr("Autre logiciel","Other software")})}
      {Object.entries(labels).map(([k,label])=><label key={k} className="min-w-0">{label}
        <input style={border} className={field} data-testid={"trial-"+k} min={bounds[k][0]} max={bounds[k][1]}
          type="number" step={1} value={values[k]} onChange={e=>set({...values,[k]:e.target.value})}/></label>)}
      {control("decision",tr("Décision de l’architecte","Architect review"),{"":"—",yes:tr("Retenue","Accepted"),no:tr("Écartée","Rejected")})}
    </div>
    {row&&<p role="status">{tr("Écart sur cette étude","Difference on this study")} · {row.baseline-row.study-row.correction} min
      {" · "}{tr("un résultat négatif indique du temps supplémentaire","a negative result means extra time")}</p>}
    <GhostBtn disabled={!row||!canExport} testId="trial-export" onClick={()=>downloadLocal(
      new Blob([JSON.stringify(row)],{type:"application/json"}),"SMK-Essai-"+row.project.slice(0,10)+".json")}>
      {tr("Exporter le relevé","Export trial record")}</GhostBtn>
    <label className="block font-medium">{tr("Comparer les relevés locaux (JSON)","Compare local records (JSON)")}
      <input type="file" multiple accept=".json,application/json" onChange={load} data-testid="trial-input" className="mt-1 block w-full min-w-0"/></label>
    {error&&<p role="alert">{error}</p>}
    {summary&&<p role="status" data-testid="trial-total" className="break-words leading-6">
      {summary.projects} {tr("projets distincts sur 10 visés","distinct projects, target 10")} · {summary.excluded} {tr("simulations exclues","demos excluded")}
      {summary.projects>0&&<><br/>{tr("Gain global","Overall savings")} {summary.minutes} min ({summary.gain} %) · {summary.changes} {tr("corrections","changes")}
        <br/>{summary.accepted}/{summary.projects} {tr("études retenues","studies accepted")} · {summary.external}/{summary.projects} {tr("reprises externes déclarées","reported external reviews")}</>}
    </p>}
    <p>{tr("Données déclaratives. La comparaison de calques ne prouve pas une reprise externe. Quitter la page efface les saisies non exportées.",
      "Self-reported data. Layer comparison does not establish an external round trip. Export records before leaving.")}</p>
  </details>;
}
