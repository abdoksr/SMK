import {useRef, useState} from "react";
import { SlidersHorizontal, Move, Check } from "lucide-react";
import api from "@/org/lib/api";
import {GhostBtn,PrimaryBtn} from "./kit";
import {approvedReport} from "./studyFiles";
import {Issues} from "./ArchitectureStudy";

const border={borderColor:"var(--org-border)"};
const muted={color:"var(--ink-muted)"};
const accent={color:"var(--org-accent)"};
const number=(n,fr,digits=2)=>Number.isFinite(n)?n.toFixed(digits).replace(".",fr?",":"."):"—";
const labels=fr=>fr?{standard:"Standard",balanced:"Équilibré",compact:"Compact",studio:"Studio SMK"}:
  {standard:"Standard",balanced:"Balanced",compact:"Compact",studio:"SMK Studio"};

export function LayoutOptions({fr,choices,selected,choose,busy}) {
  const tr=(a,b)=>fr?a:b;
  return <section className="space-y-2" data-testid="levels-comparison">
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
      {Object.entries(labels(fr)).filter(([key])=>key in choices).map(([mode,title])=>{
        const m=choices[mode], diff=m&&choices.standard?m.rooms_m2-choices.standard.rooms_m2:null;
        const chosen=mode===selected;
        return <button key={mode} type="button" disabled={!m||busy} data-testid={"levels-use-"+mode}
          aria-pressed={chosen} onClick={()=>choose(mode)}
          className="min-w-0 space-y-2 rounded-xl border p-3 text-left text-xs disabled:opacity-70"
          style={chosen?{borderColor:"var(--org-accent)",background:"var(--surface)"}:border}>
          <span className="flex items-center justify-between gap-1 text-sm font-semibold" style={accent}>
            {title}{chosen&&<Check size={16} aria-hidden="true"/>}</span>
          {m?<><span className="block"><span className="text-xl tabular-nums">{number(m.rooms_m2,fr)} m²</span>
            <span className="block" style={muted}>{tr("Pièces hors dégagements","Rooms excluding halls")}
              {mode!=="standard"&&diff!==null?" ("+(diff>0?"+":"")+number(diff,fr)+" m²)":""}</span></span>
            {[ [tr("Dégagements","Halls"),number(m.corridor_m2,fr)+" m²"],
               [tr("Palier","Landing"),m.landing_mm+" mm"],
               [tr("Écart maximal","Max. deviation"),number(m.max_error_pct,fr)+" %"],
               [tr("Portes en vis-à-vis²","Opposite doors²"),m.opposed_mm+" mm"],
               [tr("Distance moyenne¹","Mean offset¹"),number(m.mean_path_m,fr,3)+" m"],
               ...(m.guest_offset_m!=null?[[tr("Entrée–séjour¹","Entry–living¹"),number(m.guest_offset_m,fr,3)+" m"]]:[]),
               ...(m.bed_side_mm!=null?[[tr("Côté de lit min.","Min. bed side"),m.bed_side_mm+" mm"]]:[]),
               ...(m.closet_gap_mm!=null?[[tr("Lit–placard min.","Min. bed–wardrobe"),m.closet_gap_mm+" mm"]]:[]),
               ...(m.swing_conflicts!=null?[[tr("Conflits de portes","Swing conflicts"),m.swing_conflicts]]:[]) ].map(([label,value])=>
                <span key={label} className="flex flex-wrap justify-between gap-1 border-t pt-1.5" style={border}>
                  <span>{label}</span><b className="tabular-nums">{value}</b></span>)}</>:
            <span className="block">{tr("Aucune solution vérifiable","No verified option")}</span>}
        </button>;
      })}
    </div>
    <p className="text-xs leading-relaxed" style={muted}>{tr(
      "Le mode équilibré réduit les trajets et recentre les lits lorsque la géométrie le permet. Les distances aux lits mesurent les espaces entre mobilier et parois sur les grands côtés. L’écart maximal porte sur les surfaces demandées. ¹ Distance horizontale le long du dégagement, de l’accès aux portes. Le trajet réel peut varier. ² Largeur cumulée des ouvertures qui se font face de part et d’autre du dégagement.",
      "Balanced mode aims to shorten trips and centre beds where possible. Bed gaps are measured along the long sides between furniture and walls. Maximum deviation refers to target areas. ¹ Horizontal distance along the corridor from its access to each door. Actual walking distances vary. ² Total overlap of door openings on opposite sides of the hall.")}</p>
  </section>;
}

