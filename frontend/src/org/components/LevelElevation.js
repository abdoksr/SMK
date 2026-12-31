import { forwardRef } from "react";
import { projection } from "./levelVolume";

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

const LevelElevation=forwardRef(function LevelElevation({model,fr,axis,offset,side},ref){
  const tr=(a,b)=>fr?a:b;
  const section=side==="section";
  const slice=axis==="x"?"A–A":"B–B";
  const title=section?tr("Coupe ","Section ")+slice:
    tr("Façade ","Elevation · ")+faces[side][fr?0:1];
  const {horizon,lines}=projection(model,side,axis,offset);
  // A3 at 100%, 3 SVG units per paper millimetre. Reserve the full
  // dimension chain and title block before selecting a common scale.
  const denominator=[50,75,100,125,150,200,250,500].find(s=>
    Math.max(model.W,model.D)*3/s<=704 && (model.top+200)*3/s<=540);
  const k=3/denominator, width=horizon*k, height=model.top*k;
  const origin=500-width/2, bottom=430+height/2;
  const tags=[...model.floors.map(f=>[f.level.label,f.level.elevation_mm]),[tr("Arase","Wall top"),model.top]];
  const tint={wall:"#e7e1d7",partition:"#f1eee8",slab:"#d2cac1",stair:"#dcb18b"};
  const note=section?
    (axis==="x"?tr("Depuis l’ouest","From west"):tr("Depuis le sud","From south")):
    tr("Baies en façade","Façade openings");
  const relief=lines.filter(l=>l.kind==="door"||l.kind==="window").length;
  return <svg ref={ref} xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 1260 891"
    role="img" aria-label={title} fontFamily="Arial, Helvetica, sans-serif" fill={ink} data-testid="levels-views-drawing">
    <title>{title}</title>
    <rect width="1260" height="891" fill="#ffffff"/>
    <text x="42" y="57" fontWeight="bold" fontSize="12" letterSpacing="1.25">SMK / STUDIO MADAJI KHAOULA</text>
    <text x="923" y="57" fontSize="13" fill={mid} textAnchor="end">{tr("Élévations et coupes","Elevations and sections")}</text>
    <path d="M42 77H923 M42 810H923" stroke="#aac0bb"/>
    <g transform={`translate(${origin} ${bottom})`}>
      <rect y={-height} width={width} height={height+200*k} fill={section?"#fbfaf8":"#efe8da"}/>
      {!section&&model.floors.map(f=><g key={f.level.index}>
        <rect y={-f.level.elevation_mm*k} width={width} height={200*k} fill="#ddd5c8"/>
        <path d={`M0 ${-f.level.elevation_mm*k}h${width}`} stroke="#a39785" strokeWidth=".8"/>
      </g>)}
      {!section&&<rect y={-height} width={width} height={height+200*k} fill="none" stroke={ink} strokeWidth="1.25"/>}
      {lines.map(({kind,start,z,height:h,span,cut},i)=>{
        const x=start*k,y=-(z+h)*k,w=span*k;
        if(kind==="door"||kind==="window")
          return <Panel key={i} x={x} y={y} w={w} h={h*k} door={kind==="door"} cut={cut}/>;
        return <rect key={i} x={x} y={y} width={w} height={h*k}
          fill={cut?(kind==="stair"?accent:ink):tint[kind]} stroke={cut?ink:"#aca393"} strokeWidth={cut?".85":".45"}/>;
      })}
      <path d={`M-13 ${200*k} H${width+13}`} stroke={ink} strokeWidth="1.6"/>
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
        [tr("Arase","Wall top"),"+"+metre(model.top,fr)+" m"],
        [note,section?metre(offset,fr)+" m":relief]].map(([label,value],i)=><g key={i} fontSize="13" transform={`translate(0 ${244+i*34})`}>
          <text>{label}</text><text x="201" textAnchor="end" fontWeight="bold">{value}</text>
        </g>)}
      <text y="629" fill={mid} fontWeight="bold" fontSize="11" letterSpacing="1.2">{tr("HYPOTHÈSES","ASSUMPTIONS")}</text>
      {[tr("Dalle · 200 mm","Slab · 200 mm"),tr("Porte · 2 100 mm","Door · 2,100 mm"),
        tr("Allège · 900 mm","Sill · 900 mm"),tr("Fenêtre · 1 200 mm","Window · 1,200 mm"),
        tr("Toiture non modélisée","Roof not modelled")].map((s,i)=><text key={i} y={657+i*23} fontSize="13">{s}</text>)}
      <text y="827" fontSize="12" fontWeight="bold">{tr("ESQUISSE · HORS EXÉCUTION","CONCEPT · NOT FOR CONSTRUCTION")}</text>
    </g>
  </svg>;
});
export default LevelElevation;
