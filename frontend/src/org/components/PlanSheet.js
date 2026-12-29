import { useEffect, useRef, useState } from "react";
import { Download, Paperclip, X } from "lucide-react";
import api from "@/org/lib/api";
import { GhostBtn, PrimaryBtn } from "./kit";
import { downloadLocal } from "./studyFiles";

const border = { borderColor:"var(--org-border)" };
const field = { ...border, color:"var(--ink)", background:"var(--surface)" };
const muted = { color:"var(--ink-muted)" };
const danger = { color:"var(--danger)" };
const scales = [20,25,50,75,100,125,150,200,250,500];

function validReport(data) {
  return typeof data?.ready==="boolean" &&
    Array.isArray(data.issues) && data.issues.every(i=>typeof i?.message==="string") &&
    Array.isArray(data.views) && data.views.every(v=>typeof v?.label==="string") &&
    (!data.ready || (data.views.length>0 && scales.includes(data.scale) &&
      Number.isInteger(data.dimensions) && data.dimensions>0));
}

export default function PlanSheet({ path, lang, run, busy, validationDetail }) {
  const fr = lang==="fr";
  const tr = (a,b)=>fr ? a : b;
  const picker = useRef(null);
  const request = useRef(null);
  const [file,setFile] = useState(null);
  const [scale,setScale] = useState("auto");
  const [report,setReport] = useState(null);
  const [confirmed,confirm] = useState(false);
  const [error,fail] = useState("");
  const mismatch = report?.ready && scale!=="auto" && Number(scale)!==report.scale;
  const ready = report?.ready===true && !mismatch && !report.issues.some(i=>i.severity==="error");
  const metres = value=>Number.isFinite(value) && value>0 ? value.toFixed(2).replace(".",fr?",":".") : "—";
  const count = value=>Number.isInteger(value) && value>=0 ? value : "—";

  useEffect(()=>()=>request.current?.abort(),[]);

  function reset() {
    request.current?.abort();
    setReport(null);
    confirm(false);
    fail("");
  }
  function choose(next) {
    reset();
    setScale("auto");
    const valid = next && /\.pdf$/i.test(next.name) && (!next.type || next.type==="application/pdf") &&
      next.size>0 && next.size<=8*1024*1024;
    setFile(valid ? next : null);
    if (next && !valid) fail(tr("Choisissez un PDF non vide de 8 Mio maximum.",
      "Choose a non-empty PDF up to 8 MiB."));
  }
  function submit(action) {
    const review = action==="review";
    if (busy || !file || (!review && !report) || (action==="pdf" && !(ready && confirmed))) return;
    run(async()=>{
      if (review) reset();
      else fail("");
      const controller = new AbortController();
      request.current = controller;
      const params = { scale:action==="pdf" ? report.scale : scale };
      if (action==="pdf") params.confirmed = true;
      try {
        const {data} = await api.post(path+"/guide/sheet/"+action,file,{
          signal:controller.signal, params, headers:{"Content-Type":"application/pdf"}, timeout:180000,
          responseType:review ? "json" : "blob",
        });
        if (controller.signal.aborted) return;
        if (review) {
          if (!validReport(data)) {
            fail(tr("Analyse incomplète. Vérifiez l’échelle et relancez la lecture du PDF.",
              "Incomplete analysis. Check the scale and read the PDF again."));
            return;
          }
          setReport(data);
        } else {
          if (!data?.size || data.type!=="application/pdf") throw new Error("Invalid PDF");
          downloadLocal(data,action==="pdf" ? "SMK-Planche-cotee.pdf" : "SMK-Fiche-controle.pdf");
        }
      } catch (err) {
        const detail = await validationDetail(err.response?.data);
        if (controller.signal.aborted) return;
        fail(detail || (review ?
          tr("Lecture impossible. Vérifiez le PDF vectoriel et réessayez.","Could not read the drawing. Check the vector PDF and try again.") :
          tr("Le PDF demandé n’a pas pu être produit. Réessayez.","The requested PDF could not be created. Try again.")));
      }
    });
  }

  return <section className="min-w-0 space-y-3" data-testid="sheet-panel">
    <div className="space-y-1">
      <h3 className="text-base font-semibold">{tr("Préparer l’autorisation","Prepare for permit review")}</h3>
      <p style={muted}>{tr("Choisissez une seule page PDF vectorielle, sans mot de passe. SMK ajoute les cotes sur une copie et conserve la mise en page d’origine. Le fichier ne rejoint pas l’historique du projet.",
        "Choose a single unprotected vector PDF page. SMK adds dimensions to a copy with the original layout. The file is not saved to project history.")}</p>
    </div>
    <div className="flex flex-wrap items-end gap-2">
      <input hidden type="file" ref={picker} data-testid="sheet-file" accept=".pdf,application/pdf"
        onChange={e=>{const next=e.target.files?.[0]; e.target.value=""; if (next) choose(next);}}/>
      <GhostBtn testId="sheet-select" onClick={()=>picker.current.click()}>
        <Paperclip size={15}/>{file ? tr("Changer de PDF","Change PDF") : tr("Choisir un PDF","Choose PDF")}
      </GhostBtn>
      <label className="min-w-0">{tr("Échelle du dessin","Drawing scale")}
        <select className="mt-1 block max-w-full rounded-lg border px-3 py-2 text-sm" style={field}
          data-testid="sheet-scale" disabled={!file} value={scale} onChange={e=>{reset();setScale(e.target.value);}}>
          <option value="auto">{tr("Détection automatique","Detect automatically")}</option>
          {scales.map(n=><option key={n} value={n}>1/{n}</option>)}
        </select>
      </label>
      <PrimaryBtn testId="sheet-review" disabled={!file || busy} onClick={()=>submit("review")}>
        {tr("Analyser la planche","Analyse sheet")}
      </PrimaryBtn>
    </div>
    {file ? <div className="flex items-center gap-2">
      <span className="min-w-0 break-all">{file.name}</span>
      <button type="button" data-testid="sheet-remove" className="p-2" aria-label={tr("Retirer le PDF","Remove PDF")}
        onClick={()=>choose(null)}><X size={16}/></button>
    </div> : <p className="text-xs" style={muted}>{tr("8 Mio maximum","8 MiB maximum")}</p>}

    {report && <div data-testid="sheet-report" className="min-w-0 space-y-3 rounded-lg border p-3" style={border}>
      <div className="flex flex-wrap justify-between gap-2" role="status">
        <strong>{scales.includes(report.scale) ?
          tr("Échelle","Scale")+" 1/"+report.scale+" · "+(report.scale_source==="dimensions" ?
            tr("cotes imprimées","printed dimensions") : report.scale_source==="manual" ?
              tr("saisie manuelle","manual input") : tr("à vérifier","check required")) :
          tr("Échelle à préciser","Scale required")}</strong>
        <span>{tr("Vues","Views")} · {report.views.length} / {tr("Cotes proposées","Proposed dimensions")} · {count(report.dimensions)}</span>
      </div>
      {!!report.views.length && <>
        <div className="grid gap-2 sm:grid-cols-2">
          {report.views.map((v,i)=><div className="min-w-0 rounded-lg border p-2" style={border} key={i}>
            <div className="flex flex-wrap justify-between gap-1">
              <strong className="break-words">{v.label}</strong>
              <span>{metres(v.width_m)} × {metres(v.depth_m)} m</span>
            </div>
            <p>{count(v.dimensions)} {v.dimensions===1 ? tr("cote","dimension") : tr("cotes","dimensions")}</p>
            <p className="text-xs" style={muted}>{tr("Segments de murs","Wall segments")} {count(v.walls)} · {tr("Portes","Doors")} {count(v.doors)} · {tr("Fenêtres","Windows")} {count(v.windows)}</p>
          </div>)}
        </div>
        <p className="text-xs" style={muted}>{tr("Repérage graphique indicatif. Un zéro signifie qu’aucun élément n’a été reconnu. Vérifiez les ouvertures sur l’original.",
          "These are graphical estimates. Zero means no element was recognised. Check openings on the original.")}</p>
      </>}
      {!!report.issues.length && <div className="space-y-1 border-l-2 pl-3" style={{borderColor:"var(--org-accent)"}}>
        <strong>{tr("Points à vérifier","Checks")}</strong>
        {report.issues.map((issue,i)=><p key={i} style={issue.severity==="error" ? danger : undefined}>{issue.message}</p>)}
      </div>}
      {mismatch && <p role="alert" style={danger}>{tr("L’échelle du rapport diffère de votre sélection.",
        "The scale in the report differs from your selection.")}</p>}
      {ready ? <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" data-testid="sheet-confirm" checked={confirmed} onChange={e=>confirm(e.target.checked)}/>
        {tr("J’ai vérifié deux distances connues par vue sur l’original et je confirme l’échelle 1/"+report.scale+" de cette copie de travail.",
          "I checked two known distances per view on the original and confirm the 1/"+report.scale+" scale for this working copy.")}
      </label> : <p style={danger}>{tr("Cotation suspendue. Vérifiez les points signalés puis relancez l’analyse.",
        "Dimensioning is on hold. Review the findings and run the analysis again.")}</p>}
      <div className="flex flex-wrap gap-2">
        {ready && <PrimaryBtn testId="sheet-pdf" disabled={busy || !confirmed} onClick={()=>submit("pdf")}>
          <Download size={15}/>{tr("PDF coté","Dimensioned PDF")}
        </PrimaryBtn>}
        <GhostBtn testId="sheet-checklist" disabled={busy} onClick={()=>submit("checklist")}>
          <Download size={15}/>{tr("Fiche de contrôle","Review checklist")}
        </GhostBtn>
      </div>
      <p className="text-xs" style={muted}>{tr("Imprimez à 100 % et contrôlez une distance connue. Ce contrôle ne vaut pas autorisation. L’architecte valide les pièces avant dépôt.",
        "Print at 100% and check a known distance. This review does not grant a permit. The architect must validate the documents before filing.")}</p>
    </div>}
    {error && <p role="alert" style={danger}>{error}</p>}
  </section>;
}
