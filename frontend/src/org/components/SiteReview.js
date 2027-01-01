import {useState} from "react";
import {DraftingCompass, MapPin, Download} from "lucide-react";
import {GhostBtn} from "./kit";
import {downloadLocal} from "./studyFiles";

const border={borderColor:"var(--org-border)"};
const accent={color:"var(--org-accent)"};
const muted={color:"var(--ink-muted)"};
const fieldStyle={...border,background:"var(--surface)",color:"var(--ink)"};
const input="mt-1 block w-full min-w-0 rounded-lg border p-2 text-sm";
const directions=["north","east","south","west"];
const plot=["width","depth",...directions];
const counts=["parking","living","office","bedroom","dressing","wc"];
const labels=fr=>fr?{
  width:"Largeur est-ouest",depth:"Profondeur nord-sud",north:"Nord",south:"Sud",east:"Est",west:"Ouest",
  office:"Bureaux",living:"Salons et séjours",bedroom:"Chambres",dressing:"Dressings",wc:"WC séparés",parking:"Places souhaitées",
}:{
  width:"East–west width",depth:"North–south depth",north:"North",south:"South",east:"East",west:"West",
  office:"Offices",living:"Living rooms",bedroom:"Bedrooms",dressing:"Dressing rooms",wc:"Separate toilets",parking:"Parking spaces",
};

// Preserve decimal commas and unfinished inputs in the form. Unknown differs from an explicit zero.
export function siteFields(site={}) {
  return Object.fromEntries(Object.entries(site).map(([k,v])=>[k,plot.includes(k)?String(v/1000):v]));
}
export function sitePayload(values) {
  const site={};
  for (const [k,v] of Object.entries(values)){
    if (v==="")continue;
    if (plot.includes(k)){
      if(!/^\d{1,4}([.,]\d{1,3})?$/.test(v))return null;
      const mm=Math.round(Number(v.replace(",","."))*1000);
      if (mm>1000000||(!mm&&(k==="width"||k==="depth")))return null;
      site[k]=mm;
    } else if (counts.includes(k)){
      if(!/^\d{1,2}$/.test(v)||Number(v)>(k==="parking"?20:36))return null;
      site[k]=Number(v);
    } else site[k]=v;
  }
  return Object.keys(site).length?{site}:{};
}

