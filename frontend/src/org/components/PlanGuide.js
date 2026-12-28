import HouseholdReview from "./HouseholdReview";
import Drawing from "./SheetDrawing";
import { StairLink } from "./StairStudy";
import FieldReview from "./FieldReview";
import { useEffect, useImperativeHandle, useRef, useState } from "react";
import { BeamEditor, beamMeasurements, BuildingExchange, canCoordinate, matchesProposal, StairComparison } from "./StairCoordination";
import { Armchair, ArrowLeft, ArrowUp, Download, Layers, Paperclip, Ruler, X } from "lucide-react";
import api from "@/org/lib/api";
import { GhostBtn, PrimaryBtn } from "./kit";
import { formatArea } from "./StudioPlan";
import ClimateReview from "./ClimateReview";
import ArchicadTest from "./ArchicadTest";
import RegulationPanel, { RegulationFindings, territoryPayload } from "./RegulationPanel";
import { downloadLocal } from "./studyFiles";

const muted = { color:"var(--ink-muted)" };
const border = { borderColor:"var(--org-border)" };
const field = { ...border, color:"var(--ink)", background:"var(--surface)" };
const accent = { borderColor:"var(--org-accent)" };
const input = "block w-full min-w-0 rounded-lg border px-3 py-2 text-sm";
const timeout = 180000;
const maxBytes = 8 * 1024 * 1024;

function Findings({ warnings, rules, tr }) {
  const status = {
    ok:tr("Pris en compte","Applied"), review:tr("À vérifier","Check"),
    unknown:tr("À préciser","Unknown"), blocked:tr("Bloquant","Blocked"),
  };
  return <>
    {!!warnings.length && <div className="space-y-1 border-l-2 pl-3" style={accent} data-testid="guide-warnings">
      <strong>{tr("Points à vérifier","Check before use")}</strong>
      <p>{warnings[0]}</p>
      {warnings.length>1 && <details>
        <summary className="cursor-pointer">{tr("Autres points","More checks")} ({warnings.length-1})</summary>
        <ul className="ml-4 list-disc">{warnings.slice(1).map((w,i)=><li key={i}>{w}</li>)}</ul>
      </details>}
    </div>}
    {!!rules.length && <details className="rounded-lg border p-3" style={border} data-testid="guide-sources">
      <summary className="cursor-pointer font-medium">
        {tr("Règles et sources","Rules and sources")} ({rules.length})
        {rules.some(r=>r.status!=="ok") && <span style={muted}> · {tr("À relire","Review needed")}</span>}
      </summary>
      <ul className="mt-2 space-y-2">
        {rules.map((r,i)=><li key={i} className="border-t pt-2" style={border}>
          <div className="flex flex-wrap justify-between gap-1">
            <span><strong>{r.label}</strong>{r.value!=null && " · "+r.value}</span>
            <span style={r.status==="blocked" ? {color:"var(--danger)"} : muted}>{status[r.status] || status.review}</span>
          </div>
          {(!!r.page || r.source) && <p className="mt-1 text-xs" style={muted}>
            {!!r.page && <strong>p. {r.page} </strong>}{r.source}
          </p>}
        </li>)}
      </ul>
    </details>}
  </>;
}

// Fetch only the requested crop from the selected PDF. The server never
// supplies a URL to follow and the crop is discarded on the next answer.
function Excerpts({ items, file, endpoint, tr, perform }) {
  const [crop,setCrop] = useState(null);
  const image = useRef(null);
  useEffect(()=>{
    if (!crop) return;
    const url = URL.createObjectURL(crop.data);
    image.current.src = url;
    return ()=>URL.revokeObjectURL(url);
  },[crop]);
  function open(item,index) {
    if (crop?.index===index) { setCrop(null); return; }
    setCrop(null);
    perform(tr("Lecture de l’extrait…","Reading the excerpt…"),async ()=>{
      const {data} = await api.post(endpoint+"excerpt",file,{
        params:{page:item.page,box:item.box.join(",")},timeout,responseType:"blob",headers:{"Content-Type":"application/pdf"},
      });
      if (!data?.size || data.type!=="image/png") throw new Error("Invalid excerpt");
      setCrop({index,data,label:item.label});
    });
  }
  return <div className="min-w-0 space-y-2">
    <p className="text-xs" style={muted}>{tr("Vérifiez la ligne dans votre PDF.",
      "Check the row in your PDF.")}</p>
    <div className="flex flex-wrap gap-2">
      {items.map((item,i)=><GhostBtn key={i} testId={"guide-excerpt-"+i} onClick={()=>open(item,i)}>
        {crop?.index===i ? tr("Masquer","Hide") : tr("Voir","View")} · {item.label} · p. {item.page}
      </GhostBtn>)}
    </div>
    {crop && <div className="overflow-x-auto rounded-lg border" style={border}>
      <img ref={image} className="mx-auto w-full max-w-[680px]" alt={crop.label} data-testid="guide-excerpt-image"/>
    </div>}
  </div>;
}

function ImpactFacts({data,comparison,filename,tr}) {
  const labels = {lot:tr("Lot","Lot"),size:tr("Terrain","Plot"),court:tr("Cour","Court"),
    side:tr("Implantation depuis la rue","Position from street"),north:tr("Nord","North"),
    frontage:tr("Façade","Frontage"),depth:tr("Profondeur","Depth")};
  const value = v=>Array.isArray(v) ? v.join(" × ")+" m" :
    v==="left" ? tr("Gauche","Left") : v==="right" ? tr("Droite","Right") : String(v);
  return <details className="rounded-lg border p-2 text-xs" style={border} data-testid="guide-impact-facts" open>
    <summary className="cursor-pointer font-medium">{tr("Plan d’impact","Lot plan")} · {filename || ""} · {data.pages} p.</summary>
    <p className="mt-1" style={muted}>{tr("Indications à relire sur le document original ; aucune mesure graphique ni validation officielle.",
      "Check detected labels on the original; no graphic measurements or official approval.")}</p>
    <dl className="mt-1 space-y-1">{Object.entries(data.fields || {}).map(([k,v])=><div key={k} className="flex flex-wrap gap-1">
      <dt>{labels[k] || k} :</dt><dd className="font-medium">{value(v)}</dd>
    </div>)}</dl>
    {!!data.evidence?.length && <ul className="mt-2">{data.evidence.map((e,i)=><li key={i}>
      {labels[e.field] || e.field} · p. {e.page} ({e.source==="ocr" ? "OCR" : tr("Texte","Text")}) : {e.excerpt}
    </li>)}</ul>}
    {comparison?.status==="conflict" && <p role="alert" style={{color:"var(--danger)"}}>{tr("Contradictions","Conflicts")} : {comparison.conflicts.map(k=>labels[k] || k).join(", ")}</p>}
    {!!comparison?.missing?.length && <p>{tr("À vérifier","Check missing")} : {comparison.missing.map(k=>labels[k] || k).join(", ")}</p>}
  </details>;
}

function QualityRow({q,tr,fr}) {
  const num = n=>n==null ? "—" : n.toLocaleString(fr ? "fr-FR" : "en-GB",{maximumFractionDigits:2});
  const merits = [q.best_privacy && tr("moins de vues","fewest sightlines"),
    q.best_light && tr("meilleur minimum de baie","highest minimum window ratio"),
    q.best_circulation && tr("part de circulation minimale","lowest circulation share")].filter(Boolean);
  return <div style={muted}>
    <p>{q.views.length} {tr("pièce(s) exposée(s)","exposed room(s)")} · {tr("Baies min.","Min. windows")} {num(q.light_min_cm_m2)} cm/m² · {tr("Paliers et escaliers","Landings and stairs")} {num(q.circulation_pct)} %</p>
    {!!merits.length && <p>{merits.join(" · ")}</p>}
  </div>;
}