export function changeMoves(moves,index,id,delta) {
  const same=m=>m.index===index&&m.id===id;
  const offset_mm=(moves.find(same)?.offset_mm||0)+delta;
  const next=moves.filter(m=>!same(m));
  if (offset_mm) next.push({index,id,offset_mm});
  return next.sort((a,b)=>a.index-b.index||(a.id<b.id?-1:a.id>b.id?1:0));
}

function Sketch({floor,handles,item,choose,delta,move,busy,fr}) {
  const drag=useRef(null);
  const w=floor.width*1000,h=floor.depth*1000,unit=Math.max(w,h)/36;
  const xy=(x,y)=>x+","+(h-y);
  const g=floor.geometry;
  function follow(e) {
    const start=drag.current;
    if (!start||start.pointer!==e.pointerId||busy) return;
    const ctm=e.currentTarget.getScreenCTM();
    if(!ctm) return;
    const dist=item.axis==="x"?(e.clientX-start.x)/ctm.a:(start.y-e.clientY)/ctm.d;
    move(start.offset+Math.round(dist/5)*5);
  }
  return <svg viewBox={[-2*unit,-2*unit,w+4*unit,h+4*unit].join(" ")}
    data-testid="levels-move-map" className="mx-auto block max-h-80 w-full rounded-lg"
    style={{background:"#f4f3ef"}} aria-label={fr?"Plan des éléments modifiables":"Editable elements"}
    onPointerMove={follow} onLostPointerCapture={()=>{drag.current=null;}}>
    {(floor.cells||[]).map(c=><polygon key={c.number} fill={c.role==="corridor"?"#dce8e7":"#fffdfa"}
      points={c.polygon.map(a=>xy(...a)).join(" ")}/>)}
    {["walls","partitions","doors","windows","stair_treads"].map(k=><g key={k}>
      {(g[k]||[]).map((p,i)=><polyline key={i} points={p.map(a=>xy(...a)).join(" ")}
        stroke="#40585d" strokeWidth={unit*.06} fill={["walls","partitions"].includes(k)?"#40585d":"none"}/>)}</g>)}
    {handles.map((v,i)=>({v,i})).sort((a,b)=>Number(a.v===item)-Number(b.v===item)).map(({v,i})=>{
      const active=v===item, x=v.x_mm+(active&&v.axis==="x"?delta:0), y=v.y_mm+(active&&v.axis==="y"?delta:0);
      return <g key={v.id} transform={"translate("+xy(x,y)+")"} style={{cursor:active?"grab":"pointer",touchAction:"none"}}
        onPointerDown={e=>{
          if(busy||!e.isPrimary)return;
          if (!active)choose(v.id);
          e.currentTarget.ownerSVGElement.setPointerCapture(e.pointerId);
          drag.current={pointer:e.pointerId,x:e.clientX,y:e.clientY,offset:active?delta:0};
        }}>
        <title>{v.label}</title><circle r={1.6*unit} fill="transparent"/>
        <circle r={unit*(active?1.13:.85)} stroke="#fff" strokeWidth={unit*.12} fill={active?"#9e4b26":"#365b62"}/>
        <text y={unit*.33} textAnchor="middle" fill="#fff" fontSize={unit} fontWeight="bold">{i+1}</text>
      </g>;
    })}
  </svg>;
}

