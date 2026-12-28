import { useState } from "react";

const border = { borderColor:"var(--org-border)" };
const muted = { color:"var(--ink-muted)" };
const field = { ...border, color:"var(--ink)", background:"var(--surface)" };

function metres(value) {
  const s = value.trim().replace(",",".");
  const n = Number(s);
  return /^\d+(?:\.\d+)?$/.test(s) && Number.isFinite(n) && n>0 && n<=1000 ? Math.round(n*1000) : null;
}

// Cross section normal to the outer face. Local study only, never a project edit.
export function section(span,height,elevation,head,plane,reveal) {
  if (!(span>0 && height>0 && head>plane)) return null;
  const rise = height-elevation-head;
  return {
    angle: Math.atan2(Math.max(rise,0),span)*180/Math.PI,
    reach: rise>0 ? Math.max(0,Math.round(span*(head-plane)/rise-reveal)) : null,
  };
}

function MaskCheck({bay,room,d,tr,m,fmt}) {
  const [height,setHeight] = useState("");
  const [distance,setDistance] = useState("");
  const result = section(metres(distance),metres(height),room.elevation_mm,d.head_mm,d.plane_mm,bay.reveal_mm);
  const display = (angle,reach)=><p className="mt-1">
    {tr("Angle au linteau","Angle at the head")} {fmt(angle,1)}° · {reach==null ?
      tr("Le masque ne dépasse pas le linteau.","The obstruction does not rise above the head.") :
      tr("Limite théorique en coupe à ","Theoretical section limit at ")+m(reach)+tr(" du nu intérieur."," from the inner face.")}
  </p>;
  if (bay.mask) return <div>
    <p>{tr("Patio · vis-à-vis à ","Patio · opposite wall at ")}{m(bay.mask.span_mm)} · {tr("arase à ","top at ")}{m(bay.mask.top_mm)}</p>
    {display(bay.mask.angle_deg,bay.mask.reach_mm)}
  </div>;
  const input = (label,v,update)=><label>{label}
    <input className="mt-1 block w-full min-w-0 rounded-lg border p-2" style={field} inputMode="decimal"
      maxLength={10} value={v} onChange={e=>update(e.target.value)}/>
  </label>;
  return <details>
    <summary className="cursor-pointer">{tr("Masque inconnu · essayer des cotes","Unknown obstruction · test dimensions")}</summary>
    <p className="mt-1" style={muted}>{tr(
      "Simulation locale sur cette baie. Mesurer depuis la face extérieure et prendre le sol du RDC comme zéro. Cotes non enregistrées.",
      "Local check for this window. Measure from its outer face with ground floor as datum. Values are not saved.")}</p>
    <div className="my-1 grid gap-2 sm:grid-cols-2">
      {input(tr("Distance au vis-à-vis (m)","Facing wall distance (m)"),distance,setDistance)}
      {input(tr("Hauteur du vis-à-vis (m)","Facing wall top (m)"),height,setHeight)}
    </div>
    <div aria-live="polite">{result ? display(result.angle,result.reach) :
      (height || distance) && tr("Renseigner deux cotes positives en mètres.","Enter two positive dimensions in metres.")}</div>
  </details>;
}

function Comparison({choices,tr}) {
  const rows = choices.filter(c=>c.climate?.diagnostics?.summary);
  if (rows.length < 2) return null;
  return <div className="space-y-1">
    {rows.map(c=>{
      const s=c.climate.diagnostics.summary;
      return <p key={c.label}><b>{c.label}</b> · {tr("Fenêtre directe","Direct window")} {s.direct_window}/{s.rooms} · {tr("Deux expositions","Two exposures")} {s.dual_total}/{s.rooms}
        {" · "}{tr("dont sans ouvrir de porte","including with doors closed")} {s.dual_direct+s.dual_open}</p>;
    })}
  </div>;
}