export function SiteReview({fr,values,update,busy}){
  const tr=(a,b)=>fr?a:b;
  const names=labels(fr);
  const prop=k=>({disabled:busy,className:input,style:fieldStyle,"data-testid":"levels-site-"+k,
    value:values[k]??"",onChange:e=>update({...values,[k]:e.target.value})});
  const unknown=tr("À préciser","Unknown");
  const payload=sitePayload(values);
  return <details className="min-w-0 rounded-xl border p-3 text-xs" style={border}>
    <summary className="cursor-pointer text-sm font-semibold" style={accent} data-testid="levels-site">
      <MapPin className="mr-2 inline" size={16}/>{tr("Parcelle et besoins de la famille","Site and family brief")}
      {payload?.site&&" · "+Object.keys(payload.site).length}</summary>
    <div className="mt-3 space-y-3">
      <p style={muted}>{tr("Le contrôle compare ces données au programme. Un champ vide reste à confirmer. Les retraits sont des hypothèses à vérifier localement.",
        "These values are checked against the brief. Blanks remain unknown. Verify all setbacks locally.")}</p>
      <p className="font-semibold">{tr("Parcelle rectangulaire et retraits minimaux en mètres","Rectangular plot and minimum setbacks in metres")}</p>
      <div className="grid grid-cols-2 items-end gap-2 sm:grid-cols-3">
        {plot.map(k=><label key={k} className="min-w-0">{(directions.includes(k)?tr("Retrait ","Setback · "):"")+names[k]}
          <input {...prop(k)} inputMode="decimal" maxLength={8} placeholder={unknown}/></label>)}
      </div>
      <div className="grid grid-cols-2 items-end gap-2">
        <label className="min-w-0">{tr("Rue face à l’entrée","Street at entry")}
          <select {...prop("street")}><option value="">{unknown}</option>
            {directions.map(k=><option key={k} value={k}>{names[k]}</option>)}</select></label>
        <label className="min-w-0">{tr("Cuisine du RDC","Ground floor kitchen")}
          <select {...prop("kitchen")}><option value="">{unknown}</option>
            <option value="open">{tr("Ouverte","Open")}</option><option value="closed">{tr("Fermée","Closed")}</option>
          </select></label>
      </div>
      <fieldset disabled={busy} className="min-w-0">
        <legend className="font-medium">{tr("Façades mitoyennes du bâtiment","Building party walls")}</legend>
        <div className="mt-2 flex flex-wrap gap-3">
          <label><input type="checkbox" checked={Array.isArray(values.party)&&!values.party.length}
            onChange={e=>{const next={...values};if(e.target.checked)next.party=[];else delete next.party;update(next);}}/>
            {" "}{tr("Aucune","None")}</label>
          {directions.map(k=><label key={k}><input type="checkbox" data-testid={"levels-party-"+k} checked={values.party?.includes(k)||false}
            onChange={e=>{
              const next={...values,party:e.target.checked?[...(values.party||[]),k]:values.party.filter(x=>x!==k)};
              if(!next.party.length)delete next.party;
              update(next);
            }}/>{" "}{names[k]}</label>)}
        </div>
      </fieldset>
      <p className="font-semibold">{tr("Quantités souhaitées sur l’ensemble de la maison","Required quantities for the whole house")}</p>
      <div className="grid grid-cols-2 items-end gap-2 sm:grid-cols-3">
        {counts.map(k=><label className="min-w-0" key={k}>{names[k]}
          <input {...prop(k)} maxLength={2} placeholder={unknown} inputMode="numeric"/></label>)}
      </div>
      <p style={muted}>{tr("Le stationnement reste à implanter hors du plan de la maison. Seuls les dressings identifiés par leur nom sont comptés.",
        "Parking still needs a site layout. Only explicitly named dressing rooms are counted.")}</p>
      {payload===null&&<p role="alert" style={{color:"var(--danger)"}}>{tr(
        "Vérifiez les dimensions positives, les retraits de 0 à 1 000 m (3 décimales) et les quantités entières (20 places, 36 pièces maximum).",
        "Use positive dimensions, setbacks from 0 to 1,000 m (3 decimals) and whole counts (up to 20 spaces or 36 rooms).")}</p>}
      <GhostBtn disabled={busy||!Object.keys(values).length} onClick={()=>update({})}>{tr("Effacer les critères","Clear requirements")}</GhostBtn>
    </div>
  </details>;
}

const total=items=>items.reduce((a,b)=>a+b,0);
function AccessMap({plan,route,shafts,branches=[],divider,fr}){
  const i=plan.level.index, w=plan.width*1000, h=plan.depth*1000;
  const pts=points=>points.map(([x,y])=>x+","+(h-y)).join(" ");
  const size=Math.max(w,h)/33;
  return <svg viewBox={[-size,-size,w+size*2,h+size*2].join(" ")} className="block w-full rounded-lg"
    role="img" aria-label={fr?"Espaces traversés et gaines à étudier":"Rooms on route and proposed shafts"}
    style={{background:"#f6f3eb"}}>
    {plan.cells.map(c=><polygon key={c.number} points={pts(c.polygon)}
      fill={route.includes(i+"-"+c.number)?"#badbd3":(["bath","wc"].includes(c.role)?"#e5e3d3":"#fffdfa")}/>)}
    {["walls","partitions","doors","windows","stair_treads"].map(k=><g key={k}>
      {(plan.geometry[k]||[]).map((ps,j)=><polyline key={j} points={pts(ps)}
        stroke="#284b50" strokeWidth={size*.08} fill={["walls","partitions"].includes(k)?"#284b50":"none"}/>)}</g>)}
    {plan.objects.map((o,j)=><polygon key={j} points={pts(o.polygon)} fill="#294146" fillOpacity=".08"
      stroke="#688180" strokeWidth={size*.045}/>)}
    {branches.filter(b=>b.level===i).map(b=><polyline key={b.room} points={pts(b.path)}
      stroke="#a33714" strokeWidth={size*.21} strokeDasharray="130 75" fill="none"/>)}
    {divider&&<g data-testid="levels-panel-overlay">
      <rect x={divider.box[0]} y={h-divider.box[3]} width={divider.box[2]-divider.box[0]}
        height={divider.box[3]-divider.box[1]} fill="#a33714"/>
      <rect x={divider.clear[0]} y={h-divider.clear[3]} width={divider.clear[2]-divider.clear[0]}
        height={divider.clear[3]-divider.clear[1]} fill="#65c6b6" fillOpacity=".42"
        stroke="#156055" strokeWidth={size*.11} strokeDasharray="100 60"/>
    </g>}
    {plan.cells.map(c=><text x={c.label[0]} y={h-c.label[1]} dominantBaseline="central"
      fontSize={size*1.4} fontWeight="bold" textAnchor="middle" fill="#204340" key={c.number}>{c.number}</text>)}
    {shafts.map(s=><g key={s.id}>
      <rect x={s.box[0]} y={h-s.box[3]} width={s.box[2]-s.box[0]} height={s.box[3]-s.box[1]} fill="#a33714"/>
      <circle cx={(s.box[0]+s.box[2])/2} cy={h-(s.box[1]+s.box[3])/2} r={size} fill="none" stroke="#a33714" strokeWidth={size*.13}/>
    </g>)}
  </svg>;
}

