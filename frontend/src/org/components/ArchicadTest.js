import { useState } from "react";
import { Download } from "lucide-react";
import ArchicadQuantities from "./ArchicadQuantities";
import { PrimaryBtn } from "./kit";
import { inspectDrawing, measuredMm, scaleCheck } from "./ArchicadDxf";

const muted = { color:"var(--ink-muted)" };
const border = { borderColor:"var(--org-border)" };
const input = "min-w-0 w-full rounded-lg border px-2 py-2 text-sm";
const field = { ...border, backgroundColor:"var(--surface)", color:"var(--ink)" };

// Local association of source and returned bytes. Never infer which program
// wrote a file. Browsers without Web Crypto keep the manual workflow.
async function inspectFile(file,plan,original=null) {
  if (!/\.dxf$/i.test(file.name) || !file.size || file.size>2000000) return {status:"invalid"};
  const raw=await file.text();
  const result=inspectDrawing(raw,plan,!!original,original);
  if (result.status!=="ok") return result;
  const canonical=raw.replace(/^\uFEFF/,"").trimEnd().split(/\r?\n/).map(s=>s.trim()).join("\n");
  if (original?.canonical===canonical) return {...result,status:"duplicate"};
  let digest="";
  if (file.arrayBuffer && window.crypto?.subtle) {
    const bytes=await window.crypto.subtle.digest("SHA-256",await file.arrayBuffer());
    digest=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
  }
  return {...result,digest,canonical:original ? null : canonical};
}

function measurements(report,tr) {
  if (!report?.rows) return [];
  const labels={
    walls:tr("Murs","Walls"), partitions:tr("Cloisons","Partitions"),
    surfaces:tr("Contours des pièces","Room contours"), doors:tr("Tracés des portes","Door strokes"),
    windows:tr("Tracés des fenêtres","Window strokes"), court:tr("Cour ou patio","Court or patio"),
    limits:tr("Limites","Limits"), stair_treads:tr("Marches","Stair treads"),
    stair_rails:tr("Garde-corps","Guardrails"), stair_route:tr("Sens de parcours","Stair direction"),
  };
  const lines=[];
  const number=n=>Number(n.toFixed(3)).toLocaleString(tr("fr-FR","en-GB"),{maximumFractionDigits:3});
  if (report.motion) {
    const {degrees,dx,dy}=report.motion;
    lines.push(tr("Même géométrie dans un autre repère.","Same geometry in a different frame.")+
      " "+tr("Rotation","Rotation")+" "+degrees+"° · ΔX "+number(dx)+" mm · ΔY "+number(dy)+" mm. "+
      tr("Rétablissez l’origine et l’orientation avant toute superposition.",
         "Restore the origin and orientation before overlaying drawings."));
  }
  for (const r of report.rows) {
    if (!r.expected && !r.actual) continue;
    if (r.split) {
      lines.push("✓ "+labels[r.key]+" · "+r.expected+" → "+r.actual+
        tr(" tracés · même géométrie après découpage"," strokes · same geometry after splitting"));
      continue;
    }
    const extras = r.actual-r.matched;
    lines.push((r.ok?"✓ ":"⚠ ")+labels[r.key]+" · "+r.matched+"/"+r.expected+
      (extras ? tr(" · tracés non reconnus "," · unmatched strokes ")+extras : ""));
    if (r.key==="surfaces") {
      lines.push(tr("Somme des contours","Sum of outlines")+" · "+number(r.area)+" → "+number(r.returnedArea)+" m²");
      if (r.missing.length && !report.motion)
        lines.push(tr("Contours à revoir · ","Check contours · ")+r.missing.join(", "));
    }
  }
  if (report.labelCheck!==null) lines.push((report.labelCheck ? "✓ " : "⚠ ")+
    tr("Textes, accents et positions","Text, accents and positions")+" · "+report.labels.length);
  const d=report.dimensionCheck;
  if (!d) lines.push(tr("Cotes natives non contrôlées. Vérifiez-les sur le PDF.",
    "Native dimensions not checked. Review them against the PDF."));
  else {
    const reasons={
      unsupported:tr("Cote non linéaire, masquée ou incomplète.","Nonlinear, hidden or incomplete dimension."),
      override:tr("Valeur de cote remplacée ou masquée.","Overridden or suppressed dimension text."),
      scale:tr("Facteur de cote modifié ou style non vérifiable.","Changed dimension factor or unverifiable style."),
      measurement:tr("Mesure enregistrée différente de la distance entre les attaches.",
        "Recorded measurement differs from the distance between extension origins."),
    };
    if (d.expected===null) lines.push(tr("Cotes sans référence dans le modèle","No model reference for dimensions")+" · "+d.actual);
    else lines.push((d.ok ? "✓ " : "⚠ ")+tr("Cotes natives identiques","Matching native dimensions")+
      " · "+d.matched+"/"+d.expected+" · "+tr("lues","read")+" "+d.actual);
    for (const fault of d.faults) lines.push("⚠ "+reasons[fault]);
    for (const [vertical,start,end,ref] of d.missing.slice(0,3)) {
      lines.push(tr("À vérifier","Check")+" · "+(vertical ? "↕ " : "↔ ")+number((end-start)/1000)+
        " mm · "+(vertical ? "X" : "Y")+" = "+number(ref/1000)+" mm");
    }
    if (d.missing.length>3) lines.push("+"+(d.missing.length-3)+tr(" autres cotes à revoir"," more dimensions to review"));
  }
  if (report.digest) lines.push("SHA-256 · "+report.digest);
  return lines;
}