function GuideMeasures({choice,choices,prior,tr,fr}) {
  const now = choice.measures;
  if (!now) return null;
  const prev = prior?.report.choices?.[prior.index]?.measures;
  const fmt = n => n == null ? "—" : n.toLocaleString(fr ? "fr-FR" : "en-GB",{minimumFractionDigits:2,maximumFractionDigits:2})+" m²";
  const better = choices.filter(c=>c.measures?.preferred).map(c=>c.label);
  const location = side => ({left:tr("gauche","left"),right:tr("droite","right"),center:tr("centrale","central")}[side] || "—");
  return <div data-testid="guide-measures" className="text-sm space-y-1 rounded-lg border p-3" style={border}>
    {prev && <div data-testid="guide-delta" className="space-y-1">
      <strong>{tr("Avant / après","Before / after")} · {prior.report.choices[prior.index].label} → {choice.label}</strong>
      <p>{tr("Salon","Living room")} {fmt(prev.salon_m2)} → {fmt(now.salon_m2)} · {tr("Chambres","Bedrooms")} {prev.rooms} → {now.rooms}</p>
      <p>{tr("Cour","Court")} {location(prev.side)} → {location(now.side)} · {now.stair===prev.stair ?
        tr("Escalier inchangé","Stair position unchanged") : tr("Escalier déplacé","Stair moved")}</p>
    </div>}
    <details>
      <summary className="cursor-pointer">{tr("Comparaison des accès","Access comparison")} · {better.join(" / ")}</summary>
      <p className="mt-1">{tr("Le choix de référence favorise une entrée protégée, le service cuisine-salon et des circulations compactes. SMK le remplace seulement si aucun indicateur ne recule.",
        "The reference favours a screened entrance, kitchen service and compact circulation. A replacement must preserve every measured criterion.")}</p>
      {choices.map(c=>c.measures && <div key={c.label} className="mt-2">
        <p><b>{c.label}</b> · {c.measures.screened ? tr("axe protégé","screened axis") : tr("axe à revoir","review entrance")} · {c.measures.service ? tr("porte cuisine-salon","kitchen-to-living door") : tr("sans porte cuisine-salon","no kitchen-to-living door")} · {fmt(c.measures.circulation_m2)}</p>
        {c.measures.quality && <QualityRow q={c.measures.quality} {...{tr,fr}}/>}
      </div>)}
      <p className="mt-2" style={muted}>{tr("Les vues sont recherchées portes ouvertes. La largeur de baie par m² des chambres et salons donne un indice en plan. L’éclairement réel et l’intimité restent à vérifier sur place.",
        "Sightlines assume open doors. Window width per m² is a plan indicator for bedrooms and living rooms. Verify actual daylight and privacy on site.")}</p>
    </details>
    {now.quality && <details data-testid="guide-quality">
      <summary className="cursor-pointer">{tr("Vues et lumière","Sightlines and light")} · {choice.label} · {now.quality.views.length} {tr("pièce(s) exposée(s)","exposed room(s)")}</summary>
      <QualityRow q={now.quality} {...{tr,fr}}/>
      {now.quality.night_offsets?.map((v,i)=><p key={i}>{v.level} · {v.room} · {tr("porte décalée de","door shifted by")} {v.shift_mm} mm {tr("pour réduire le vis-à-vis avec l’escalier","to reduce exposure to the stairs")}</p>)}
      {now.quality.views.map((v,i)=><p key={i}>{v.level} · {v.from_room} → {v.room} · {v.angle_deg}°</p>)}
      {now.quality.blind.map((v,i)=><p key={i}>{v.level} · {v.room} · {tr("baie extérieure à vérifier","check exterior window")}</p>)}
      {!!now.quality.light_weakest && <p>{tr("Baie la plus faible par m²","Lowest window width per m²")} · {now.quality.light_weakest}</p>}
      <p style={muted}>{tr("Rayons témoins portes ouvertes. La largeur des baies ne mesure pas les lux. Vérifier aussi les masques extérieurs.",
        "Sample rays with open doors. Window width does not measure lux. Check external obstructions as well.")}</p>
    </details>}

  </div>;
}

function Comparison({choices:variants,choice,original,fr,tr}) {
  const choices = original ? [original.report.choices[original.index],...variants] : variants;
  if (!choices.length || !choices.every(c=>c.floors?.length && c.floors.every(f=>f.quality))) return null;
  // On narrow screens compare the active L with its original U side by side.
  const column = (c,i) => "px-2 text-right"+(original && i && choice!==c ? " hidden sm:table-cell" : "");
  const total = (c,key)=>c.floors.every(f=>Number.isFinite(f.quality[key]))
    ? formatArea(c.floors.reduce((sum,f)=>sum+f.quality[key],0),fr)+" m²" : "—";
  const rows = [
    [tr("Escalier et paliers","Stair and landings"),c=>total(c,"circulation_m2")],
    [tr("Salles d’eau et WC","Bathrooms and WCs"),c=>total(c,"wet_room_m2")],
    [tr("Rangements","Storage"),c=>total(c,"storage_m2")],
    [tr("Pièces avec fenêtre sur cour","Rooms with court window"),c=>c.floors.every(f=>Array.isArray(f.quality.court_window_rooms)) ? c.floors.reduce((sum,f)=>sum+f.quality.court_window_rooms.length,0) : "—"],
  ];
  return <div className="overflow-x-auto rounded-lg border p-2" style={border} data-testid="guide-comparison">
    <h3 className="text-sm font-medium">{tr("Comparer les variantes","Compare options")}</h3>
    <table className="w-full text-xs mt-2">
      <thead><tr><th scope="col"></th>{choices.map((c,i)=><th scope="col" key={i} className={column(c,i)}>{original && (i===0 ? "U · " : "L · ")}{c.label}</th>)}</tr></thead>
      <tbody>{rows.map(([name,val])=><tr key={name}><th scope="row" className="py-1 text-left font-normal">{name}</th>
        {choices.map((c,i)=><td key={i} className={column(c,i)+" whitespace-nowrap"}>{val(c)}</td>)}</tr>)}</tbody>
    </table>
    <p className="mt-1 text-xs" style={muted}>{tr("Mesures du dessin, pas une note ni une validation architecturale.",
      "Measurements from the sketch, not a rating or architectural approval.")}</p>
  </div>;
}

