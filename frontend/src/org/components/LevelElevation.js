import { forwardRef } from "react";
import { roseArch, blindArcades } from "./roseArch";
import { projection, sectionSpaces } from "./levelVolume";

const ink="#233e42", mid="#547478", accent="#ab6337";
const metre=(mm,fr)=> (mm/1000).toFixed(mm%10?3:2).replace(".",fr?",":".");
const faces={north:["Nord","North"],south:["Sud","South"],east:["Est","East"],west:["Ouest","West"]};

function Panel({x,y,w,h,door,cut}) {
  if(cut || w<7)return <rect x={x} y={y} width={w} height={h} fill={door?accent:mid} stroke={ink} strokeWidth=".6"/>;
  const n=Math.max(1,Math.ceil(w/h*.93));
  return <g transform={`translate(${x} ${y})`}>
    <rect width={w} height={h} fill={ink}/>
    <rect x="1.8" y="1.8" width={w-3.6} height={h-3.6} fill={door?"#bd895e":"#c3dce0"}/>
    {door?<g>
      <path d={`M${w*.16} 2 V${h-2} M${w*.25} 2 V${h-2}`} stroke="#875534" strokeWidth=".6"/>
      <path d={`M${w*.80} ${h*.43} v${h*.2}`} stroke={ink} strokeWidth="1.6"/>
    </g>:<>
      <path d={`M2 2H${w-2}V6H6V${h-2}H2Z`} fill="#9dbbc4"/>
      <path d={`M${w*.42} ${h*.29} l${-w*.18} ${h*.44} M${w*.48} ${h*.32} l${-w*.1} ${h*.24}`}
        fill="none" stroke="#f8ffff" strokeWidth="1"/>
      {Array.from({length:n-1},(_,i)=><path key={i} d={`M${w*(i+1)/n} 0V${h}`} stroke={ink} strokeWidth="1.45"/>)}
      <rect x="-2" y={h} width={w+4} height="1.5" fill={mid}/>
    </>}
  </g>;
}

function KeyPlan({model,axis,offset,side,fr}) {
  const scale=Math.min(141/model.W,110/model.D);
  const x=model.W*scale, y=model.D*scale, p=offset*scale;
  const cut=side==="section";
  const arrows={
    north:`M0 -7H${x}`,south:`M0 ${y+7}H${x}`,west:`M-7 0V${y}`,east:`M${x+7} 0V${y}`,
    section:axis==="x"?`M${p} -7V${y+7}`:`M-7 ${y-p}H${x+7}`
  };
  return <g transform="translate(990 383)">
    <text fill={mid} fontSize="11" fontWeight="bold" letterSpacing="1.6">{fr?"REPÈRE DU RDC":"GROUND FLOOR KEY"}</text>
    <g transform={`translate(${(207-x)/2} ${93-y/2})`}>
      <rect width={x} height={y} fill="#fbfaf6" stroke={mid} strokeWidth="1"/>
      {model.parts.filter(b=>b.index===0 && (b.kind==="wall"||b.kind==="partition") && b.z<=1200 && b.w>=1200)
        .map((b,i)=><rect key={i} x={b.x*scale} y={y-b.v*scale} width={(b.u-b.x)*scale}
          height={(b.v-b.y)*scale} fill={mid}/>)}
      <path stroke={accent} strokeWidth="2.5" d={arrows[side]} strokeDasharray={cut?"7 2":undefined}/>
      <text x={x+19} y="-5" fontSize="11" textAnchor="middle">N</text>
      <path d={`M${x+19} 0l-4 14 4-4 4 4Z`} fill={ink}/>
    </g>
    <text x="103.5" y="180" textAnchor="middle" fill={accent} fontSize="13">
      {cut?(axis==="x"?(fr?"Vers l’est":"Looking east"):(fr?"Vers le nord":"Looking north")):
        (fr?"Façade observée":"Selected elevation")}
    </text>
  </g>;
}