export function CoordinationReview({fr,index,result,canExport}){
  const tr=(a,b)=>fr?a:b;
  const {access,services,metrics:m,floors}=result;
  const [room,choose]=useState("");
  const [panelPlan,setPanelPlan]=useState(null);
  if(!access||!services||!floors[index])return null;
  const plan=floors[index];
  const option=index===0&&services.divider;
  const showPanel=option&&panelPlan===plan;
  const rooms=plan.cells.filter(c=>c.role!=="stairs");
  const current=rooms.find(c=>String(c.number)===room)||rooms[0];
  const route=access.routes[index+"-"+current.number]||[];
  const name=(i,n)=>{
    const room=floors[i].cells.find(c=>c.number===n);
    if(room?.role==="stairs")return tr("Escalier","Stair");
    return room?.name||tr("Extérieur","Outside");
  };
  const operation={
    SINGLE_SWING_LEFT:tr("Battante gauche","Left swing"),
    SINGLE_SWING_RIGHT:tr("Battante droite","Right swing"),
    DOUBLE_DOOR_FOLDING:tr("Pliante","Folding"),
  };
  const path=route.map(node=>{
    const [i,n]=node.split("-").map(Number);
    return n?floors[i].level.label+" · "+name(i,n):tr("Extérieur","Outside");
  });
  const download=()=>downloadLocal(new Blob([JSON.stringify({floor_ids:floors.map(f=>f.id),
    units:"mm",status:"sketch_review_only",access,services,metrics:m},null,2)],{type:"application/json"}),"SMK-controle-niveaux.json");
  return <details className="min-w-0 space-y-3 rounded-xl border p-3 text-xs" style={border}>
    <summary data-testid="levels-coordination" className="cursor-pointer text-sm font-semibold" style={accent}>
      <DraftingCompass className="mr-2 inline" size={16}/>{tr("Accès, mobilier et gaines","Access, furniture and ducts")}
      {" · "}{access.reachable}/{access.spaces} {tr("espaces reliés","connected spaces")}</summary>
    {!access.ok&&<p role="alert">{access.errors.join(" · ")}</p>}
    <div className="grid items-start gap-3 md:grid-cols-2">
      <AccessMap {...{fr,plan,route}} shafts={services.shafts} branches={services.branches}
        divider={showPanel?option:null}/>
      <div className="min-w-0 space-y-2">
        {option&&<div className="rounded-lg p-2" style={{background:"var(--bg)"}}>
          <label className="flex items-center gap-2 min-h-11 cursor-pointer font-semibold">
            <input type="checkbox" className="h-5 w-5" data-testid="levels-divider" checked={showPanel}
              onChange={e=>setPanelPlan(e.target.checked?plan:null)}/>
            {tr("Simuler une cuisine semi-ouverte","Preview a semi-open kitchen")}</label>
          {showPanel&&<p className="leading-relaxed">{tr("Écran côté séjour","Living room screen")} · {option.length_mm} mm.
            {" "}{tr("Ouverture restante","Remaining span")} · {option.gap_mm} mm.
            {" "}{tr("Pointillés verts","Dashed green area")} · 900 × {option.width_mm} mm.
            {" "}{tr("Zone libre du mobilier et des battants dessinés. Option hors maquette et métrés.",
              "Zone clear of drawn furniture and swings. Option excluded from model and quantities.")}</p>}
        </div>}
        <label className="block font-medium">{tr("Trajet depuis l’entrée","Path from entrance")} · {plan.level.label}
          <select className={input} style={fieldStyle} data-testid="levels-route" value={current.number} onChange={e=>choose(e.target.value)}>
            {rooms.map(c=><option key={c.number} value={c.number}>{c.number} · {c.name}</option>)}
          </select>
        </label>
        <p data-testid="levels-route-result" className="leading-relaxed">{path.join(" → ")||tr("Aucun trajet","No route")}</p>
        <p style={muted}>{tr("En vert, les pièces traversées sur ce niveau. Cette liaison logique reste à vérifier sur place.",
          "Green shows the connected rooms on this level. Verify the physical path on site.")}</p>
        <p className="border-t pt-2" style={border}>{tr("Toute la maison","Whole house")} · {total(access.doors)} {tr("portes","doors")}
          {" · "}{total(access.windows)} {tr("fenêtres","windows")}</p>
        <p>{tr("Conflits de débattement","Swing collisions")} · {m.swing_conflicts}</p>
        {m.beds_measured>0&&<p>{tr("Espace latéral minimum aux lits","Smallest bed side space")} · {m.bed_side_mm} mm
          {m.closet_gap_mm!=null&&" · "+tr("Face au placard","At wardrobe")+" "+m.closet_gap_mm+" mm"}</p>}
      </div>
    </div>
    <details className="space-y-2 rounded-lg border p-2" style={border}>
      <summary className="cursor-pointer font-medium">{tr("Repères des baies","Opening schedule")} · {plan.level.label}</summary>
      {access.openings.filter(o=>o.level===index).map(o=><div key={o.tag}
        className="flex flex-wrap justify-between gap-1 border-t pt-1.5" style={border}>
        <span><b>{o.tag}</b> · {name(index,o.a)}</span>
        <span title={o.kind==="door"?o.operation:undefined}>{o.kind==="door"?operation[o.operation]||o.operation:tr("Fenêtre","Window")} · {o.clear_mm} mm</span></div>)}
    </details>
    <div className="space-y-2 border-t pt-3" style={border} data-testid="levels-services">
      <h4 className="font-sans text-sm font-semibold">{tr("Ventilation des salles d’eau et WC","Bathroom and WC ventilation")}</h4>
      {services.rooms.map(r=><p key={r.level+"-"+r.room}>{floors[r.level].level.label} · {r.name} — <b>{
        r.strategy==="extract"?tr("Extraction proposée","Proposed extract")+" "+r.shaft:
          r.strategy==="branch"?tr("Branche vers ","Branch to ")+r.shaft:
          r.strategy==="window"?tr("Baie à vérifier","Check window"):tr("Passage de gaine à résoudre","Resolve duct path")}</b></p>)}
      {(services.branches||[]).map(b=><p key={b.level+"-"+b.room}>
        {floors[b.level].level.label} · {name(b.level,b.room)} → {b.shaft} · {b.length_mm} mm.
        {" "}{tr("Branche en plafond à travers une cloison. Vérifier la hauteur disponible et la traversée.",
          "Proposed ceiling branch across one partition. Verify headroom and penetration.")}</p>)}
      {services.shafts.map(s=><p key={s.id} className="rounded-lg p-2" style={{background:"var(--bg)"}}>
        <b>{s.id}</b> · {tr("Carré terre cuite sur le schéma, 300 × 300 mm. Angle sud-ouest à","Terracotta square, 300 × 300 mm. Southwest corner at")}
        {" "}X {s.box[0]} / Y {s.box[1]} mm {tr("depuis l’angle sud-ouest du bâtiment.","from the building southwest corner.")}</p>)}
      {services.unresolved>0&&<p role="alert" style={{color:"var(--danger)"}}>{tr(
        "Aucune réservation libre trouvée pour certaines pièces. Revoir la distribution avant validation technique.",
        "No clear reservation found for some rooms. Review layout before technical approval.")}</p>}
      <p style={muted}>{tr("Les gaines proposées évitent cloisons, équipements, trémies et débattements dessinés. Elles restent hors des plans et métrés. L’équipe technique doit vérifier les débits, les entrées d’air, les percements de dalle, les poutres et les sorties en toiture.",
        "Proposed shafts clear drawn partitions, equipment, stairs and door swings. They are excluded from plans and takeoffs. Engineering review must check airflow, inlets, slab penetrations, beams and roof outlets.")}</p>
    </div>
    <GhostBtn disabled={!canExport} testId="levels-coordination-download" onClick={download}><Download aria-hidden="true" size={15}/>
      {tr("Contrôle privé · JSON","Private review · JSON")}</GhostBtn>
  </details>;
}