function ResidentialSummary({ details, fr, tr }) {
  if (!details) return null;
  const d = details;
  const facts = [];
  const metres = mm=>(mm / 1000).toLocaleString(fr ? "fr-FR" : "en-GB",{maximumFractionDigits:3})+" m";
  if (Number.isFinite(d.sedari_length_mm) && d.sedari_length_mm > 0) {
    facts.push(tr("Longueur des sedaris","Sedari length")+" · "+metres(d.sedari_length_mm));
  }
  if (d.family_room === true) facts.push(tr("Salon familial séparé","Separate family room"));
  if (d.kitchen === "semi") {
    const width = Number.isFinite(d.kitchen_opening_mm) && d.kitchen_opening_mm > 0
      ? tr(" · ouverture de "," · opening ")+metres(d.kitchen_opening_mm) : "";
    facts.push(tr("Cuisine semi-ouverte","Semi-open kitchen")+width);
  } else if (d.kitchen_closed === true) {
    facts.push(d.kitchen_court_door === true
      ? tr("Cuisine fermée avec porte sur cour","Closed kitchen with a courtyard door")
      : tr("Cuisine fermée","Closed kitchen"));
  } else if (d.kitchen_closed === false) {
    facts.push(tr("Cuisine ouverte","Open kitchen"));
  }
  if (d.shop_independent_entry === true) facts.push(tr("Entrée indépendante du commerce","Separate shop entrance"));
  if (d.garage_spaces > 0 && Number.isFinite(d.garage_clear_mm)) {
    facts.push(tr("Garage au RDC","Ground-floor garage")+" · "+d.garage_spaces+
      tr(" place(s), passage du portail de "," bay(s), clear gate width ")+metres(d.garage_clear_mm));
    facts.push(tr("Entrée piétonne indépendante. Vérifier la manœuvre depuis la rue.",
      "Separate pedestrian entry. Verify the turn from the street."));
  }
  if (d.unit_count > 1 && Array.isArray(d.dwellings)) {
    const level = i=>i ? "R+"+i : tr("RDC","Ground");
    d.dwellings.forEach(u=>facts.push(tr("Logement ","Home ")+u.id+" · "+u.levels.map(level).join(" + ")+
      " · "+u.bedrooms+tr(" ch."," bed")));
  }
  if (d.guest_door) facts.push(tr("Porte directe entre entrée et salon","Direct door between entry and living room"));
  if (d.service_door) facts.push(tr("Porte directe entre cuisine et salon","Direct kitchen to living room door"));
  if (typeof d.entrance_screened === "boolean") {
    facts.push(d.entrance_screened
      ? tr("Vue masquée dans l’axe de l’entrée depuis la rue","View screened along the street entrance axis")
      : tr("Intimité à vérifier depuis la porte sur rue","Check privacy at the street entrance"));
  }
  if (!facts.length) return null;
  return <div className="space-y-1 border-l-2 pl-3" style={accent} data-testid="guide-residential">
    <h3 className="font-medium">{tr("Maison marocaine","Moroccan home")}</h3>
    <ul className="ml-4 list-disc text-xs">{facts.map(f=><li key={f}>{f}</li>)}</ul>
    <p className="text-xs" style={muted}>{tr("L’architecte doit encore vérifier les vues de biais et le vis-à-vis.",
      "The architect still needs to check oblique views and overlooking.")}</p>
  </div>;
}

function SiteReview({ choice, tr }) {
  const { ground, climate } = choice;
  return <>
    {ground?.count > 0 && <details className="rounded-lg border p-2 text-xs" style={border} data-testid="guide-links">
      <summary className="cursor-pointer font-medium">
        {tr("Accès directs au RDC","Direct ground-floor connections")+" · "+
          (ground.count === 1 ? tr("Mêmes liaisons entre les variantes","Same connections across options")
            : ground.count+tr(" distributions distinctes"," distinct layouts"))}
      </summary>
      <p className="mt-1">{ground.connections.join(" · ")}</p>
      <p className="mt-1" style={muted}>{ground.specific.length
        ? tr("Liaisons qui varient selon le plan · ","Connections that vary by plan · ")+ground.specific.join(" · ")
        : tr("Toutes ces liaisons sont communes aux variantes proposées.",
          "These connections are shared by the proposed options.")}</p>
    </details>}
    {!!climate?.lines?.length && <details className="rounded-lg border p-2 text-xs" style={border} data-testid="guide-climate">
      <summary className="cursor-pointer font-medium">{tr("Soleil, cour et règles du lot","Sun, courtyard and lot rules")}
        {climate.city && " · "+climate.city}</summary>
      <ul className="mt-2 ml-4 list-disc space-y-1">{climate.lines.map((line,i)=><li key={i}>{line}</li>)}</ul>
    </details>}
  </>;
}

function FloorSummary({ floors, fr, tr }) {
  const directions = {west:tr("ouest","west"),east:tr("est","east"),south:tr("sud","south"),north:tr("nord","north")};
  return <div className="grid gap-2 sm:grid-cols-[repeat(auto-fit,minmax(190px,1fr))]" data-testid="guide-floors">
    {floors.map((f,i)=><div key={i} className="min-w-0 rounded-lg border p-3" style={border}>
      <h4 className="mb-1 font-semibold">{f.label}</h4>
      <dl className="space-y-1 text-xs">
        {f.rooms.map((room,j)=><div key={j} className="flex justify-between gap-2">
          <dt>{room.name}</dt>
          <dd className="whitespace-nowrap tabular-nums">{room.area!=null ? formatArea(room.area,fr)+" m²" : "—"}</dd>
        </div>)}
      </dl>
      {f.section && <div className="mt-2 border-t pt-2 text-xs" style={{...border,...muted}}>
        {tr("Coupe indicative","Indicative section")} · +{formatArea(f.section.base_mm/1000,fr)} à +{formatArea(f.section.top_mm/1000,fr)} m
        {!!f.section.risers && <p>{f.section.risers} {tr("contremarches","risers")} · {formatArea(f.section.rise_mm/10,fr)} cm</p>}
        {!!f.quality?.court_window_rooms?.length && <p>{tr("Fenêtres sur cour","Court windows")} : {f.quality.court_window_rooms.join(", ")}</p>}
        {directions[f.quality?.frontage] && !!f.quality.street_window_rooms?.length && <p>
          {tr("Fenêtres sur rue","Street windows")} ({directions[f.quality.frontage]}) · {f.quality.street_window_rooms.join(", ")}
          {f.quality.frontage!=="north" && tr(" · étudier l’ombrage"," · review shading")}
        </p>}
      </div>}
    </div>)}
  </div>;
}

function sheetViews(tr) {
  return {
    presentation:{icon:Armchair, label:tr("Présentation","Presentation"),
      detail:tr("Plan meublé en couleur, sans cotes intérieures.","Furnished colour plan without internal dimensions.")},
    technique:{icon:Ruler, label:tr("Technique","Technical"),
      detail:tr("Plan sobre avec les chaînes de cotes à l’extérieur.","Line drawing with external dimension chains.")},
    classic:{icon:Layers, label:tr("Classique","Classic"),
      detail:tr("Plan coté d’origine avec les repères des pièces.","Original dimensioned drawing with room markers.")},
  };
}

function HeightCheck({value,study,fr,tr}) {
  if (!value) return null;
  const m = n=>(Number(n)/1000).toLocaleString(fr?"fr-FR":"en-GB",{minimumFractionDigits:2,maximumFractionDigits:6})+" m";
  const known=value.limit_mm!=null;
  return <div data-testid="guide-height-check" className="rounded-lg border p-3 space-y-1 text-sm" style={border}>
    <div className="flex flex-wrap gap-x-4 gap-y-1">
      <strong>{tr("Hauteur avec toiture","Overall height")} · {m(value.total_mm)}</strong>
      {known ? <>
        <span>{tr("Plafond","Limit")} · {m(value.limit_mm)}</span>
        <span className="font-medium">{tr("Marge","Margin")} · {String(value.remaining_mm).replace(".",fr?",":".")} mm</span>
      </> : <span>{tr("Plafond non vérifié. Ajoutez le cahier ou les cotes confirmées.",
                       "Limit unverified. Add specifications or confirmed measurements.")}</span>}
    </div>
    <div className="text-xs break-words" style={muted}>
      {study?.lowest && <details data-testid="guide-clearance" className="my-1">
        <summary className="cursor-pointer font-medium">{study.detail}</summary>
        <div className="mt-1">{tr("Dalle","Slab")} {study.slab_mm} mm · {tr("Finitions","Finishes")} {study.finish_mm==null ? tr("à préciser","unknown") : study.finish_mm+" mm"}
          {study.min_clear_mm!=null && " · "+tr("Objectif","Target")+" "+study.min_clear_mm+" mm"}
          {study.stair_mm!=null && " · "+tr("Escalier","Stair")+" "+study.stair_mm+" mm"}</div>
        {study.rooms.map(r=><div key={r.floor+"-"+r.number} className="flex justify-between gap-2">
          <span>{r.level} · {r.room}{r.depth_mm>study.slab_mm && tr(" sous poutre"," below beam")}</span><span>{m(r.free_mm)}</span>
        </div>)}
        <p>{tr("Hauteurs calculées selon les données saisies. Vérifier les retombées et le texte applicable.",
          "Modelled heights only. Check beams and applicable provisions.")}</p>
      </details>}
      {value.source && <span>{value.source} · </span>}
      {value.ground_rise_mm==null ? tr("RDC supposé au niveau du repère.","Ground floor assumed at datum.") :
        tr("RDC au-dessus du repère","Ground floor above datum")+" +"+value.ground_rise_mm+" mm."}
      {" "}{tr("Vérifier le relevé et les hauteurs libres. Les cotes sol à sol incluent la dalle.",
               "Check the survey and headroom. Floor heights include the slab.")}
    </div>
  </div>;
}