export function LevelEditor({index,result,moves,payload,path,fr,run,busy,apply}) {
  const tr=(a,b)=>fr?a:b;
  const floor=result.floors[index], handles=floor.workspace?.handles||[];
  const [id,setId]=useState(null), [amount,setAmount]=useState("0"), [candidate,set]=useState(null);
  const item=handles.find(v=>v.id===id)||handles[0];
  if (!item) return null;
  const previous=moves.find(m=>m.id===item.id&&m.index===index)?.offset_mm||0;
  const min=Math.max(-1000-previous,item.min_mm),max=Math.min(1000-previous,item.max_mm);
  const delta=Number(amount);
  const valid=amount!==""&&Number.isInteger(delta)&&delta>=min&&delta<=max;
  const draft=changeMoves(moves,index,item.id,delta);
  function update(value){setAmount(String(value));set(null);}
  function move(value){update(Math.min(max,Math.max(min,value)));}
  function choose(key){setId(key);update(0);}
  function review(changes) {
    const next={...payload,moves:changes};
    set(null);
    run(async()=>{
      const {data}=await api.post(path+"/levels/review",next);
      set({data,next});
    });
  }
  const changes=candidate?.data?.floors?.flatMap((f,i)=>f.cells.flatMap(c=>{
    const ref=result.floors[i].cells.find(before=>before.number===c.number);
    return ref&&ref.area!==c.area?[[f.label+" · "+c.name,number(ref.area,fr)+" → "+number(c.area,fr)+" m²"]]:[];
  }))||[];
  return <details className="rounded-xl border p-3" style={border}>
    <summary className="cursor-pointer text-sm font-semibold" data-testid="levels-edit" style={accent}>
      <SlidersHorizontal size={16} className="mr-2 inline"/>{tr("Modifier le plan","Edit plan")} · {floor.level.label}
      {!!moves.length&&" · "+moves.length+"/12"}</summary>
    <div className="mt-3 grid items-center gap-3 md:grid-cols-2">
      <Sketch {...{floor,handles,item,choose,move,busy,fr}} delta={valid?delta:0}/>
      <div className="min-w-0 space-y-3 text-sm">
        <p style={muted} className="text-xs">{tr("Faites glisser un repère ou saisissez un déplacement. Le plan affiché reste inchangé jusqu’à validation.",
          "Drag a marker or type a shift. The approved drawing stays unchanged until you confirm.")}</p>
        <label className="block">{tr("Élément","Element")}
          <select data-testid="levels-move-id" value={item.id} disabled={busy} onChange={e=>choose(e.target.value)}
            className="mt-1 block w-full min-w-0 rounded-lg border p-2" style={{...border,background:"var(--surface)"}}>
            {handles.map((v,i)=><option value={v.id} key={v.id}>{i+1} · {v.label}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap items-center justify-between gap-1">
          <label htmlFor="smk-offset"><Move size={15} className="mr-1 inline"/>{tr("Déplacement","Shift")} (mm)</label>
          <input id="smk-offset" data-testid="levels-move-amount" className="w-24 rounded border p-2 text-right" style={border}
            type="number" step={1} min={min} max={max} value={amount} disabled={busy} onChange={e=>update(e.target.value)}/>
        </div>
        <input aria-label={tr("Décalage en mm","Offset in mm")} type="range" min={min} max={max} step="1"
          className="block w-full" style={{accentColor:"var(--org-accent)"}} disabled={busy} value={valid?delta:0} onChange={e=>update(e.target.value)}/>
        <div className="flex justify-between gap-1 text-xs" style={muted}>
          <span>{item.axis==="x"?tr("Ouest","West"):tr("Sud","South")} {min} mm</span>
          <span>{item.axis==="x"?tr("Est","East"):tr("Nord","North")} +{max} mm</span>
        </div>
        {(!valid||draft.length>12)&&<p role="alert">{tr("Respectez la plage entière indiquée et la limite de 12 éléments.",
          "Stay within the integer range shown and the 12-element limit.")}</p>}
        <div className="flex flex-wrap gap-2">
          <PrimaryBtn testId="levels-move-review" disabled={busy||!valid||!delta||draft.length>12} onClick={()=>review(draft)}>
            {tr("Vérifier le déplacement","Check shift")}</PrimaryBtn>
          {moves.length>0&&<GhostBtn testId="levels-reset" disabled={busy} onClick={()=>review([])}>
            {tr("Revenir à la variante initiale","Restore initial option")}</GhostBtn>}
        </div>
      </div>
    </div>
    {candidate&&<div className="mt-3 space-y-2 text-sm" role="status" data-testid="levels-change-result">
      <Issues items={candidate.data.issues} fr={fr}/>
      {approvedReport(candidate.data)&&<>
        <p>{candidate.next.moves.length?item.label+" · "+(delta>0?"+":"")+delta+" mm":tr("Retour à la variante initiale.","Restore original layout.")}
          {" · "}{tr("Nouvelle version vérifiée. Les versions enregistrées sont conservées.","Revision checked. The saved original is kept.")}</p>
        {changes.map(([label,change],i)=><div className="flex flex-wrap justify-between gap-1" key={i}><span>{label}</span><b>{change}</b></div>)}
        {!changes.length&&<p>{tr("Surfaces inchangées.","Areas unchanged.")}</p>}
        <PrimaryBtn testId="levels-move-apply" disabled={busy} onClick={()=>apply(candidate.next,candidate.data)}>
          {tr("Valider et retracer les niveaux","Approve and redraw floors")}</PrimaryBtn>
      </>}
      <GhostBtn disabled={busy} onClick={()=>update("0")}>{tr("Annuler","Cancel")}</GhostBtn>
    </div>}
  </details>;
}
