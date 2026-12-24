import { useRef, useState } from "react";
import { GhostBtn } from "./kit";
import { downloadLocal } from "./studyFiles";

const border = {borderColor:"var(--org-border)"};
const precision = value=>Math.round(value*10)/10;

// Vertical clearance on the developed walking line. The input offsets are
// vertical distances to the actual soffit, never assumed structural depths.
export function sectionData(floors, index, values) {
  const stair=floors[index].level.stairs;
  const {floor_height_mm:H,going_mm:g,run_mm:run,landing_mm:landing,risers:n}=stair;
  const top=index===floors.length-2;
  const length=2*run+landing;
  const h=H/n;
  const valid=k=>/^\d{1,5}$/.test(String(values[k])) && +values[k]>0;
  const required=["target","slab",...(top?["ceiling"]:["flight","landing"])];
  const complete=required.every(valid) && +values.slab<H &&
    (top || (+values.flight<H && +values.landing<H));
  const steps=[];
  const add=(x,end,z,kind,number)=>{
    // When flights are stacked, compare like-for-like treads and landing.
    // At the top the only overhead surface is the entered flat ceiling.
    const overhead=top?H+(+values.ceiling || 0):z+H-Number(values[kind]||0);
    const ceiling=kind==="slab"?H-Number(values.slab||0):overhead;
    steps.push({x,end,z,kind,number,ceiling:complete?ceiling:null,clear:complete?Math.round((ceiling-z)*1e6)/1e6:null});
  };
  add(-750,0,0,"slab",0);
  for (let i=1;i<n/2;i++) add((i-1)*g,i*g,i*h,"flight",i);
  add(run,run+landing,H/2,"landing",n/2);
  for (let i=n/2+1;i<n;i++) add(run+landing+(i-n/2-1)*g,run+landing+(i-n/2)*g,i*h,"flight",i);
  if (!top) {
    // Upper exit is the next floor's entry below a slab.
    add(length,length+750,H,"slab",n);
    if (complete) Object.assign(steps[n],{ceiling:2*H-Number(values.slab),clear:H-Number(values.slab)});
  } else add(length,length+750,H,"ceiling",n);
  const low=complete?steps.reduce((a,b)=>a.clear<=b.clear?a:b):null;
  return {steps,length,H,h,g,n,run,landing,low,complete,pass:complete&&low.clear>=Number(values.target)};
}

