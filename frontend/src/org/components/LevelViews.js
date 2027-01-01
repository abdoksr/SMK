import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import { Box, Download, Move, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { downloadLocal } from "./studyFiles";
import {reliefLimits} from "./roseArch";
import { displayBoxes, volumeModel } from "./levelVolume";
import { paintModel } from "./levelViewport";
import RenderAtelier from "./RenderAtelier";
import LevelElevation from "./LevelElevation";

const border={borderColor:"var(--org-border)"};
const muted={color:"var(--ink-muted)"};
const clamp=(n,min,max)=>Math.max(min,Math.min(n,max));

function Tool({id,active,onClick,children,disabled,label}) {
  const selected=active?{color:"white",background:"var(--org-accent)",borderColor:"var(--org-accent)"}:border;
  return <button type="button" className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium disabled:opacity-50"
    data-testid={"levels-views-"+id} aria-pressed={active} disabled={disabled}
    onClick={onClick} style={selected} aria-label={label} title={label}>{children}</button>;
}

const origin={px:0,py:0,zoom:1};
function initial(model,mode,axis,storey){
  if(mode==="slice")return {...origin,az:axis==="x"?73:-16,tilt:18};
  if(mode==="plan")return {...origin,az:-12,tilt:68};
  const northEntry=model.parts.some(p=>p.kind==="door" && p.v>model.D-model.T);
  return {...origin,az:northEntry?150:-30,tilt:storey<0?27:51};
}

function Viewer({model,mode,axis,offset,storey,tr,canExport}) {
  const canvas=useRef(null);
  const pointers=useRef(new Map());
  const [pan,move]=useState(false);
  const [furnished,furnish]=useState(true);
  const [view,setView]=useState(()=>initial(model,mode,axis,storey));
  const boxes=useMemo(()=>displayBoxes(model,{mode,axis,offset,storey,furnished}),
    [model,mode,axis,offset,storey,furnished]);
  const reset=()=>setView(initial(model,mode,axis,storey));
  const adjust=(dx=0,dy=0,mult=1,slide=false)=>setView(v=>({
    px:clamp(v.px+(slide?dx:0),-.9,.9),py:clamp(v.py+(slide?dy:0),-.9,.9),
    az:(v.az+(slide?0:dx*215)+360)%360,tilt:clamp(v.tilt+(slide?0:dy*110),1,90),
    zoom:clamp(v.zoom*mult,.55,4)
  }));
  function drag(e){
    const map=pointers.current;
    const point=map.get(e.pointerId);
    if(!point)return;
    const el=canvas.current;
    const x=e.clientX,y=e.clientY;
    const xDelta=(x-point.x)/el.clientWidth, yDelta=(y-point.y)/el.clientHeight;
    const other=Array.from(map.values()).find(p=>p!==point);
    if(other){
      const gap=(u,v)=>Math.max(14,Math.hypot(u-other.x,v-other.y));
      adjust(xDelta/2,yDelta/2,gap(x,y)/gap(point.x,point.y),true);
    }else adjust(xDelta,yDelta,1,pan||e.shiftKey);
    point.x=x; point.y=y;
  }
  function keyboard(e){
    if (e.altKey||e.ctrlKey||e.metaKey)return;
    const keys={ArrowLeft:[-.06,0],ArrowRight:[.06,0],ArrowUp:[0,.09],ArrowDown:[0,-.09],
      "+":[0,0,1.15],"=":[0,0,1.15],"-":[0,0,1/1.15]};
    if (e.key==="Home")reset();
    else if (Object.hasOwn(keys,e.key)){
      const [x,y,z=1]=keys[e.key];
      adjust(x,y,z,e.shiftKey);
    }else return;
    e.preventDefault();
  }
  useEffect(()=>{
    const el=canvas.current;
    if (!el) return;
    let frame,timer;
    // Lower resolution during movement. Once the pointer settles,
    // a new frame restores antialiasing and directional shadows.
    function draw(fast) {
      const width=el.clientWidth, height=el.clientHeight;
      if(!width||!height)return;
      const scale=Math.min(fast?1:2,Math.sqrt((fast?270000:1180000)/(width*height)));
      el.width=Math.round(width*scale);el.height=Math.round(height*scale);
      const ctx=el.getContext("2d");
      if(ctx)paintModel(ctx,boxes,view,fast);
    }
    function refresh(){
      cancelAnimationFrame(frame);clearTimeout(timer);
      frame=requestAnimationFrame(()=>draw(true));
      timer=setTimeout(()=>{cancelAnimationFrame(frame);draw(false);},145);
    }
    const observer=typeof ResizeObserver==="function"?new ResizeObserver(refresh):null;
    observer?.observe(el);
    refresh();
    return ()=>{observer?.disconnect();cancelAnimationFrame(frame);clearTimeout(timer);};
  },[boxes,view]);

  function save() {
    if(!canExport)return;
    const image=document.createElement("canvas");
    image.width=1680;image.height=1188;
    const ctx=image.getContext("2d");
    if(!ctx)return;
    // Centre the export above the permanent 60 px attribution strip.
    paintModel(ctx,boxes,{...view,py:view.py-.035,zoom:view.zoom*.95});
    ctx.globalCompositeOperation="destination-over";
    ctx.fillStyle="#f8f6f0";ctx.fillRect(0,0,image.width,image.height);
    ctx.globalCompositeOperation="source-over";
    ctx.fillStyle="#233e42";ctx.fillRect(0,1128,1680,60);
    ctx.fillStyle="#ffffff";ctx.font="bold 20px Arial";
    ctx.fillText("SMK / STUDIO MADAJI KHAOULA",32,1165);
    ctx.textAlign="right";ctx.font="20px Arial";
    const subject=storey<0?tr("Ensemble","All floors"):model.floors[storey].level.label;
    const position=mode==="slice"?" · "+axis.toUpperCase()+" = "+offset+" mm":"";
    ctx.fillText(subject+position+tr(" · Esquisse sans échelle · Hors exécution"," · Concept view · Not to scale"),1648,1165);
    image.toBlob(blob=>{if(blob)downloadLocal(blob,"SMK-3D-"+mode+".png");},"image/png");
  }
  const pointerUp=e=>pointers.current.delete(e.pointerId);
  return <>
    <div className="relative overflow-hidden rounded-xl border" style={{...border,background:"radial-gradient(ellipse at 42% 42%, #fffef9, #eeeae2)"}}>
      <canvas ref={canvas} tabIndex={0} data-testid="levels-views-canvas"
        className="block h-[42vh] min-h-[242px] max-h-[570px] w-full touch-none cursor-grab active:cursor-grabbing"
        style={{cursor:pan?"move":undefined}} aria-label={tr("Volume 3D, flèches pour pivoter","3D volume, arrow keys to orbit")}
        onPointerDown={e=>{
          e.currentTarget.setPointerCapture(e.pointerId);
          pointers.current.set(e.pointerId,{x:e.clientX,y:e.clientY});
        }}
        onPointerMove={drag} onPointerUp={pointerUp} onPointerCancel={pointerUp} onLostPointerCapture={pointerUp}
        onKeyDown={keyboard}/>
      <div className="pointer-events-none absolute right-2 top-2 rounded-full bg-white/80">
        <svg width="48" height="48" viewBox="-24 -24 48 48" aria-hidden="true">
          <g transform={`rotate(${-view.az})`}><path d="M0 -12L-5 10 0 6 5 10Z" fill="#204249"/>
            <path d="M0 -12V6L5 10Z" fill="#c78e5b"/>
            <text transform={`translate(0 -17) rotate(${view.az})`} y="3" textAnchor="middle" fill="#233e42" fontSize="9">N</text></g>
        </svg>
      </div>
      <span className="pointer-events-none absolute bottom-2 left-2 rounded bg-white/85 px-2 py-1 text-[11px] tabular-nums text-[#344b50]">
        {Math.round(view.zoom*100)} % · {tr("inclinaison","tilt")} {Math.round(view.tilt)}°
      </span>
    </div>
    <div className="flex flex-wrap items-center gap-1.5">
      <Tool id="minus" label={tr("Réduire","Zoom out")} onClick={()=>adjust(0,0,.8)}><ZoomOut size={15}/></Tool>
      <Tool id="plus" label={tr("Agrandir","Zoom in")} onClick={()=>adjust(0,0,1.25)}><ZoomIn size={15}/></Tool>
      <Tool id="pan" label={tr("Déplacer","Pan")} active={pan} onClick={()=>move(!pan)}><Move size={15}/></Tool>
      <Tool id="reset" label={tr("Recentrer la vue","Reset camera")} onClick={()=>{move(false);reset();}}><RotateCcw size={15}/></Tool>
      <Tool id="png" disabled={!canExport} onClick={save}><Download size={15}/>PNG</Tool>
      <label className="inline-flex items-center gap-2 p-2"><input type="checkbox" checked={furnished}
        data-testid="levels-views-furniture" onChange={e=>furnish(e.target.checked)}/>{tr("Mobilier indicatif","Indicative furniture")}</label>
    </div>
    <p style={muted}>{tr("Glisser ou utiliser les flèches pour pivoter. Pincer pour zoomer. Maj + flèches pour déplacer la vue.",
      "Drag or use arrows to orbit. Pinch to zoom. Shift + arrows to pan.")}</p>
  </>;
}

// Build the multipage print file on demand, without a second live copy
// of the drawings in the app. No scripts, project history or remote URLs.
export function elevationBook(model,fr,offsets,rose=true) {
  const host=document.createElement("div");
  const root=createRoot(host);
  let pages;
  try {
    flushSync(()=>root.render(<>
      {["north","south","east","west"].map(side=><LevelElevation rose={rose} key={side}
        {...{model,fr,side}} axis="x" offset={offsets.x}/>)}
      {["x","y"].map(axis=><LevelElevation key={axis}
        {...{model,fr,axis}} side="section" offset={offsets[axis]}/>)}
    </>));
    pages=Array.from(host.children,svg=>new XMLSerializer().serializeToString(svg)).join("");
  }finally{root.unmount();}
  return `<!doctype html><html lang="${fr?"fr":"en"}"><head><meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>SMK · ${fr?"Façades et coupes":"Elevations and sections"}</title>
  <style>body{margin:0}svg{display:block;width:100%;height:auto}
  @media screen{body{background:#e8e5df}svg{max-width:1450px;margin:12px auto}}
  @page{size:A3 landscape;margin:0}
  @media print{svg{width:420mm;height:297mm;break-after:page;break-inside:avoid}
    svg:last-child{break-after:auto}}</style></head><body>${pages}</body></html>`;
}

function Studio({model,fr,canExport}) {
  const tr=(a,b)=>fr?a:b;
  const [side,face]=useState("north");
  const [axis,direction]=useState("x");
  const [offsets,setOffsets]=useState({x:model.firstFlight,y:Math.round(model.D/2)});
  const [mode,show]=useState("all");
  const [storey,level]=useState(-1);
  const [rose,setRose]=useState(true);
  const [zoomed,zoom]=useState(false);
  const sheet=useRef(null);
  const viewport=useRef(null);
  const offset=offsets[axis];
  const in3d=side==="3d";
  const sliced=side==="section"||(in3d&&mode==="slice");
  const modeNames={all:tr("Volume","Whole"),slice:tr("Coupe 3D","3D slice"),plan:tr("Murs à 1,25 m","1.25 m cut"),explode:tr("Éclaté","Exploded")};
  const pages={north:tr("Nord","North"),south:tr("Sud","South"),east:tr("Est","East"),west:tr("Ouest","West"),
    section:tr("Coupe","Section"),"3d":"3D"};
  function switchPage(key) {
    if(key==="3d"&&side==="section"){show("slice");level(-1);}
    if(key==="3d"&&side!=="section"&&side!=="3d"){show("all");level(-1);}
    face(key);
  }
  function switchMode(key) {
    if(key==="plan"&&storey<0)level(0);
    if(key==="explode")level(-1);
    show(key);
  }
  function booklet() {
    if(!canExport)return;
    const content=elevationBook(model,fr,offsets,rose);
    downloadLocal(new Blob([content],{type:"text/html;charset=utf-8"}),"SMK-A3-6.html");
  }
  function save() {
    if (!sheet.current||!canExport)return;
    const svg=new XMLSerializer().serializeToString(sheet.current);
    const name=side==="section"?"section-"+axis+"-"+offset+"mm":side;
    downloadLocal(new Blob([svg],{type:"image/svg+xml;charset=utf-8"}),"SMK-A3-"+name+".svg");
  }
  useLayoutEffect(()=>{
    const el=viewport.current;
    if(!el||!zoomed)return;
    el.scrollTop=(el.scrollHeight-el.clientHeight)/2;
    el.scrollLeft=Math.max(0,el.scrollWidth*.39-el.clientWidth/2);
  },[zoomed,side]);
  return <div className="mt-4 min-w-0 space-y-3 text-xs">
    <div className="flex flex-wrap gap-1.5" role="group" aria-label={tr("Point de vue","Viewpoint")}>
      {Object.entries(pages).map(([id,name])=><Tool key={id} id={id} active={side===id} onClick={()=>switchPage(id)}>
        {id==="3d"&&<Box size={15}/>}{name}</Tool>)}
    </div>
    {in3d&&<div className="flex flex-wrap items-center gap-2">
      <label className="flex min-w-0 items-center gap-2">{tr("Vue","View")}
        <select className="min-w-0 rounded-lg border bg-transparent px-2 py-2" style={border}
          data-testid="levels-views-mode" value={mode} onChange={e=>switchMode(e.target.value)}>
          {Object.entries(modeNames).map(([id,s])=><option key={id} value={id}>{s}</option>)}
        </select>
      </label>
      {mode!=="explode"&&<label className="flex min-w-0 items-center gap-2">{tr("Niveau","Floor")}
        <select className="min-w-0 rounded-lg border bg-transparent px-2 py-2" style={border}
          data-testid="levels-views-level" value={storey} onChange={e=>level(Number(e.target.value))}>
          {mode!=="plan"&&<option value={-1}>{tr("Tous","All")}</option>}
          {model.floors.map((p,i)=><option value={i} key={i}>{p.level.label}</option>)}
        </select>
      </label>}
    </div>}
    {sliced&&<div className="space-y-2 rounded-lg border p-3" style={border}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Tool id="x" active={axis==="x"} onClick={()=>direction("x")}>A–A · N–S</Tool>
        <Tool id="y" active={axis==="y"} onClick={()=>direction("y")}>B–B · {tr("O–E","W–E")}</Tool>
        <Tool id="stairs" onClick={()=>{direction("x");setOffsets(v=>({...v,x:model.firstFlight}));}}>
          {tr("Escalier","Stair")}</Tool>
      </div>
      <label className="flex flex-wrap items-center gap-2 font-medium tabular-nums">
        {axis==="x"?tr("Depuis l’ouest","From west"):tr("Depuis le sud","From south")} · {offset} mm
        <input type="range" min="1" max={(axis==="x"?model.W:model.D)-1} step="1" value={offset}
          data-testid="levels-views-offset" className="min-w-0 flex-auto"
          onChange={e=>setOffsets({...offsets,[axis]:Number(e.target.value)})}/>
      </label>
    </div>}
    {in3d?<Viewer key={[mode,storey,axis].join("-")} {...{model,mode,axis,offset,storey,tr,canExport}}/>:<>
      <div ref={viewport} className="min-w-0 overflow-auto rounded-lg border bg-white" style={{...border,maxHeight:zoomed?"73vh":undefined}}>
        <div className="[&>svg]:h-auto [&>svg]:w-full" style={{width:zoomed?"1400px":"100%"}}>
          <LevelElevation rose={rose} ref={sheet} {...{model,fr,axis,offset,side}}/>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {side!=="section"&&<Tool id="rose" active={rose} onClick={()=>setRose(!rose)}>
          {tr("Décor rose","Rose surrounds")}</Tool>}
        <Tool id="zoom" active={zoomed} onClick={()=>zoom(!zoomed)}>{zoomed?tr("Vue entière","Fit sheet"):tr("Agrandir la planche","Enlarge sheet")}</Tool>
        <Tool id="svg" disabled={!canExport} onClick={save}><Download size={15}/>SVG · A3</Tool>
        <Tool id="book" disabled={!canExport} onClick={booklet}><Download size={15}/>
          {tr("6 planches à imprimer","6 printable sheets")}</Tool>
      </div>
      <p style={muted}>{tr("Ouvrir le fichier HTML pour imprimer les quatre façades et les deux coupes en A3 paysage à 100 % sans marges.",
        "Open the HTML file to print all four elevations and both sections in A3 landscape at 100% without margins.")}</p>
    </>}
    <p style={muted}>{tr("Esquisse issue des volumes IFC. Dalles de 200 mm, portes de 2 100 mm, baies de 1 200 mm sur allège de 900 mm. Décor et mobilier indicatifs. Vérifier la toiture, la structure, les réseaux et les protections.",
      "Concept derived from IFC solids. Assumed 200 mm slabs, 2,100 mm doors, 1,200 mm windows on 900 mm sills. Joinery and furniture are indicative. Roof, structure, services and guards require further study.")}</p>
  </div>;
}

export default function LevelViews({floors,scene,site,fr,canExport=false}) {
  const [open,toggle]=useState(false);
  const model=useMemo(()=>{
    const study=volumeModel(floors,scene);
    return study&&{...study,allowance:reliefLimits(site,study.W,study.D)};
  },[floors,scene,site]);
  if(!model)return null;
  return <><details onToggle={e=>toggle(e.currentTarget.open)} className="min-w-0 rounded-lg border p-3" style={border}>
    <summary className="cursor-pointer font-semibold" data-testid="levels-views">
      {fr?"Façades, coupes et volume 3D":"Elevations, sections and 3D volume"}
    </summary>
    {open&&<Studio key={floors.map(f=>f.id).join("-")} {...{model,fr,canExport}}/>}
  </details>
    <RenderAtelier key={floors.map(f=>f.id).join("-")} {...{model,fr,canExport}}/>
  </>;
}