function Arch({line,lines,horizon,k}) {
  const arch=roseArch(line,lines,horizon);
  if(!arch)return null;
  const {left,right,rise,cap,radius,base}=arch;
  const y=line.height+base;
  const shape=`M${-left} ${y}V${-cap}H${2*radius+right}V${y}Z`;
  return <g transform={`translate(${line.start*k} ${-(line.z+line.height)*k}) scale(${k})`} data-smk="rose">
    <path d={shape} transform="translate(48 55)" fill="#9d513f" opacity=".46"/>
    <path d={shape} fill="#f2bc9e" stroke="#925039" strokeWidth="13"/>
    <path d={`M0 ${line.height}V0a${radius} ${rise} 0 0 1 ${2*radius} 0V${line.height}Z`} fill="#99503f"/>
    <path d={`M0 0a${radius} ${rise} 0 0 1 ${2*radius} 0Z`} fill="#83412f"/>
  </g>;
}

function BlindArcade({arc,k}) {
  const {start,span,base,spring,rise,cap,pad,depth}=arc;
  const r=span/2, bottom=spring-base;
  const reveal=`M0 ${bottom}V0a${r} ${rise} 0 0 1 ${span} 0V${bottom}Z`;
  const f=depth/860;
  const shade=`M${-pad} ${bottom}H${span+pad}l${-240*f} ${340*f}H${-pad}Z`;
  // A continuous opaque back, shaded jamb and soffit. No frame or glazing.
  return <g transform={`translate(${start*k} ${-spring*k}) scale(${k})`} data-smk="blind">
    <path d={shade} fill="#87442e" opacity=".39"/>
    <rect x={-pad} y={spring-cap} width={span+2*pad} height={cap-base}
      stroke="#8c4735" strokeWidth="13" fill={depth>800?"#efb197":depth<700?"#df9679":"#e7a288"}/>
    <path d={reveal} fill="#bd6d53"/>
    {base>100&&<g transform={`translate(0 ${Math.max(120,bottom-840)})`}>
      <rect width={span} height={Math.min(720,bottom-240)} fill="#61351f"/>
      {Array.from({length:Math.ceil(span/88)},(_,i)=><rect key={i} x={i*span/Math.ceil(span/88)}
        width={span/Math.ceil(span/88)*.72} height={Math.min(720,bottom-240)} fill="#956041"/>)}
      <rect width={span} height={55} y={-55} fill="#ebcbac"/>
    </g>}
    <path d={`M0 ${bottom}V0a${r} ${rise} 0 0 1 ${span} 0V${bottom}l${-depth*.39} 0
      V${depth*.35}a${r-depth*.195} ${rise} 0 0 0 ${depth*.39-span} 0Z`}
      stroke="#954932" strokeWidth="8" fill="#90432f"/>
    <path d={`M0 ${bottom}V0a${r} ${rise} 0 0 1 ${span} 0V${bottom}`}
      stroke="#803e30" strokeWidth="12" fill="none"/>
  </g>;
}

// Only draw proposed guarding on an actual section through a stair flight.
// Exclude the intermediate landing and respect mirrored ascents.
function Guards({lines,model,k}) {
  return model.floors.map(f=>{
    const {index,stairs}=f.level;
    const steps=lines.filter(l=>l.kind==="stair"&&l.index===index&&l.cut&&l.span===stairs.going_mm)
      .sort((a,b)=>a.start-b.start);
    if(steps.length<2)return null;
    const points=steps.map(s=>[(s.start+s.span/2)*k,-(s.z+s.height)*k]);
    return <g key={index} stroke="#9e5537" strokeWidth="1.25" fill="none" strokeDasharray="4 2" data-smk="guard">
      <polyline points={points.map(([x,y])=>[x,y-1000*k].join(",")).join(" ")}/>
      {points.map(([x,y],j)=>j%3===0||j===points.length-1?<path key={j} d={`M${x} ${y}v${-1000*k}`}/>:null)}
    </g>;
  });
}