function SheetSelector({tr,selected,choose,busy,warning}) {
  const views=sheetViews(tr);
  return <div className="space-y-2">
    <div role="group" aria-label={tr("Style de planche","Sheet style")} data-testid="guide-sheets"
      className="grid grid-cols-3 gap-1 rounded-lg border p-1 sm:inline-flex" style={border}>
      {Object.entries(views).map(([value,{label,icon:Icon}])=>{
        const active=selected===value;
        return <button key={value} type="button" data-testid={"guide-sheet-"+value}
          aria-pressed={active} disabled={busy} onClick={()=>{if (!active) choose(value);}}
          className="flex min-w-0 flex-col items-center justify-center gap-1 rounded-md px-1 py-2 text-xs font-medium sm:flex-row sm:gap-2 sm:px-3 sm:text-sm"
          style={active ? {background:"var(--org-accent)",color:"white"} : muted}>
          <Icon size={15} aria-hidden="true"/><span>{label}</span>
        </button>;
      })}
    </div>
    <p role="status" className="text-xs" style={muted} data-testid="guide-sheet-detail">
      {warning || views[selected].detail}
    </p>
  </div>;
}

function matchesChoice(data, choice) {
  const expected = choice?.floors;
  return !!expected?.length && data?.floors?.length===expected.length && data.floors.every((f,i)=>{
    const source = expected[i];
    return f.label===source.label && typeof f.svg==="string" && /<svg[\s>]/i.test(f.svg)
      && !!source.rooms?.length && f.rooms?.length===source.rooms.length
      && source.rooms.every((r,j)=>r.name===f.rooms[j]?.name && r.area===f.rooms[j]?.area)
      && JSON.stringify(source.section || null)===JSON.stringify(f.section || null)
      && JSON.stringify(source.quality || null)===JSON.stringify(f.quality || null);
  });
}