export default function StairSection({floors,fr,values,change}) {
  const [index,select]=useState(0);
  const ref=useRef(null);
  const tr=(a,b)=>fr?a:b;
  const count=floors.length-1;
  const {steps,length,H,h,g,n,run,landing,low,complete,pass}=sectionData(floors,index,values);
  const maxZ=Math.max(H+400,...steps.map(s=>s.ceiling||0));
  const label=floors[index].level.label+" → "+floors[index+1].level.label;
  const top=-maxZ-1100;
  const dim=(x,y,x2,y2,text,color="#451119")=><g stroke={color} strokeWidth={15}>
    <line x1={x} y1={y} x2={x2} y2={y2}/>
    {[[x,y],[x2,y2]].map(([a,b],i)=><path key={i} d={"M"+(a-55)+" "+(b+55)+"l110 -110"}/>)}
    <text transform={"translate("+((x+x2)/2)+" "+((y+y2)/2)+") rotate("+(x===x2?-90:0)+")"}
      textAnchor="middle" stroke="#fcfaf7" strokeWidth={45} paintOrder="stroke" fill={color} y={-75}>{text}</text>
  </g>;
  return <details className="min-w-0 space-y-3 rounded-lg border p-3" style={border} data-testid="stair-check">
    <summary className="cursor-pointer font-medium">{tr("Coupe cotée et échappée","Stair section and headroom")} · {complete ?
      (pass?tr("objectif atteint","target met"):tr("insuffisante","insufficient")) : tr("à renseigner","input needed")}</summary>
    <p className="text-xs">{tr("Coupe développée des deux volées. Saisissez les distances verticales réelles en mm. La trémie est ouverte sur toute la volée. Hors poutres, équipements et plafonds inclinés. Les hypothèses de cette coupe ne changent pas l’IFC.",
      "Unfolded flights. Enter actual vertical distances in mm. Full opening over the flight. Beams, services and sloping ceilings excluded. Section assumptions do not change the IFC.")}</p>
    <div className="grid gap-2 text-xs sm:grid-cols-2">
      {[
        ["target",tr("Échappée libre souhaitée","Target headroom")],
        ["slab",tr("Plancher fini → sous-face au départ","Floor to soffit at departure")],
        ...(count===2?[
          ["flight",tr("Nez de marche → sous-face de la volée","Nosing to flight soffit")],
          ["landing",tr("Palier intermédiaire → sous-face","Midlanding surface to soffit")],
        ]:[]),
        ["ceiling",tr("Hauteur libre au dernier étage","Clear height on top floor")],
      ].map(([key,name])=><label key={key}>{name} (mm)
        <input inputMode="numeric" value={values[key]||""} className="mt-1 w-full rounded-lg border bg-transparent p-2"
          data-testid={"stair-"+key} maxLength={5} style={border} onChange={e=>{if(/^\d{0,5}$/.test(e.target.value))change({...values,[key]:e.target.value});}}/>
      </label>)}
    </div>
    <div className="flex flex-wrap gap-2">
      {floors.slice(0,-1).map((p,i)=><button type="button" onClick={()=>select(i)} key={i} aria-pressed={i===index}
        className="rounded-lg border px-2 py-1" data-testid={"stair-route-"+i} style={i===index?{borderColor:"var(--org-accent)",color:"var(--org-accent)"}:border}>
        {p.level.label} → {floors[i+1].level.label}</button>)}
    </div>
    <p role="status" data-testid="stair-result" style={{color:complete&&!pass?"var(--danger)":"var(--ink)"}}>
      {complete ? label+" · "+tr("Échappée minimale ","Minimum headroom ")+precision(low.clear)+" mm · "+
        (low.number===0?tr("départ","start"):low.number===n?tr("arrivée","exit"):low.number===n/2?tr("palier","landing"):tr("marche ","step ")+low.number)
        +" · "+(pass?tr("objectif atteint pour ce trajet","target met on this route"):tr("manque ","shortfall ")+(values.target-precision(low.clear))+" mm") :
        tr("Échappée non vérifiée. Compléter les cotes de ce trajet. Les épaisseurs doivent être inférieures à la hauteur d’étage.",
          "Headroom unchecked. Complete all dimensions for this route. Thicknesses must be less than floor height.")}
    </p>
    <div className="overflow-x-auto">
      <svg ref={ref} xmlns="http://www.w3.org/2000/svg" className="mx-auto w-full min-w-[24rem] max-w-[40rem]"
        viewBox={[-1680,top,length+3070,1200-top].join(" ")} fontSize={174} fontFamily="Arial,sans-serif" fill="#451119" role="img" aria-label={label}>
        <rect x="-1680" y={top} width={length+3070} height={1200-top} fill="#fcfaf7"/>
        <text x="-1350" y={top+320} fontSize={220}>{label} · SMK · {tr("Coupe développée","Unfolded stair")} · mm</text>
        <text x="-1350" y={top+650}>{n} × {precision(h)} · {tr("Giron","Going")} {g} · {complete?
          tr("Objectif ","Target ")+values.target+" mm":tr("Échappée non vérifiée","Headroom unchecked")}</text>
        {steps.map((s,i)=><g key={i}>
          <path d={"M"+s.x+" "+(-(steps[i-1]?.z||0))+"V"+(-s.z)+"H"+s.end} stroke="#3b3130" strokeWidth={38} fill="none"/>
          {complete && <line x1={s.x} y1={-s.ceiling} x2={s.end} y2={-s.ceiling} stroke={s.clear<+values.target?"#a72d28":"#417a70"} strokeWidth={42}/>}
        </g>)}
        {dim(-1170,0,-1170,-H,H)}
        {dim(0,410,run,410,run)}{dim(run,410,run+landing,410,landing)}{dim(run+landing,410,length,410,run)}
        {low && dim((low.x+low.end)/2,-low.z,(low.x+low.end)/2,-low.ceiling,precision(low.clear),pass?"#226862":"#a72d28")}
        <text x="-1350" y={940}>{tr("Croquis hors exécution · sans poutres ni retombées · cotes en mm","Sketch only · beams and drops excluded · dimensions in mm")}</text>
      </svg>
    </div>
    <GhostBtn testId="stair-svg" onClick={()=>downloadLocal(new Blob([new XMLSerializer().serializeToString(ref.current)],{type:"image/svg+xml"}),"SMK-COUPE-"+index+".svg")}>
      {tr("Télécharger la coupe","Download section")} · SVG</GhostBtn>
  </details>;
}