function WallFinish({width,height,k,model,side,rose}) {
  const z=-(model.top+200)*k;
  const protectedTop=-(model.crown??model.top)*k;
  const finish=rose?"#d49076":"#f1e7d9";
  const seam=rose?"#b5755e":"#d6c6b5";
  return <>
    <rect y={-height} width={width} height={height+200*k} fill={finish} stroke={ink} strokeWidth="1.25"/>
    {!rose&&model.floors.map(f=><g key={f.level.index}>
      <rect y={-f.level.elevation_mm*k} width={width} height={200*k} fill={seam}/>
      <path d={`M0 ${-f.level.elevation_mm*k}h${width}`} stroke="#825b4e" strokeWidth=".8"/>
    </g>)}
    <rect y={-140*k} width={width} height={168*k} fill="#c6ad90" stroke="#987a60" strokeWidth=".7"/>
    {Array.from({length:Math.floor(width/(900*k))},(_,j)=>
      <path key={j} d={`M${(j+1)*900*k} 0v${-140*k}`} stroke="#987a60" strokeWidth=".6"/>)}
    {model.crown>model.top&&<>
      <rect y={z} width={width} height={200*k} fill={rose?finish:seam} stroke={rose?finish:ink} strokeWidth=".75"/>
      <rect y={protectedTop} width={width} height={z-protectedTop} fill={finish} stroke={ink} strokeWidth="1.1"/>
      <path d={`M0 ${protectedTop+55*k}h${width}`} stroke="#805442" strokeWidth="1.2"/>
      {side==="west"&&model.parts.filter(p=>p.kind==="parapet"&&p.x===0&&p.z>model.top+200).map((p,i)=>
        <rect key={i} x={width-p.v*k} y={-p.z*k} width={(p.v-p.y)*k} height={(p.z-model.top-200)*k} fill={ink}/>)}
    </>}
  </>;
}

