import {useState} from "react";
import StudioDoor from "./StudioDoor";

const border={borderColor:"var(--org-border)"};
const muted={color:"var(--ink-muted)"};

export function ProfileToggle({fr,active,onChange,busy}){
  return <label className="flex items-start gap-3 rounded-xl border p-3" style={{...border,background:"var(--surface)"}}>
    <input type="checkbox" className="mt-1 h-4 w-4 shrink-0" data-testid="levels-studio" disabled={busy}
      checked={active} onChange={event=>onChange(event.target.checked?"studio":"standard")}/>
    <span className="min-w-0 space-y-1">
      <b className="block text-sm">{fr?"Studio SMK · Préférences de conception":"SMK Studio · Design preferences"}</b>
      <span className="block text-xs leading-relaxed" style={muted}>
        {fr?"Couloir de 1,20 m si possible, WC adossé, douche au fond, lits et portes ajustés au mobilier. Les baies des chambres visent 90 cm. La largeur libre est indiquée séparément."
          :"Aim for 1.20 m halls, wall-backed toilets, rear showers, beds and door swings fitted to the room. Bedrooms target a 90 cm opening. Clear widths are separate."}
      </span>
      <span className="block text-xs leading-relaxed" style={muted}>
        {fr?"Indiquez « Cuisine ouverte » ou « Cuisine fermée » dans le programme selon le choix du client."
          :"Specify “Open kitchen” or “Closed kitchen” in the brief according to the client’s choice."}
      </span>
    </span>
  </label>;
}

export default function StudioChecks({report,index,fr,...editor}){
  const [detail,show]=useState(false);
  const t=(a,b)=>fr?a:b;
  const floor=report?.floors?.[index];
  if (!floor || report.version!==95) return null;
  const badge={attention:t("À revoir","Revisit"),review:t("Relecture","Review"),checked:t("Vérifié","Checked")};
  const axis=fr?{N:"nord",S:"sud",E:"est",W:"ouest"}:{N:"north",S:"south",E:"east",W:"west"};
  return <section className="min-w-0 space-y-3 rounded-xl border p-3" style={border} data-testid="levels-studio-controls">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="text-sm font-bold">{t("Relecture SMK · Tous les niveaux","SMK review · All levels")}</h3>
      <button className="rounded-lg border px-3 py-2 text-xs font-bold" type="button" style={border}
        data-testid="studio-checks" aria-expanded={detail} onClick={()=>show(!detail)}>
        {detail?t("Réduire","Collapse"):t("Voir les 9 contrôles","Show 9 checks")}
      </button>
    </div>
    {report.checks.filter(row=>detail || row.status==="attention").map(row=>
      <div key={row.code} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-t pt-2 text-xs" style={border}>
        <strong>{row.title}</strong>
        <span style={row.status==="attention"?{color:"var(--danger)"}:muted}>{badge[row.status]}</span>
        <p className="w-full">{row.detail}</p>
      </div>)}
    <p className="text-xs" style={muted}>{t("Lumière, intimité, surfaces et lisibilité restent à valider sur le projet. Esquisse hors exécution.",
      "Check daylight, privacy, space use and legibility on the project. Concept only.")}</p>
    <div className="space-y-2 border-t pt-3 text-xs leading-relaxed" style={border} data-testid="studio-storey">
      <b>{floor.label} · {t("Couloir","Hall")} {floor.hall_mm} mm</b>
      {floor.kitchen.map((k,i)=><p key={i}>{k.name} · {k.open?t("sur le séjour","connected to living area"):t("cloisonnée","enclosed")}</p>)}
      {floor.wet.map(w=><p key={w.cell}>
        <b>{w.door_tag}</b>
        {w.wc_back!=null?" · "+t("WC dos au mur ","WC backed by wall ")+axis[w.wc_back]:
          w.wc_lateral!=null?" · "+t("Appui du WC à vérifier","Check WC support"):""}
        {w.wc_lateral===false&&" · "+t("Position latérale à revoir","Review side placement")}
        {w.shower_mm&&!w.shower_full&&" · "+t("Largeur partielle","Partial width")}
        {w.basin_first!=null?" · "+(w.basin_first?t("Vasque au premier plan","Basin in foreground"):t("Vue sur vasque à vérifier","Review basin view")):""}
        {w.shower_mm&&" · "+t("Douche ","Shower ")+w.shower_mm.join(" × ")+" mm"}
        {w.wc_front_mm!=null&&" · "+t("Devant le WC ","In front of WC ")+w.wc_front_mm+" mm"}
      </p>)}
      {floor.wet.some(w=>w.wc_lateral!=null)&&<p style={muted}>
        {t("WC · Les deux pivots vers l’intérieur sont comparés. Si le dégagement est insuffisant, étudier une porte coulissante ou une ouverture vers l’extérieur après contrôle du couloir.",
          "WC · Both inward hinge positions are compared. Where space is tight, consider sliding or outward opening after checking the hall.")}
      </p>}
      <details>
        <summary className="cursor-pointer py-1 font-semibold" data-testid="studio-schedule">{t("Carnet des portes","Door schedule")} · {floor.doors.length}</summary>
        <p className="mb-2" style={muted}>{t("Gonds vus du côté où l’on pousse. Largeurs en mm.","Hinges seen from the push side. Widths in mm.")}</p>
        <table className="w-full table-fixed text-left text-xs tabular-nums">
          <thead><tr>{[t("Porte","Door"),t("Gonds","Hinges"),t("Baie","Opening"),t("Libre","Clear")].map(x=><th key={x}>{x}</th>)}</tr></thead>
          <tbody>{floor.doors.map(d=><tr key={d.tag} className="border-t" style={border}>
            <td className="py-1">{d.tag}</td><td>{d.hinge==="left"?t("Gauche","Left"):t("Droite","Right")}</td>
            <td>{d.width_mm}</td><td>{d.clear_mm}</td></tr>)}</tbody>
        </table>
        {editor.payload&&<StudioDoor key={index} {...editor} floor={floor} fr={fr}/>}
      </details>
      {floor.measurements&&<details>
        <summary className="cursor-pointer py-2 font-semibold" data-testid="studio-spans">
          {t("Cotes et surfaces","Dimensions and areas")} · {floor.measurements.count} {t("cotes","dimensions")}
        </summary>
        <p>{t("X et Y suivent les cotes intérieures en mm. La surface vient du contour de la pièce.","X and Y follow the internal dimensions in mm. Areas use room outlines.")}</p>
        <table className="w-full table-fixed text-right text-xs tabular-nums" data-testid="studio-measures">
          <thead><tr><th className="w-2/5 text-left">{t("Pièce","Room")}</th><th>X</th><th>Y</th><th>m²</th></tr></thead>
          <tbody>{floor.measurements.rooms.map(r=><tr key={r.cell} className="border-t" style={border}>
            <td className="break-words py-2 pr-1 text-left">{r.cell} · {r.name}</td>
            <td>{r.x_mm??"–"}</td><td>{r.y_mm??"–"}</td>
            <td>{(r.area_mm2/1e6).toLocaleString(fr?"fr-FR":"en-GB",{minimumFractionDigits:2,maximumFractionDigits:2})}</td>
          </tr>)}</tbody>
        </table>
      </details>}
    </div>
  </section>;
}