function Checks({report,tr}) {
  const lines=measurements(report,tr);
  if (!lines.length) return null;
  return <details open={report.status!=="ok"} className="rounded-lg border p-2 text-sm" style={border}>
    <summary className="cursor-pointer">{tr("Contrôle des tracés, textes et cotes","Stroke, text and dimension checks")}</summary>
    <ul className="mt-1 space-y-1">{lines.map((line,i)=><li className="break-words" key={i}>{line}</li>)}</ul>
  </details>;
}

function Workstation({ plan, fr }) {
  const tr = (a,b) => fr ? a : b;
  const [software, selectSoftware] = useState("Archicad");
  const autocad = software==="AutoCAD";
  const [status, setStatus] = useState("pending");
  const [returned, setReturned] = useState("pending");
  const [original,setOriginal]=useState(null);
  const [comparison,setComparison]=useState(null);
  const [width, setWidth] = useState("");
  const [depth, setDepth] = useState("");
  const [version, setVersion] = useState("");
  const [translator, setTranslator] = useState("");
  const [returnedHere, confirmReturn] = useState(false);
  function resetReturn() {
    setTranslator(""); confirmReturn(false); setChecks({}); setComparison(null);
  }
  const [checks, setChecks] = useState({});
  const expected = [plan.width, plan.depth].map(n => Math.round(1000*n));
  const measured = [width, depth];
  const scale = scaleCheck(expected, measured);
  const validVersion = (autocad ? /^(?:19|20)\d{2}$/ : /^[1-9]\d$/).test(version);
  const dimensions = expected.join(" × ")+" mm";
  const reference = /^[a-f0-9]{16}$/.test(plan.id) ? plan.id : "";
  const checklist = [
    ["layers", tr("J’ai vérifié les calques et les contours des pièces sur SMK-SURFACES.",
      "I checked the layers and room outlines on SMK-SURFACES.")],
    ["annotations", tr("Les noms, accents, cotes et l’orientation nord correspondent au PDF.",
      "Names, accents, dimensions and north orientation match the PDF.")],
    ["openings", tr("J’ai comparé les ouvertures, les battements des portes et le mobilier au PDF.",
      "I compared openings, door swings and furnishings to the PDF.")],
  ];
  if (plan.level) checklist.push(["storey",tr("J’ai vérifié le repérage de l’étage et la superposition de la trémie.",
    "I checked the floor label and the alignment of the stair opening.")]);
  const reviewed = checklist.every(([key]) => checks[key]);
  const match = scale === "ok" && status === "ok";
  const recorded = returned==="ok" && !!original?.digest && !!comparison?.digest &&
    comparison.digest!==original.digest && comparison.labelCheck===true &&
    translator.trim().length>=2 && returnedHere && !!reference;
  const finished = match && reviewed && validVersion && ["ok","pending","duplicate"].includes(returned);
  const dxfLabels = {
    pending: tr("Choisissez le DXF original de l’esquisse affichée.", "Select the original DXF of the displayed sketch."),
    reading: tr("Vérification locale…", "Checking locally…"),
    ok: tr("Millimètres, murs, cloisons et contours identiques à l’esquisse.",
      "Millimetres, walls, partitions and outlines match the sketch."),
    mismatch: tr("La géométrie diffère de cette variante. Reprenez le DXF correspondant.",
      "The geometry differs from this option. Select its matching DXF."),
    dimensions:tr("Cotes SMK-COTES absentes, altérées ou illisibles. Reprenez le DXF original de ce niveau.",
      "Missing, changed or unreadable SMK-COTES dimensions. Select this floor’s original DXF."),
    invalid: tr("Sélectionnez un export DXF SMK non modifié de 2 Mo maximum.",
      "Choose an unmodified SMK DXF export up to 2 MB."),
    units: tr("Le DXF ne déclare pas correctement le millimètre. Exportez-le à nouveau.",
      "The DXF does not declare millimetres correctly. Export again."),
  };
  const scaleLabels = {
    pending: tr("Mesurez les deux dimensions dans ", "Measure both dimensions in ")+software+".",
    invalid: tr("Entrez des longueurs positives en mm sans texte.", "Enter positive values in mm without text."),
    ok: tr("Les deux mesures saisies correspondent.", "Both entered measurements match."),
    mismatch: tr("Écart de mesure. Vérifiez le millimètre, la largeur et la profondeur sur une nouvelle copie.",
      "Measurement mismatch. Check units, width and depth on a fresh copy."),
  };
  async function select(event) {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = "";
    setReturned("pending"); setStatus("reading"); setOriginal(null); resetReturn();
    setWidth(""); setDepth(""); setVersion("");
    try {
      const result=await inspectFile(file,plan);
      setOriginal(result); setStatus(result.status);
    } catch {
      setStatus("invalid");
    }
  }
  async function inspectReturn(e) {
    const file=e.target.files?.[0];
    e.target.value="";
    if(!file) return;
    setReturned("reading");resetReturn();
    try {
      const result=await inspectFile(file,plan,original);
      setComparison(result); setReturned(result.status);
    } catch {setReturned("invalid");}
  }
  const returnMessage={
    pending:tr("Retour DXF non testé.","Returned DXF not tested."),
    reading:tr("Comparaison locale…","Comparing locally…"),
    duplicate:tr("Même contenu que l’original. Réexportez sous un autre nom depuis le logiciel testé. Aller-retour non établi.",
      "The content matches the original file. Re-export a new file from your CAD software. Round trip not established."),
    annotations:tr("Géométrie conservée, mais un texte, un accent ou sa position diffère. Vérifiez les calques SMK-TEXTES et SMK-COUR.",
      "Geometry retained, but text, accents or placement changed. Check SMK-TEXTES and SMK-COUR."),
    dimensions:tr("Cotation modifiée ou non vérifiable. Conservez les cotes linéaires natives sur SMK-COTES en millimètres, sans les décomposer.",
      "Dimensions changed or unverifiable. Preserve native linear dimensions in millimetres on SMK-COTES without exploding them."),
    invalid:tr("DXF de retour non comparable. Conserver les polylignes fermées 2D et les calques SMK.",
      "Cannot compare. Keep the closed 2D polylines and SMK layers."),
    units:tr("Unité modifiée ou absente. Vérifiez l’export en millimètres.","Missing or changed units. Check the millimetre export."),
    mismatch:tr("Écart de tracé ou de calques. Vérifiez le niveau, la variante et le détail ci-dessous.",
      "Geometry or layer mismatch. Check the floor, option and details below."),
    ok:tr("Contours de retour identiques au micromètre près. Logiciel d’origine non vérifiable.",
      "Return contours match to the nearest micrometre. Source software cannot be verified."),
  };
  function receipt() {
    if (!finished) return;
    const lines = [
      tr("SMK • Essai déclaré sur le poste", "SMK • Self-reported workstation check"),
      new Date().toISOString(), software+" "+version,
      ...(recorded ? [
        tr("Retour DXF distinct comparé · réexport déclaré sur ce poste",
           "Distinct DXF return compared · self-reported workstation export"),
        tr("Traducteur ou profil","Translator or profile")+" · "+translator.trim(),
      ] : [tr("Déclaration manuelle seule · aller-retour non documenté",
              "Manual declaration only · round trip not documented")]),
      ...(plan.level ? [plan.level.label+" · "+plan.level.elevation_mm+" mm"] : []),
      ...(reference ? [tr("Variante", "Option")+" · "+reference] : []),
      tr("Référence SMK", "SMK reference")+" · "+dimensions,
      tr("Contrôle local du DXF", "Local DXF check")+" · "+dxfLabels.ok,
      tr("Mesures déclarées", "Entered measurements")+" · "+measured.map(measuredMm).join(" × ")+" mm",
      ...measurements(original,tr),
      returnMessage[returned],
      ...measurements(comparison,tr),
      ...checklist.map(([, label]) => "✓ "+label),
      tr("Essai manuel. Aucune validation BIM, réglementaire ou de conception.",
        "Manual check only. No BIM, regulatory or design approval."),
    ];
    const link = document.createElement("a");
    const url = URL.createObjectURL(new Blob(["\ufeff"+lines.join("\r\n")], {type:"text/plain;charset=utf-8"}));
    link.href = url;
    link.download = "SMK-"+software+"-"+expected.join("x")+(reference ? "-"+reference : "")+".txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  return <details className="min-w-0 rounded-lg border p-3" style={border}>
    <summary className="cursor-pointer font-medium" data-testid="archicad-test">
      {tr("Tester le DXF sur le poste", "Check the DXF on your workstation")} · {dimensions}
    </summary>
    <div className="mt-3 min-w-0 space-y-3">
      {reference && <p className="break-all text-xs" style={muted}>{tr("Variante", "Option")} · {reference}</p>}
      <p style={muted}>{tr(
        "Ce contrôle reste dans le navigateur. Aucun DXF ni résultat n’est envoyé. Il ne lance aucun logiciel.",
        "This check stays in your browser. It sends no DXF or results and does not launch any software.")}</p>
      <label className="flex flex-wrap items-center gap-2">{tr("Logiciel testé", "Application tested")}
        <select data-testid="cad-software" className="rounded-lg border p-2" style={field} value={software}
          disabled={status==="reading" || returned==="reading"} onChange={e=>{
            selectSoftware(e.target.value); resetReturn(); setReturned("pending");setWidth("");setDepth("");setVersion("");
          }}>
          <option value="Archicad">Archicad</option>
          <option value="AutoCAD">AutoCAD</option>
        </select>
        {plan.level && <span>{plan.level.label} · {plan.level.elevation_mm} mm</span>}
      </label>
      <h5 className="font-medium">{tr("1. Contrôler l’export SMK", "1. Check the SMK export")}</h5>
      <p>{tr("Téléchargez le PDF et le DXF de cette variante. Choisissez le DXF pour comparer ses contours avant import.",
        "Download this option’s PDF and DXF. Select the DXF to compare its outlines before importing.")}</p>
      <label className="inline-flex cursor-pointer rounded-lg border px-3 py-2 font-medium focus-within:ring" style={border}>
        {tr("Sélectionner le DXF", "Choose DXF")}
        <input type="file" className="sr-only" accept=".dxf" disabled={status==="reading" || returned==="reading"}
          data-testid="archicad-dxf" onChange={select}/>
      </label>
      <p data-testid="archicad-dxf-result" data-state={status} role="status"
        style={["pending","reading","ok"].includes(status) ? muted : {color:"var(--danger)"}}>{dxfLabels[status]}</p>
      <Checks report={original} tr={tr}/>
      {status==="ok" && <>
        <h5 className="font-medium">{tr("2. Mesurer dans ", "2. Measure in ")}{software}</h5>
        <p>{tr("Ouvrez le DXF dans un document vierge, en millimètres. Mesurez les faces extérieures des murs, sans reprendre les cotes écrites ou le format de présentation.",
          "Open the DXF in a blank document in millimetres. Measure the outer wall faces independently of the printed dimensions and paper size.")}</p>
        {autocad && <p>{tr("Dans l’espace objet, mesurez la largeur puis la profondeur avec la commande _DIST.",
          "In model space, measure width and depth with the _DIST command.")}</p>}
        <div className="grid min-w-0 grid-cols-1 gap-2 sm:grid-cols-3">
          {[[tr("Largeur", "Width"), width, setWidth, "width"], [tr("Profondeur", "Depth"), depth, setDepth, "depth"]]
            .map(([title,value,set,key],i) => <label key={key} className="min-w-0">{title} · mm
              <input data-testid={"archicad-"+key} className={input} style={field} value={value} inputMode="decimal"
                maxLength={15} autoComplete="off" aria-invalid={!!value && measuredMm(value)!==expected[i]}
                onChange={event => {set(event.target.value); setChecks({}); confirmReturn(false);}}/>
            </label>)}
          <label className="min-w-0">{tr("Version "+software, software+" version")}
            <input data-testid="archicad-version" className={input} style={field} value={version} inputMode="numeric"
              maxLength={autocad?4:2} autoComplete="off" placeholder={autocad ? tr("Année","Year") : tr("Deux chiffres", "Two digits")}
              aria-invalid={!!version && !validVersion} onChange={e => {if (validVersion) setChecks({}); confirmReturn(false); setVersion(e.target.value);}}/>
          </label>
        </div>
        <p data-testid="archicad-scale" data-state={scale} role="status" style={["ok","pending"].includes(scale) ? muted : {color:"var(--danger)"}}>
          {scaleLabels[scale]}</p>
        <div className="space-y-1">
          <label className="block">{tr("Comparer une copie DXF réexportée depuis ","Compare a DXF copy re-exported from ")}{software}
            <input type="file" className="block w-full min-w-0" accept=".dxf" data-testid="archicad-return"
              disabled={returned==="reading"} onChange={inspectReturn}/>
          </label>
          <p style={muted}>{tr("Facultatif. Activez SMK-SURFACES avant de réexporter en 2D et en millimètres. Gardez les calques SMK, les lignes et les polylignes. Les nombres indiquent des tracés, pas un décompte des portes ou fenêtres.",
            "Optional. Enable SMK-SURFACES before re-exporting a 2D drawing in millimetres. Keep the SMK layers, lines and polylines. Counts refer to strokes, not individual doors or windows.")}</p>
          <p style={muted}>{tr("Conservez les cotes natives sur SMK-COTES. SMK compare leurs points d’attache. Vérifiez le rendu imprimé avec le PDF.",
            "Keep native dimensions on SMK-COTES. SMK compares their extension origins. Review printed output against the PDF.")}</p>
          <p role="status" data-testid="archicad-return-result" data-state={returned}>{returnMessage[returned]}</p>
          <Checks report={comparison} tr={tr}/>
          {returned==="ok" && (comparison.labelCheck && reference && comparison.digest && original.digest ?
            <div className="space-y-1">
              <label className="block">{tr("Traducteur ou profil DXF utilisé","DXF translator or profile used")}
                <input data-testid="archicad-translator" value={translator} maxLength={80} className={input}
                  style={field} onChange={e=>{setTranslator(e.target.value); confirmReturn(false);}}/>
              </label>
              <label className="flex items-start gap-2">
                <input type="checkbox" className="mt-1" data-testid="archicad-confirm-return"
                  checked={returnedHere} disabled={!match || !validVersion || translator.trim().length<2}
                  onChange={e=>confirmReturn(e.target.checked)}/>
                {tr("J’ai ouvert l’original et réexporté ce même niveau depuis ",
                    "I opened the original and re-exported this same floor from ")}{software} {version}.
              </label>
            </div> : <p style={muted}>{tr("Référence, empreintes ou textes absents. Fiche déclarative uniquement.",
              "Missing reference, file hashes or text. Manual record only.")}</p>)}
        </div>
        {match && <>
          <h5 className="font-medium">{tr("3. Comparer au PDF", "3. Compare with the PDF")}</h5>
          {checklist.map(([key,label]) => <label className="flex items-start gap-2" key={key}>
            <input type="checkbox" className="mt-1" data-testid={"archicad-review-"+key} checked={!!checks[key]}
              onChange={e => setChecks({...checks,[key]:e.target.checked})}/>
            {label}
          </label>)}
          {!validVersion && <p style={muted}>{autocad ?
            tr("Indiquez l’année de la version AutoCAD.", "Enter the AutoCAD release year.") :
            tr("Indiquez le numéro de version Archicad.", "Enter the Archicad version number.")}</p>}
          <p data-testid="archicad-record" data-state={finished && recorded ? "compared" : "manual"}>
            {recorded && finished
              ? tr("Fiche avec retour distinct comparé et traducteur déclaré.","Record with a distinct compared return and declared translator.")
              : tr("Fiche déclarative uniquement. Aller-retour non documenté.","Manual record only. Round trip not documented.")}
          </p>
          <PrimaryBtn testId="archicad-receipt" disabled={!finished} onClick={receipt}>
            <Download size={15}/>{tr("Fiche d’essai locale", "Local check record")}
          </PrimaryBtn>
          <p style={muted}>{tr("Mesures et vérifications déclaratives. Téléchargez la fiche avant de quitter la variante.",
            "Measurements and checks are self-reported. Save the record before leaving this option.")}</p>
        </>}
      </>}
    </div>
  </details>;
}

export default function ArchicadTest({ plan, fr, floors }) {
  if (!["architecture","studio"].includes(plan?.kind) || !plan.geometry || !plan.cells?.length ||
      ![plan.width,plan.depth].every(n => Number.isFinite(n) && n>0) || plan.issues?.some(i => i.severity==="critical")) {
    return <p style={muted}>{fr ? "Tracez une esquisse contrôlée pour tester l’import DXF sur le poste." :
      "Draw a checked sketch to test the DXF import on your workstation."}</p>;
  }
  // Opening any new geometry or revision clears the prior user's assertions.
  return <>
    <Workstation key={JSON.stringify([plan.id,plan.revision?.number,plan.width,plan.depth,plan.level?.label,plan.level?.elevation_mm,plan.geometry,plan.cells.map(c=>[c.name,c.polygon]),plan.dimension_anchors || plan.dimensions])}
      plan={plan} fr={fr}/>
    {!!floors?.length && <ArchicadQuantities key={JSON.stringify(floors.map(f=>f.cad?.id))}
      floors={floors} fr={fr} activeId={plan.id}/>}
  </>;
}