const LevelElevation=forwardRef(function LevelElevation({model,fr,axis,offset,side,rose=true},ref){
  const tr=(a,b)=>fr?a:b;
  const section=side==="section";
  const slice=axis==="x"?"A–A":"B–B";
  const title=section?tr("Coupe ","Section ")+slice:
    tr("Façade ","Elevation · ")+faces[side][fr?0:1];
  const {horizon,lines}=projection(model,side,axis,offset);
  // A3 at 100%, 3 SVG units per paper millimetre. Reserve the full
  // dimension chain and title block before selecting a common scale.
  const crown=model.crown??model.top;
  const withRoof=crown>model.top;
  const allowance=model.allowance?.[side]??Infinity;
  const raised=rose&&allowance>=380;
  const blind=raised&&!section&&side!=="south"?blindArcades(lines,horizon,crown).filter(b=>b.depth<=allowance):[];
  const denominator=[50,75,100,125,150,200,250,500].find(s=>
    Math.max(model.W,model.D)*3/s<=704 && (crown+200)*3/s<=594);
  const k=3/denominator, width=horizon*k, height=model.top*k;
  const origin=495-width/2, bottom=422+crown*k/2;
  const tags=[...model.floors.map(f=>[f.level.label,f.level.elevation_mm]),[tr("Arase","Wall top"),model.top]];
  const tint={roof:"#b6a08b",parapet:"#ce987c",wall:"#e7e1d7",partition:"#f1eee8",slab:"#d2cac1",stair:"#dcb18b"};
  const note=section?
    (axis==="x"?tr("Depuis l’ouest","From west"):tr("Depuis le sud","From south")):
    tr("Baies en façade","Façade openings");
  const hasRail=section&&lines.some(l=>l.kind==="stair"&&l.cut&&l.span===model.floors[l.index].level.stairs.going_mm);
  const relief=lines.filter(l=>l.kind==="door"||l.kind==="window").length;
  const palette=section ? [
    tr("Niveaux bruts","Rough levels"),
    tr("Dalle 200 mm","Slab 200 mm"),
    tr("Escalier ocre en coupe","Ochre treads in section"),
    hasRail?tr("Rampe proposée · 1,00 m","Proposed rail · 1.00 m"):
      withRoof&&axis==="y"&&offset>150&&offset<model.D-150?tr("Pente proposée · 1,5 %","Proposed fall · 1.5%"):tr("Palier à vérifier","Check landing"),
    tr("Finitions à confirmer","Finishes to be checked"),
    tr("Sol théorique à -0,20 m","Assumed grade -0.20 m")
  ] : [
    rose?tr("Enduit terre rose","Rose render"):tr("Enduit sable","Sand render"),
    blind.length?tr("Arcades pleines · sans baie","Blind arches · no openings"):tr("Soubassement en pierre","Stone plinth"),
    relief?tr("Châssis bronze foncé","Dark bronze joinery"):tr("Mitoyenneté à confirmer","Confirm adjoining lots"),
    relief?tr("Allège 900 · linteau 2 100 mm","Sill 900 · head 2,100 mm"):
      side==="west"&&withRoof?tr("Deux sorties EP","Two roof drains"):tr("Limite à relever","Survey boundary"),
    relief&&raised?(blind.length?
      tr("Saillies · 380 à ","Reliefs · 380 to ")+Math.max(...blind.map(a=>a.depth))+" mm":
      tr("Arc décoratif · saillie 380 mm","Applied arch · 380 mm relief")):
      relief?tr("Sans décor en saillie","No applied surround"):blind.length?
      tr("Saillie maxi · ","Max. projection · ")+Math.max(...blind.map(a=>a.depth))+" mm":tr("Mur sans baie","Blank wall"),
    tr("Sol théorique à -0,20 m","Assumed grade -0.20 m")
  ];
  const head=section?tr("COUPE   /   HYPOTHÈSES","SECTION   /   ASSUMPTIONS"):tr("FINITION PROPOSÉE","PROPOSED FINISH");
  const caption=section?tr("Structure et protections à valider","Verify structure and guards"):
    rose&&allowance<380?tr("Saillies écartées sur cette face · vérifier la limite ou le retrait","Reliefs omitted · check site limits or setback"):
    blind.length?tr("Reliefs proposés hors IFC · vérifier les retraits et la mitoyenneté","Optional reliefs outside IFC · check setbacks and side lots"):
      tr("Finitions facultatives hors IFC","Optional finishes outside IFC");
  return <svg ref={ref} xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 1260 891"
    role="img" aria-label={title} fontFamily="Arial, Helvetica, sans-serif" fill={ink} data-testid="levels-views-drawing">
    <title>{title}</title>
    <rect width="1260" height="891" fill="#ffffff"/>
    <text x="42" y="57" fontWeight="bold" fontSize="12" letterSpacing="1.25">SMK / STUDIO MADAJI KHAOULA</text>
    <text x="923" y="57" fontSize="13" fill={mid} textAnchor="end">{tr("Élévations et coupes","Elevations and sections")}</text>
    <text x="923" y="790" fontSize="12" fill={mid} textAnchor="end">{caption}</text>
    <path d="M42 77H923 M42 810H923" stroke="#aac0bb"/>
    <g transform={`translate(${origin} ${bottom})`}>
      {section?<rect y={-height} width={width} height={height+200*k} fill="#fbfaf8"/>:
        <WallFinish {...{width,height,k,model,side,rose}}/>}
      {blind.map((arc,i)=><BlindArcade key={i} arc={arc} k={k}/>)}
      {raised&&!section&&lines.map((l,i)=><Arch key={i} line={l} {...{lines,horizon,k}}/>)}
      {lines.map(({kind,start,z,height:h,span,cut},i)=>{
        const x=start*k,y=-(z+h)*k,w=span*k;
        if(kind==="door"||kind==="window")
          return <Panel key={i} x={x} y={y} w={w} h={h*k} door={kind==="door"} cut={cut}/>;
        return <rect key={i} x={x} y={y} width={w} height={h*k}
          fill={cut?(kind==="stair"?accent:ink):tint[kind]} stroke={cut?ink:"#aca393"} strokeWidth={cut?".85":".45"}/>;
      })}
      {section&&sectionSpaces(model,axis,offset).map(({x,z,name,number,span},i)=>{
        const id=String(number).padStart(2,"0");
        const full=id+"  "+name;
        const text=full.length*6.4+22<span*k?full:id;
        if(span*k<35)return null;
        const aboveDoors=(model.H-200-2100)*k>=20;
        const baseline=aboveDoors?(model.H-200+2100)*k/2:18;
        const tagWidth=text.length*6.4+10;
        return <g key={i} transform={`translate(${x*k} ${-z*k-baseline})`} data-smk="space">
          <rect x={-tagWidth/2} y="-8" width={tagWidth} height="16" fill="white" fillOpacity=".87" rx="1"/>
          <text y="3.7" fill={ink} fontWeight="bold" fontSize="10.8" textAnchor="middle">{text}</text>
        </g>;
      })}
      {!section&&lines.map(({start,span,z,tag},i)=>tag&&span*k>44?
        <g key={i} transform={`translate(${(start+span/2)*k} ${-z*k-13})`} data-smk="opening">
          <rect x="-18" y="-7" width="36" height="14" fill={ink}/>
          <text y="3.2" fill="white" fontWeight="bold" fontSize="9.4" textAnchor="middle">{tag}</text>
        </g>:null)}
      {section&&<Guards {...{lines,model,k}}/>}
      {section&&withRoof&&axis==="y"&&offset>150&&offset<model.D-150&&
        <path d={`M${150*k} ${-(model.top+200)*k}l${width-300*k} ${-(width-300*k)*.015}`}
          stroke={accent} strokeDasharray="7 2" strokeWidth="1.7" fill="none"/>}
      {withRoof&&<g transform={`translate(0 ${-crown*k})`}>
        <path d={`M-16 0 H${width+13}`} stroke={ink} strokeWidth="1.3"/>
        <text x="0" y="-10" fill={mid} fontSize="12" fontWeight="bold">
          {tr("Acrotère","Parapet")} +{metre(crown,fr)} m</text>
        <text x={width} y="-10" fill={mid} textAnchor="end" fontSize="12">
          {tr("Dalle de toiture","Roof slab")} +{metre(model.top+200,fr)} m</text>
      </g>}
      <g transform={`translate(0 ${200*k})`}>
        <path d={`M-30 0 H${width+36}`} stroke={ink} strokeWidth="1.7"/>
        {Array.from({length:Math.floor(width/9)},(_,i)=>
          <path key={i} d={`M${9*(i+1)} 0l-7 7`} stroke="#998470" strokeWidth=".7"/>)}
      </g>
      {withRoof&&<g transform={`translate(${width+57} 0)`}>
        <path d={`M-12 0H6M-42 ${-crown*k}H6M0 0V${-crown*k}M-4 4l8 -8M-4 ${-crown*k+4}l8 -8`} stroke={ink} strokeWidth=".9"/>
        <text transform={`translate(-7 ${-crown*k/2}) rotate(-90)`} fontSize="13" fontWeight="bold" textAnchor="middle">{metre(crown,fr)}</text>
      </g>}
      {tags.map(([label,z],i)=><g key={i} transform={`translate(0 ${-z*k})`}>
        <text x="-28" y="-7" fontSize="13" textAnchor="end">{label}</text>
        <text x="-28" y="11" fontSize="13" fontWeight="bold" fill={mid} textAnchor="end">+{metre(z,fr)}</text>
        <path d="M-21 -6l6 6 6-6z" fill={accent}/>
        <path d={`M-24 0H-2 M${width+3} 0H${width+42}`} stroke={mid} strokeWidth=".8"/>
        {i<tags.length-1&&<g transform={`translate(${width+26} 0)`}>
          <path d={`M0 0v${-(tags[i+1][1]-z)*k}`} stroke={mid} strokeWidth=".9"/>
          <text transform={`translate(-7 ${-(tags[i+1][1]-z)*k/2}) rotate(-90)`} fontSize="12.5"
            textAnchor="middle">{metre(tags[i+1][1]-z,fr)}</text>
        </g>}
        <path d={`M${width+22} 4l8 -8`} stroke={ink} strokeWidth="1.35"/>
      </g>)}
      <g transform={`translate(0 ${200*k+43})`}>
        <path d={`M0 -36v45 M${width} -36v45 M-8 0H${width+8}`} stroke={mid} strokeWidth=".8"/>
        <path d={`M-4 4l8 -8 M${width-4} 4l8 -8`} stroke={ink} strokeWidth="1.4"/>
        <text x={width/2} y="-7" fontSize="14" fontWeight="bold" textAnchor="middle">{metre(horizon,fr)} m</text>
      </g>
    </g>
    <g transform="translate(42 842)" fontSize="12">
      {[0,1,2,3].map(i=><rect key={i} x={i*1000*k} y="-3" width={1000*k} height={5}
        stroke={ink} strokeWidth=".7" fill={i%2?"white":ink}/>)}
      <text x={4000*k+8} y="3">4 m</text>
      <text x="354" y="3" fontWeight="bold">1/{denominator}</text>
      <text x="457" y="3">A3 · 100 %</text>
      <text x="881" y="3" textAnchor="end" fill={mid}>{tr("Altitudes relatives au RDC · mètres","Ground floor datum · metres")}</text>
    </g>
    <rect x="952" y="31" width="276" height="831" fill="#f6f5f0"/>
    <path d="M952 31H1228" stroke={mid} strokeWidth="3"/>
    <KeyPlan {...{model,axis,offset,side,fr}}/>
    <g transform="translate(990 0)">
      <text y="93" fill={mid} fontWeight="bold" fontSize="30" letterSpacing="3">SMK</text>
      <text y="142" fill={accent} fontWeight="bold" fontSize="12" letterSpacing="1.4">
        {tr("ÉTUDE DE VOLUME","MASSING STUDY")}</text>
      <text y="178" fontSize="21">{title}</text>
      <path d="M0 207H201 M0 343H201 M0 592H201 M0 787H201" stroke={mid}/>
      {[[tr("Niveaux","Storeys"),model.floors.length],
        [tr("Sous dalle","Below slab"),metre(model.H-200,fr)+" m"],
        [tr("Arase","Wall top"),"+"+metre(model.top,fr)+" m"],
        [note,section?metre(offset,fr)+" m":relief]].map(([label,value],i)=><g key={i} fontSize="13" transform={`translate(0 ${234+i*29})`}>
          <text>{label}</text><text x="201" textAnchor="end" fontWeight="bold">{value}</text>
        </g>)}
      <text y="618" fill={mid} fontWeight="bold" fontSize="11" letterSpacing="1.1">{head}</text>
      {[...palette, withRoof?tr("Toit   ·   voir T / 01","Roof   ·   see T / 01"):tr("Toiture non modélisée","Roof not modelled")].map((s,i)=>
        <text key={i} y={644+i*21} fontSize="12.5">{s}</text>)}
      <text y="827" fontSize="12" fontWeight="bold">{tr("ESQUISSE · HORS EXÉCUTION","CONCEPT · NOT FOR CONSTRUCTION")}</text>
    </g>
  </svg>;
});
export default LevelElevation;