// The signed document, answers and review token live only for this project
// and language. Selecting a PDF never uploads it without a user action.
export default function PlanGuide({path,lang,text,changeText,run,busy,guided,toggle,reset,children,openStairs,stairProposal}) {
  const fr = lang==="fr";
  const tr = (a,b)=>fr ? a : b;
  const [file,attach] = useState(null);
  const [reading,read] = useState(null);
  const [territory,setTerritory] = useState({});
  const [dirty,setDirty] = useState(false);
  const [session,setSession] = useState(0);
  const context = territoryPayload(territory);
  const [impactFile,attachImpact] = useState(null);
  const [impactReading,readImpact] = useState(null);
  const [adjustments,setAdjustments] = useState({});
  const [prior,savePrior] = useState(null);
  const [change,setChange] = useState("");
  const [awaitingReply,setAwaitingReply] = useState(false);
  const [history,remember] = useState([]);
  const [report,setReport] = useState(null);
  const [reply,write] = useState("");
  const [balanced,setBalanced] = useState(true);
  const [index,pick] = useState(0);
  const [consent,approve] = useState(false);
  const [preview,show] = useState(null);
  const [preferredSheet,preferSheet] = useState("presentation");
  // Exports follow the acknowledged preview, including a classic fallback.
  const sheet=preview?.sheet_style || "classic";
  const dual=sheet!=="classic";
  const [original,keepOriginal] = useState(null);
  const [retained,retain] = useState(false);
  const [beams,setBeams] = useState([]);
  const guidedRevision = useRef({});
  const proposalBox = useRef(null);
  const previewBox = useRef(null);
  const [floor,selectFloor] = useState(0);
  const [pending,wait] = useState("");
  const [revision,setRevision] = useState(0);
  const [error,fail] = useState("");
  const picker = useRef(null);
  const impactPicker = useRef(null);
  const current = useRef(null);
  const errorBox = useRef(null);
  const endpoint = path+"/guide/";
  const question = report?.question;
  const rules = report?.rules ?? reading?.rules ?? [];
  const warnings = [...new Set([...(report?.warnings ?? reading?.warnings ?? []),...(preview?.warnings || [])])];
  const checks = report?.regulation?.checks;
  const provisional = warnings.length>0 || rules.some(r=>r.status!=="ok") ||
    checks?.some(c=>(c.variant==null || c.variant===index) && ["missing","warning","review"].includes(c.status));
  const choices = report?.choices?.length ? report.choices : [{floors:report?.floors}];
  const choice = choices[index];
  const ready = !dirty && !checks?.some(c=>c.blocking) && (!impactFile || !!impactReading) && report?.ready===true && !!report.token && !question && !rules.some(r=>r.status==="blocked")
    && report.alternatives===choices.length && !!choice?.floors?.length;
  const canStart = !!context && (!!text.trim() || !!file) && text.length<=4000;
  const canReply = !!reply.trim() && reply.length<=500 && history.length<16;
  const checkImpact = ["impact","impact_source","survey","void","corner"].includes(question?.key)
    || report?.impact_comparison?.status==="conflict";
  const checkSource = ["kind","line"].includes(question?.key) || (!question && !ready);

  const canStudy = ready && consent && !original && canCoordinate(preview);
  function invalidate() {
    setBeams([]);
    guidedRevision.current={}; retain(false);
    show(null); selectFloor(0); approve(false); fail("");
  }
  function changeTerritory(next) {
    toggle(true); invalidate(); savePrior(null); setTerritory(next); setDirty(!!report);
  }
  function edit() {
    savePrior(null);
    setDirty(false); setTerritory(t=>({...t,confirmed:false}));
    invalidate(); remember([]); setReport(null); pick(0); write(""); setAdjustments({}); setChange("");
  }
  useEffect(()=>{
    if (!guided) {
      setTerritory({}); setDirty(false); setSession(n=>n+1);
      attach(null); read(null); attachImpact(null); readImpact(null); setAdjustments({}); setChange(""); remember([]); setReport(null); write("");
      pick(0); approve(false); show(null); selectFloor(0); fail("");
      keepOriginal(null); retain(false); setBeams([]); guidedRevision.current={}; preferSheet("presentation");
    }
  },[guided]);
  useEffect(()=>{
    if (!report) return;
    if (original) {
      proposalBox.current?.scrollIntoView?.({block:"start"});
      return;
    }
    current.current?.focus({preventScroll:true});
    current.current?.scrollIntoView?.({block:"start"});
  },[report,revision,original]);
  useEffect(()=>{
    if (preview) previewBox.current?.scrollIntoView?.({block:"start"});
  },[preview]);
  useEffect(()=>{
    if (error) errorBox.current?.scrollIntoView?.({block:"nearest"});
  },[error]);
  function chooseFile(next) {
    if (!next) return;
    if (!/\.pdf$/i.test(next.name) || !next.size || next.size>maxBytes) {
      fail(tr("Choisissez un PDF non vide de 8 Mio maximum.","Choose a non-empty PDF up to 8 MiB."));
      return;
    }
    toggle(true); edit(); read(null); attach(next);
  }
  function chooseImpact(next) {
    if (!next) return;
    if (!/\.(pdf|png|jpe?g)$/i.test(next.name) || !next.size || next.size>maxBytes) {
      fail(tr("Choisissez un PDF, PNG ou JPEG non vide de 8 Mio maximum.",
        "Choose a non-empty PDF, PNG or JPEG up to 8 MiB.")); return;
    }
    toggle(true); savePrior(null); attachImpact(next); readImpact(null); invalidate();
    if (report) review(history.filter(a=>!["impact","impact_source","survey","void","corner","section","rooms","use","reception","kitchen","privacy"].includes(a.key)),
      balanced,"",next,null);
  }
  function perform(message,task,keepSketch=false) {
    run(async ()=>{
      fail(""); wait(message);
      try { await task(); }
      catch (error) {
        if (error.response?.status===409 && !keepSketch && !original) { edit(); read(null); readImpact(null); }
        let data = error.response?.data;
        if (data instanceof Blob && data.size<=65536) {
          try { data = JSON.parse(await data.text()); } catch { data = null; }
        }
        fail(typeof data?.detail==="string" ? data.detail :
          tr("Impossible de terminer. Votre saisie est conservée. Réessayez.",
            "Could not finish. Your input is still here. Try again."));
      } finally { wait(""); }
    });
  }
  function payload(turns=history,mode=balanced,doc=reading,im=impactReading) {
    return {...context,text,lang,balanced:mode,...(original ? original.request : {}),document:doc?.document ?? null,answers:turns.map(({key,value})=>({key,value})),
      ...(im?.impact ? {impact:im.impact} : {}), ...(Object.keys(adjustments).length ? {adjustments} : {})};
  }
  function review(turns=[],mode=balanced,restore="",plan=impactFile,im=impactReading) {
    if (!canStart || busy) return;
    toggle(true);
    perform(tr("Analyse de la demande…","Reading the brief…"),async ()=>{
      let doc = reading;
      if (file && !doc) {
        wait(tr("Lecture du PDF sur le serveur du studio…","Reading the PDF on the studio server…"));
        const result = await api.post(endpoint+"document",file,{timeout,headers:{"Content-Type":"application/pdf"}});
        if (!result.data?.document) throw new Error("Missing document");
        doc = result.data; read(doc);
        wait(tr("Vérification du programme…","Checking your brief…"));
      }
      if (plan && !im) {
        wait(tr("Lecture du plan d’impact…","Reading the lot plan…"));
        const type = /\.pdf$/i.test(plan.name) ? "application/pdf" : /\.png$/i.test(plan.name) ? "image/png" : "image/jpeg";
        const result = await api.post(endpoint+"impact",plan,{timeout,headers:{"Content-Type":type}});
        if (!result.data?.impact) throw new Error("Missing lot plan");
        im = result.data; readImpact(im);
      }
      const {data} = await api.post(endpoint+"review",payload(turns,mode,doc,im),{timeout});
      invalidate(); setDirty(false); setBalanced(mode); pick(0); remember(turns); write(restore); setReport(data); setAwaitingReply(false);
      setRevision(n=>n+1);
    });
  }
  function answer(value,label) {
    const message = String(value).trim();
    if (!question || !message || message.length>500 || history.length>=16) return;
    review([...history,{key:question.key,value:message,prompt:question.prompt,label}]);
  }
  function revise() {
    if (!change.trim() || change.length>500 || busy) return;
    invalidate();
    perform(tr("Révision de la demande…","Revising your brief…"),async ()=>{
      const {data} = await api.post(endpoint+"revise",{...payload(),...(ready && index > 0 ? {index} : {}),change:change.trim()},{timeout});
      if (!data?.report || !Array.isArray(data.answers) || !data.adjustments) throw new Error("Invalid revision");
      if (ready) savePrior({history,adjustments,report,index});
      remember(data.answers.map(a=>history.find(h=>h.key===a.key && h.value===a.value) || a));
      const sameQuestion = !!question && question.key===data.report.question?.key;
      setAwaitingReply(sameQuestion);
      setAdjustments(data.adjustments); setReport(data.report); pick(0); setChange("");
      if (!sameQuestion || question.prompt!==data.report.question.prompt) write("");
      setRevision(n=>n+1);
    });
  }
  function undoRevision() {
    if (!prior || busy) return;
    invalidate(); setChange(""); write(""); setAwaitingReply(false);
    remember(prior.history); setAdjustments(prior.adjustments); pick(prior.index);
    setReport(prior.report); savePrior(null); setRevision(n=>n+1);
  }
  function changeMode(next) {
    if (next===balanced) return;
    savePrior(null);
    invalidate();
    if (report && !dirty) review(history,next,reply);
    else setBalanced(next);
  }
  function studyL() {
    if (!canStudy || busy) return;
    const measurements=beamMeasurements(beams);
    if (!measurements) {
      fail(tr("Vérifiez les cotes des poutres avant de lancer le calcul en L.",
        "Check the beam dimensions before studying the L stair."));
      return;
    }
    const request={stair_kind:"l",...(measurements.length ? {beams:measurements} : {})};
    perform(tr("Étude de l’escalier en L sur tous les niveaux…","Studying an L stair on all floors…"),async ()=>{
      const {data}=await api.post(endpoint+"review",{...payload(),...request},{timeout});
      if (!matchesProposal(data,preview.floors)) {
        const reason=[data?.question?.prompt,...(data?.regulation?.checks || []).filter(c=>c.blocking).map(c=>c.detail),
          ...(data?.warnings || [])].filter(Boolean);
        fail([tr("Le plan en U est conservé.","The U plan is unchanged."),
          ...new Set(reason.length ? reason : [tr("Aucun L vérifiable pour ce programme.","No verifiable L for this brief.")])].join(" "));
        return;
      }
      if (data.choices.some(c=>c.coordination.beams_checked!==(measurements.length>0))) {
        fail(tr("Le contrôle des poutres ne correspond pas à votre relevé. Le U est conservé.",
          "The beam check does not match your survey. The U is unchanged."));
        return;
      }
      keepOriginal({report,preview,index,floor,beams,request,preferredSheet});
      invalidate();
      setReport(data);
      pick(Math.max(0,data.choices.findIndex(c=>c.label===choice.label)));
    },true);
  }
  // Returning from the independent P20 worksheet must never reuse stale
  // measurements or target a sketch that has since been replaced.
  useImperativeHandle(stairProposal,()=>revision=>{
    if (revision!==guidedRevision.current || !canStudy) {
      fail(tr("La demande a changé. Reprenez l’escalier depuis la nouvelle esquisse.",
        "The brief has changed. Use the stair action on the new sketch."));
      return;
    }
    studyL();
  });
  function restoreU() {
    if (!original || busy) return;
    invalidate();
    setReport(original.report); pick(original.index); show(original.preview); preferSheet(original.preferredSheet);
    selectFloor(original.floor); setBeams(original.beams); approve(true); keepOriginal(null);
  }
  function approval(style=sheet) {
    return {...payload(),token:report.token,confirmed:true,index,...(style==="classic" ? {} : {sheet_style:style})};
  }
  function bundleApproval() {
    const bundle=approval(dual ? "presentation" : "classic");
    return preview?.building_svg ? {...bundle,building_views:true} : bundle;
  }
  function draw(style=preferredSheet) {
    if (!ready || !consent || busy) return;
    perform(tr("Préparation de l’esquisse…","Preparing your sketch…"),async ()=>{
      const {data} = await api.post(endpoint+"preview",approval(style),{timeout});
      const actual=data?.sheet_style ?? "classic";
      if (!matchesChoice(data,choice) || (original && data.floors.some(f=>f.stairs?.kind!=="l")) ||
          (actual!==style && actual!=="classic") ||
          (preview && data.floors.some((f,i)=>f.cad?.id!==preview.floors[i].cad?.id ||
            JSON.stringify(f.stairs ?? null)!==JSON.stringify(preview.floors[i].stairs ?? null)))) {
        invalidate();
        fail(tr("L’aperçu diffère du programme confirmé. Vérifiez la demande avant de poursuivre.",
          "The preview differs from the confirmed brief. Please review it before proceeding."));
        return;
      }
      preferSheet(style);
      show({...data,sheet_style:actual,sheet_warning:data.sheet_warning || (style!==actual ?
        tr("La présentation demandée est indisponible pour cette étude. La planche classique sera exportée.",
           "This study cannot use the requested style. Exports will use the classic sheet.") : "")});
      if (!preview) selectFloor(0);
    });
  }
  function download(format) {
    if (!ready || !consent || !preview?.floors?.[floor] || busy || (original && !retained)) return;
    perform(tr("Préparation du fichier…","Preparing the file…"),async ()=>{
      const {data} = await api.post(endpoint+"export/"+format,{...approval(),floor},{timeout,responseType:"blob"});
      const label = preview.floors[floor].label.replace(/[^a-z0-9+-]+/gi,"-");
      downloadLocal(data,(original ? "SMK-L-V":"SMK-V")+(index+1)+"-"+label+(dual ? "-"+sheet : "")+"."+format);
    });
  }

  return <section data-testid="plan-guide" className="min-w-0 space-y-3 break-words">
    <input hidden type="file" ref={impactPicker} data-testid="guide-impact-file"
      accept="application/pdf,image/png,image/jpeg,.pdf,.png,.jpeg,.jpg"
      onChange={e=>{chooseImpact(e.target.files?.[0]);e.target.value="";}}/>
    {!report ? <>
      <label className="block space-y-2">
        <span className="font-medium">{tr("Décrivez votre projet en une phrase","Describe your project in one sentence")}</span>
        <textarea className={input} style={field} maxLength={4000} rows={3} data-testid="design-text"
          placeholder={tr("Je voudrais un logement R+2 sur un terrain de 8 × 10 m avec une cour au fond à gauche.",
            "I need a three-storey home on an 8 × 10 m lot with a courtyard at the back left.")}
          value={text} onChange={e=>{changeText(e.target.value);fail("");}}/>
      </label>
      {text.length>4000 && <p role="alert">{tr("Limitez le texte à 4 000 caractères.","Please stay within 4,000 characters.")}</p>}
      <p className="text-xs" style={muted}>{tr(
        "SMK vous pose les questions manquantes une par une. Vous pouvez aussi commencer par un cahier des charges en PDF.",
        "SMK asks for missing details one at a time. You can also start with a PDF brief.")}</p>
      <input hidden type="file" ref={picker} data-testid="guide-file" accept="application/pdf,.pdf"
        onChange={e=>{chooseFile(e.target.files?.[0]);e.target.value="";}}/>
      {file && <div className="flex min-w-0 items-center gap-2 rounded-lg border px-3 py-1" style={border}>
        <Paperclip size={15} className="shrink-0"/>
        <span className="min-w-0 flex-1">{file.name}</span>
        <button className="p-2" type="button" data-testid="guide-remove" aria-label={tr("Retirer le PDF","Remove PDF")}
          onClick={()=>toggle(false)}><X size={16}/></button>
      </div>}
      {impactFile && <div className="flex min-w-0 items-center gap-2 rounded-lg border px-3 py-1" style={border}>
        <Paperclip size={15} className="shrink-0"/>
        <span className="min-w-0 flex-1">{tr("Plan d’impact","Lot plan")} · {impactFile.name}</span>
        <button className="p-2" type="button" aria-label={tr("Retirer le plan","Remove lot plan")}
          onClick={()=>{attachImpact(null);readImpact(null);}}><X size={16}/></button>
      </div>}
      <div className="flex flex-wrap items-center gap-2">
        <PrimaryBtn testId="guide-start" disabled={!canStart || busy} onClick={()=>review()}>
          <ArrowUp size={16}/>{tr("Démarrer le dialogue","Start a conversation")}
        </PrimaryBtn>
        {!text.trim() && !file && !impactFile && <GhostBtn testId="guide-moroccan-example" onClick={()=>{
          changeText(tr("Maison marocaine R+2 sur terrain 8 x 10 m, cour 3 x 4 m au fond à droite, 3 chambres.",
            "Moroccan R+2 house on an 8 x 10 m site, courtyard 3 x 4 m at the rear right, 3 bedrooms."));
          toggle(true); fail("");
        }}>{tr("Maison marocaine R+2","Moroccan R+2 home")}</GhostBtn>}
        {!text.trim() && !file && !impactFile && <>
          <GhostBtn testId="guide-parking-example" onClick={()=>{
            changeText(tr("Maison marocaine R+2 à Marrakech, terrain 9 × 11 m, façade sur rue orientée ouest, cour 3 × 4 m au fond à droite, garage double, salon marocain, cuisine fermée et 2 chambres.",
              "Moroccan R+2 house in Marrakech, site 9 × 11 m, street frontage facing west, courtyard 3 × 4 m rear right, double garage, Moroccan salon, closed kitchen and 2 bedrooms."));
            toggle(true); fail("");
          }}>{tr("Maison avec garage","Home with garage")}</GhostBtn>
          <GhostBtn testId="guide-units-example" onClick={()=>{
            changeText(tr("Maison marocaine R+2, terrain 12 × 12 m, cour 3 × 4 m au fond à gauche, commerce au RDC et un appartement indépendant par étage au-dessus, 2 chambres au total, séjour moderne, cuisine ouverte.",
              "Moroccan R+2 house, site 12 × 12 m, courtyard 3 × 4 m rear left, shop on the ground floor and one independent apartment per floor above, 2 bedrooms total, modern living room and open kitchen."));
            toggle(true); fail("");
          }}>{tr("Commerce et logements","Shop and apartments")}</GhostBtn>
        </>}
        <GhostBtn testId="guide-attach" onClick={()=>picker.current?.click()}>
          <Paperclip size={15}/>{file ? tr("Changer de PDF","Replace PDF") : tr("Joindre un PDF","Attach PDF")}
        </GhostBtn>
        <GhostBtn testId="guide-impact-attach" onClick={()=>impactPicker.current?.click()}>
          <Paperclip size={15}/>{impactFile ? tr("Changer le plan d’impact","Replace lot plan") : tr("Joindre le plan d’impact","Attach lot plan")}
        </GhostBtn>
        {!guided && children}
      </div>
      <p className="text-xs" style={muted}>{tr(
        "PDF de 8 Mio maximum. Lecture sur le serveur du studio au démarrage du dialogue, sans IA externe.",
        "PDF up to 8 MiB. Read on the studio server when you start the conversation. No external AI.")}</p>
    </> : <>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1 space-y-1">
          <h3 className="font-semibold">{tr("Votre demande","Your brief")}</h3>
          {text && <p className="max-h-28 overflow-y-auto whitespace-pre-wrap">{text}</p>}
          {reading && <p className="text-xs" style={muted} data-testid="guide-document">
            {file.name} · {reading.pages} p. · {reading.lots} {tr("lots repérés","lots identified")}
          </p>}
          {impactReading && <ImpactFacts data={impactReading} comparison={report.impact_comparison}
            filename={impactFile?.name} tr={tr}/>}
        </div>
        {!original && <GhostBtn testId="guide-edit" onClick={edit}>{tr("Modifier la demande","Edit brief")}</GhostBtn>}
      </div>
      {!!history.length && <details>
        <summary className="cursor-pointer text-xs" style={muted}>{tr("Vos réponses","Your replies")} ({history.length})</summary>
        <ol className="mt-2 space-y-2">{history.map((turn,i)=><li key={i}>
          <p style={muted}>{turn.prompt}</p><p className="font-medium">{turn.label || turn.value}</p>
        </li>)}</ol>
      </details>}
      {!dirty && <>
      {!!report.summary?.length && <div className="space-y-1">
        <h3 className="font-semibold">{tr("Ce que SMK a compris","What SMK understood")}</h3>
        <ul>{report.summary.map((s,i)=><li key={i}>{s}</li>)}</ul>
      </div>}
      <div ref={current} tabIndex={-1} className="scroll-mt-24 space-y-3 outline-none" aria-live="polite">
        {file && checkSource && !!report.excerpts?.length && <Excerpts key={revision} items={report.excerpts}
          {...{file,endpoint,tr,perform}}/>}
        {checkImpact && <GhostBtn testId="guide-impact-attach" onClick={()=>impactPicker.current?.click()}>
          <Paperclip size={15}/>{impactFile ? tr("Changer le plan d’impact","Replace lot plan") : tr("Joindre le plan d’impact","Attach lot plan")}
        </GhostBtn>}
        {question && <div className="space-y-2 border-l-2 pl-3" style={accent}>
          {awaitingReply && <p role="status" className="text-sm" data-testid="guide-awaiting-reply">
            {tr("Modification prise en compte. Répondez à la question ci-dessous pour continuer.",
              "Change applied. Answer the question below to continue.")}
          </p>}
          <h3 className="font-semibold" data-testid="guide-question">{question.prompt}</h3>
          {question.hint && <p className="text-xs" style={muted}>{question.hint}</p>}
          {history.length>=16 ? <p role="alert">{tr("Limite de 16 réponses atteinte. Modifiez la demande.",
            "You reached the 16-reply limit. Edit your brief.")}</p> : <>
            {!!question.options?.length && <div className="flex flex-wrap gap-2">
              {question.options.map((o,i)=><GhostBtn key={i} testId={"guide-option-"+i} onClick={()=>answer(o.value,o.label)}>
                {o.label}
              </GhostBtn>)}
            </div>}
            <div className="flex flex-wrap items-end gap-2">
              <textarea data-testid="guide-reply" className={input+" flex-1 basis-52"} style={field} rows={2} maxLength={500}
                placeholder={tr("Votre réponse…","Your reply…")} aria-label={tr("Votre réponse","Your reply")}
                value={reply} onChange={e=>write(e.target.value)} onKeyDown={e=>{
                  if (e.key==="Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); answer(reply); }
                }}/>
              <PrimaryBtn testId="guide-send" disabled={busy || !canReply} onClick={()=>answer(reply)}>
                <ArrowUp size={15}/>{tr("Répondre","Reply")}
              </PrimaryBtn>
            </div>
          </>}
        </div>}
        {!question && !ready && <p className="font-medium" data-testid="guide-blocked">
          {tr("Esquisse indisponible. Vérifiez les points signalés ou reprenez le programme manuellement.",
            "Sketch unavailable. Review the issues below or continue manually.")}
        </p>}
        {!ready && <RegulationFindings checks={checks} tr={tr}/>}
        <Findings warnings={!question && !ready ? [...warnings].reverse() : warnings} {...{rules,tr}}/>
      </div>
      {!original && <div className="space-y-2 rounded-lg border p-3" style={border}>
        <label htmlFor="guide-change" className="text-sm font-medium">{tr("Affiner la demande","Refine your brief")}</label>
        <div className="flex flex-wrap items-end gap-2">
          <textarea id="guide-change" data-testid="guide-change" className={input+" flex-1 basis-52"} style={field} rows={2} maxLength={500}
            placeholder={tr("Je veux deux chambres et une cour de 3 × 4 m au fond à droite.","2 bedrooms and courtyard 3 × 4 m rear right.")}
            value={change} onChange={e=>setChange(e.target.value)} onKeyDown={e=>{
              if (e.key==="Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); revise(); }
            }}/>
          <PrimaryBtn testId="guide-revise" disabled={busy || !change.trim()} onClick={revise}>
            <ArrowUp size={15}/>{tr("Appliquer","Apply")}
          </PrimaryBtn>
        </div>
        <p className="text-xs" style={muted}>{tr(
          "R+2 ou R+3. Modifiez le terrain, la cour, la façade, les chambres, le salon, la cuisine ou le garage. Après sélection, essayez « Agrandis le salon de 2 m² et garde l’escalier ». Vérifiez chaque hypothèse.",
          "R+2 or R+3. Change the plot, courtyard, frontage, bedrooms, living room, kitchen or garage. After selecting an option try “Increase the living room by 2 m² and keep the stairs”. Review all assumptions.")}</p>
        {prior && <GhostBtn testId="guide-undo" disabled={busy} onClick={undoRevision}>
          {tr("Revenir à la variante précédente","Restore previous option")}
        </GhostBtn>}
      </div>}
      </>}
    </>}
    <div hidden={!!original}>
    <RegulationPanel key={session} endpoint={endpoint} tr={tr} draft={territory} change={changeTerritory}
      dirty={dirty} valid={!!context} apply={()=>review(history,balanced,reply)}/>
    <label className="flex flex-wrap items-center gap-2 text-xs" style={muted}>
      {tr("Mode de recherche","Search mode")}
      <select data-testid="guide-mode" className="rounded-lg border px-2 py-1.5 text-sm" style={field}
        value={balanced ? "balanced" : "standard"} onChange={e=>changeMode(e.target.value==="balanced")}>
        <option value="balanced">{tr("Équilibré","Balanced")}</option>
        <option value="standard">Standard</option>
      </select>
    </label>
    </div>
    {original && <div ref={proposalBox} className="space-y-2 scroll-mt-24 border-l-2 pl-3" style={accent}>
      <h3 className="font-semibold">
        {retained ? tr("L retenu pour cette étude","L retained for this study") : tr("Proposition en L","Proposed L stair")}
        {" · "}{balanced ? tr("Équilibré","Balanced") : "Standard"}
      </h3>
      <p className="text-xs">{tr(
        "Ce calcul reste dans l’étude en cours. Revenez au U pour modifier la demande, les règles ou le mode de recherche.",
        "This calculation stays in the current study. Return to the U to change the brief, rules or search mode.")}</p>
      <GhostBtn testId="guide-restore-u" onClick={restoreU}><ArrowLeft size={14}/>
        {retained ? tr("Revenir au U initial","Restore the original U") : tr("Annuler et retrouver le U","Cancel and return to U")}
      </GhostBtn>
    </div>}
    {ready && <>
      {choices.length>1 && <div className="flex flex-wrap gap-2">
        {choices.map((c,i)=><button type="button" key={i} data-testid={"guide-choice-"+i}
          aria-pressed={i===index} className="rounded-lg border px-3 py-2 font-medium"
          style={i===index ? {...accent,color:"var(--org-accent)"} : border}
          onClick={()=>{if (i!==index){invalidate();pick(i);}}}>
          {c.label || tr("Variante ","Variant ")+(i+1)}
        </button>)}
      </div>}
      {original && <StairComparison {...{original,choice,tr,fr}}/>}
      <HeightCheck study={choice.clearance} value={choice.height_check} fr={fr} tr={tr}/>
      <HouseholdReview {...{choice,choices,fr,tr}}/>
      <GuideMeasures {...{choice,choices,tr,fr}} prior={original ? null : prior}/>
      <Comparison {...{original,choice,choices,fr,tr}}/>
      <ResidentialSummary details={choice.residential} fr={fr} tr={tr}/>
      <SiteReview choice={choice} tr={tr}/>
      <ClimateReview {...{choice,choices,tr,fr}}/>
      <FloorSummary floors={choice.floors} fr={fr} tr={tr}/>
      <RegulationFindings checks={checks} index={index} label={choice.label} tr={tr}/>
      <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" data-testid="guide-confirm" checked={consent}
          onChange={e=>{invalidate();approve(e.target.checked);}}/>
        <span>{provisional ? tr("J’ai lu les réserves et j’accepte ces hypothèses pour une esquisse provisoire.",
          "I reviewed the outstanding items and accept these assumptions for a provisional sketch.") :
          tr("Je confirme ce programme et ses hypothèses pour l’esquisse.",
            "I confirm this brief and its assumptions for the sketch.")}</span>
      </label>
      {!preview ? <PrimaryBtn testId="guide-draw" disabled={!consent || busy} onClick={()=>draw()}>
        {tr("Tracer l’esquisse 2D","Draw 2D sketch")}
      </PrimaryBtn> : <div ref={previewBox} data-testid="guide-preview" className="scroll-mt-24 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <strong>{tr("Esquisse à valider par l’architecte","Sketch for architect review")}</strong>
          <select className="rounded-lg border p-2" style={field} data-testid="guide-floor" value={floor}
            aria-label={tr("Niveau affiché","Displayed floor")} onChange={e=>selectFloor(Number(e.target.value))}>
            {preview.floors.map((f,i)=><option key={i} value={i}>{f.label}</option>)}
          </select>
        </div>
        <SheetSelector selected={sheet} choose={draw} warning={preview.sheet_warning} {...{tr,busy}}/>
        <Drawing key={sheet+"-"+floor} tr={tr} svg={preview.floors[floor].svg}
          label={sheetViews(tr)[sheet].label+" · "+preview.floors[floor].label}/>
        {canStudy && <BeamEditor levels={preview.floors} rows={beams} update={setBeams} {...{fr,tr}}/>}
        {!original && <div className="flex flex-wrap gap-2">
          {canStudy && <PrimaryBtn testId="guide-study-l" disabled={busy || !beamMeasurements(beams)} onClick={studyL}>
            {tr("Étudier un escalier en L","Study an L stair")}
          </PrimaryBtn>}
          <StairLink {...{fr,balanced}} openStairs={canStudy && openStairs ?
            source=>openStairs({...source,guidedRevision:guidedRevision.current}) : openStairs}
            floor={preview.floors[floor]}/>
        </div>}
        {original && preview.building_svg && <details className="rounded-lg border p-2" style={border} data-testid="guide-elevation">
          <summary className="cursor-pointer font-medium">{tr("Façade sur rue et coupe du bâtiment","Street elevation and building section")}</summary>
          <p className="text-xs mb-2" style={muted}>{tr("Vues indicatives incluses dans le dossier ZIP. Vérifier les niveaux de rue, les baies, la toiture et les protections.",
            "Indicative views included in the ZIP. Review street levels, openings, roof and guards.")}</p>
          <Drawing svg={preview.building_svg} tr={tr} zoomId="guide-elevation-zoom" label={tr("Façade et coupe","Elevation and section")}/>
        </details>}
        {typeof preview.section_svg==="string" && /<svg[\s>]/i.test(preview.section_svg) && <details className="rounded-lg border p-2" style={border}
          data-testid="guide-section">
          <summary className="cursor-pointer font-medium">{original ? tr("Coupe développée de l’escalier","Unfolded stair section") :
            tr("Coupe altimétrique indicative","Indicative level diagram")}</summary>
          <p className="text-xs mb-2" style={muted}>{tr("Niveaux théoriques ; vérifier les hauteurs libres et les éléments constructifs.",
            "Nominal levels only; check headroom and construction.")}</p>
          <Drawing svg={preview.section_svg} tr={tr} zoomId="guide-section-zoom" label={original ?
            tr("Coupe de l’escalier en L","L stair section") : tr("Niveaux indicatifs","Indicative levels")}/>
        </details>}
        {original && <div className="space-y-2">
          {retained ? <p role="status" data-testid="guide-l-retained">
            {tr("Escalier en L retenu pour les exports de cette étude.","L stair retained for this study’s exports.")}
          </p> : <p>{tr("Vérifiez les paliers, les trémies et les accès à chaque niveau avant de retenir ce L.",
            "Review each floor’s landings, openings and access before keeping this L.")}</p>}
          <div className="flex flex-wrap gap-2">
            {!retained && <PrimaryBtn testId="guide-retain-l" disabled={busy} onClick={()=>retain(true)}>
              {tr("Retenir le L pour cette étude","Keep the L for this study")}
            </PrimaryBtn>}
            <GhostBtn testId="guide-cancel-l" onClick={restoreU}>
              {tr("Revenir au plan en U","Return to the U plan")}
            </GhostBtn>
          </div>
        </div>}
        {(!original || retained) && <>
        {original && <BuildingExchange key={dual?"dual":"classic"} {...{endpoint,perform,busy,fr,tr,dual}}
          approval={bundleApproval} levels={preview.floors}/>}
        <div className="flex flex-wrap items-center gap-2">
          <span>{tr("Exporter","Export")} · {preview.floors[floor].label} · {sheetViews(tr)[sheet].label}</span>
          {["pdf","dxf"].map(format=><GhostBtn key={format} testId={"guide-"+format} onClick={()=>download(format)}>
            <Download size={15}/>{format.toUpperCase()}</GhostBtn>)}
        </div>
        {preview.floors[floor].cad && <ArchicadTest floors={preview.floors} key={index+"-"+floor+"-"+sheet} plan={preview.floors[floor].cad} fr={fr}/>}
        </>}
      </div>}
    </>}
    <FieldReview tr={tr} balanced={balanced} index={index} drawn={!!preview && ready}
      blocked={!!report && !ready && !question && !dirty}/>
    {pending && <p role="status" style={muted}>{pending}</p>}
    {error && <p ref={errorBox} role="alert" data-testid="guide-error" style={{color:"var(--danger)"}}>{error}</p>}
    {guided && !original && <div className="flex flex-wrap items-center gap-2 border-t pt-3" style={border}>
      {!dirty && !!history.length && <GhostBtn testId="guide-back" onClick={()=>{
        const previous = history[history.length-1];
        review(history.slice(0,-1),balanced,previous.label ? "" : previous.value);
      }}><ArrowLeft size={14}/>{tr("Réponse précédente","Previous answer")}</GhostBtn>}
      <GhostBtn testId="guide-manual" onClick={()=>toggle(false)}>
        {tr("Reprendre le texte en mode manuel","Use brief in manual mode")}
      </GhostBtn>
      <GhostBtn testId="guide-reset" onClick={()=>{
        if (window.confirm(tr("Effacer la demande, ses réponses et le brouillon en cours ?",
          "Clear the brief, replies and current draft?"))) {toggle(false);reset();}
      }}>{tr("Nouvelle demande","New brief")}</GhostBtn>
    </div>}
  </section>;
}