export default function ClimateReview({choice,choices=[],fr,tr}) {
  const d = choice?.climate?.diagnostics;
  if (!d?.rooms?.length) return null;
  const s = d.summary;
  const fmt = (v,digits)=>v.toLocaleString(fr ? "fr-FR" : "en-GB",{maximumFractionDigits:digits});
  const m = mm=>fmt(mm/1000,2)+" m";
  const side = {street:tr("Rue","Street"),court:tr("Cour","Court"),side_street:tr("Seconde rue","Side street")};
  const dir = {north:tr("nord","north"), south:tr("sud","south"), east:tr("est","east"), west:tr("ouest","west")};
  const method = {direct:tr("Deux expositions dans la pièce","Two exposures within room"),
    open:tr("Par passage libre","Via open passage"),door:tr("Porte(s) à ouvrir","Door(s) to open")};
  return <details className="rounded-lg border p-2 text-xs" style={border} data-testid="guide-airlight">
    <summary className="cursor-pointer font-medium">{tr("Lumière et aération naturelles","Daylight and natural ventilation")} · {choice.label}
      {" · "}{s.dual_total}/{s.rooms} {tr("pièces avec traversée possible","rooms with potential cross-flow")}</summary>
    <div className="mt-2 space-y-2">
      {s.wet_blind>0 && <p className="border-l-2 pl-2" style={{borderColor:"var(--org-accent)"}}>
        <b>{tr("Sanitaires sans fenêtre","Windowless bathrooms or WCs")} · {s.wet_blind}</b>. {tr(
        "Étudier avec Khaoula un déplacement ou une extraction dédiée. Vérifier le renouvellement d’air.",
        "Review relocation or dedicated extraction with Khaoula. Check air renewal.")}</p>}
      <p>{tr("Chambres, salons, bureaux, bibliothèques et cuisines. Les trajets relient deux expositions différentes sur un même niveau. Vérifier que les fenêtres sont ouvrantes.",
             "Bedrooms, living rooms, studies, libraries and kitchens. Paths connect two different exposures on one level. Confirm windows can open.")}</p>
      <Comparison {...{choices,tr}}/>
      <p>{tr("Dans la pièce","Within room")} {s.dual_direct} · {tr("Par passage libre","Via open passage")} {s.dual_open} · {tr("Par porte ouverte","Through open doors")} {s.dual_door}</p>
      {!!s.landing_bays && <p>{tr("Baies du palier sur cour","Court-facing landing windows")} · {d.landings.map(b=>b.level+" ("+m(b.width_mm)+")").join(" · ")}. {tr(
        "Vérifier l’intimité et le type d’ouvrant pour garder le passage libre.","Check privacy and sash type to keep the landing clear.")}</p>}
      <p style={muted}>{tr(
        "Les points de vue en plan testent trois positions par baie sur une grille intérieure de 7 × 7, hors mobilier. En coupe, le rayon rasant le sommet du vis-à-vis passe au linteau supposé à 2,10 m et rejoint un plan de travail à 0,80 m. Hors acrotères, volumes de toiture et masques latéraux. Aucun calcul en lux ou en débit d’air.",
        "Sightlines test three targets per window from a 7 × 7 grid, ignoring furniture. The section ray grazes the opposite wall top and a 2.10 m assumed window head before meeting a 0.80 m work plane. Parapets, roof structures and side obstructions are excluded. No lux or airflow calculation.")}</p>
      {d.rooms.map(room=><details key={[choice.label,room.level,room.cell,JSON.stringify(room.bays)].join("/")} className="border-t pt-1" style={border}>
        <summary className="cursor-pointer">{room.level} · {room.room} · {room.path ? method[room.path.kind] :
          room.bays.length ? tr("Fenêtre directe","Direct window") : tr("Sans fenêtre directe","No direct window")}</summary>
        <div className="mt-1 space-y-1 pl-2">
          {room.path && <p>{[side[room.path.start],room.room,...room.path.via,side[room.path.end]].join(" → ")}
            {room.path.doors>0 && " · "+room.path.doors+tr(" porte(s) à ouvrir. Vérifier l’intimité."," door(s) to open. Check privacy.")}</p>}
          {room.main && !room.path && <p>{tr("Aucune traversée identifiée. Chercher une seconde exposition ou une liaison sur cour.",
            "No cross-flow path found. Consider a second exposure or a link to the court.")}</p>}
          {!room.main && !room.bays.length && <p>{tr("Vérifier les possibilités d’éclairage et d’aération sur place.","Review daylight and ventilation options on site.")}</p>}
          {room.bays.length>0 && <p>{tr("Points avec vue sur une baie","Points with sight of a window")} {room.visible}/{room.samples}
            {!!room.max_ray_mm && " · "+tr("Distance maximale à la cible visible la plus proche ","Farthest distance to a nearest visible target ")+m(room.max_ray_mm)}</p>}
          {room.bays.map((bay,i)=><div key={i} className="rounded-lg border p-2" style={border}>
            <b>{side[bay.side]} · {dir[bay.orientation] || tr("orientation à préciser","orientation unknown")} · {m(bay.width_mm)}</b>
            {bay.fixed && tr(" · vitrage fixe"," · fixed glazing")}
            <MaskCheck {...{bay,room,d,tr,m,fmt}}/>
          </div>)}
        </div>
      </details>)}
    </div>
  </details>;
}
