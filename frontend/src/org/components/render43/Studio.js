import ModelTools from './ModelTools';
import {profiles,seriesPackage,seriesViews} from "./series";
import StudioStyles from "./StudioStyles";
import {poolFits,gardenEntrance} from "./garden";
import ReviewPair from "./ReviewPair";
import {sameCamera,inspectPair} from "./review";
import {useCallback,useEffect,useMemo,useRef,useState} from "react";
import {Aperture,ArrowLeft,ArrowRight,Bookmark,Camera,Clapperboard,Download,Maximize2,Minimize2,RotateCcw,Undo2,X} from "lucide-react";
import {downloadLocal} from "../studyFiles";
import {createStudio,initialStyle,resetLens,viewpoints,clamp} from "./engine";
import {defaultAzimuth} from "./light";
import {palette,describe,direction,styleChoices} from "./directions";
import {frameBlob,orbit} from "./motion";
import {cameraFile,restore} from "./memory";
import {cyclesArchive,cyclesView,exteriorArchive} from "./cycles";
import {importPlate,finishBrief} from "./plate";
import {portfolio} from "./portfolio";

const edge={borderColor:"var(--org-border)"}, quiet={color:"var(--ink-muted)"};
const accent={background:"var(--org-accent)",color:"white",borderColor:"transparent"};
const input="w-full min-w-0 rounded-lg border px-1.5 py-2 text-xs";
const paper={...edge,background:"var(--surface)",color:"var(--ink)"};
function Button({id,active,label,children,...rest}){
  return <button type="button" className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg border px-3 py-2 font-medium disabled:opacity-40"
    style={active?accent:edge} title={label} aria-label={label} data-testid={"render-"+id} {...rest}>{children}</button>;
}
function Frame({model,fr,canExport,active}){
  const tr=(a,b)=>fr?a:b;
  const canvas=useRef(null),studio=useRef(null),file=useRef(null),current=useRef(initialStyle);
  const plate=useRef(null);
  const movie=useRef(null),track=useRef(new Map()),editable=useRef(canExport);
  const [settings,set]=useState(initialStyle), [back,remember]=useState([]);
  const [ready,mark]=useState(false),[lost,fail]=useState(false),[retry,restart]=useState(0);
  const [text,write]=useState(""), [title,name]=useState(""),[shots,save]=useState([]);
  const [compare,overlay]=useState(null), [split,slide]=useState(50),[wide,expand]=useState(false);
  const [demo,showDemo]=useState(false),[assisted,markAssisted]=useState(false);
  const [pair,pending]=useState(null);
  const [notice,report]=useState(""),[task,block]=useState(""),[percent,tick]=useState(0);
  const views=useMemo(()=>viewpoints(model),[model]);
  const view=views.find(v=>v.id===settings.view)||views[0],label=fr?view.fr:view.en;
  const [profile,quality]=useState("proof");
  const queue=useMemo(()=>seriesViews(model,views,shots),[model,views,shots]);
  const words=direction(text),locked=task!==""||!ready;
  const unavailable=locked||!canExport;
  const redraw=useCallback((fast=false)=>{
    const lowWidth=()=>Math.min(window.innerWidth<740?640:1056,Math.max(416,canvas.current.clientWidth*1.25));
    if(studio.current&&canvas.current&&!movie.current)studio.current.draw(current.current,fast?448:lowWidth(),0,!fast);
  },[]);
  useEffect(()=>{
    editable.current=canExport;
    if(!canExport)movie.current?.abort();
  },[canExport]);
  useEffect(()=>{
    if(!active){expand(false);return;}
    const c=canvas.current;
    let frame;
    function lostContext(e){
      e?.preventDefault();
      movie.current?.abort();
      fail(true);mark(false);
    }
    function init(){
      try{
        studio.current=createStudio(c,model);
        mark(true);
      }catch{lostContext();}
    }
    c.addEventListener("webglcontextlost",lostContext);
    frame=requestAnimationFrame(init);
    return ()=>{
      cancelAnimationFrame(frame);
      c.removeEventListener("webglcontextlost",lostContext);
      movie.current?.abort();
      studio.current?.destroy();
      studio.current=null;
      mark(false);
    };
  },[active,model,retry,redraw]);
  useEffect(()=>{
    if(!ready||!active||lost||task)return;
    let frame;
    const refresh=()=>{
      cancelAnimationFrame(frame);
      frame=requestAnimationFrame(()=>{try{redraw(track.current.size>0);}catch{fail(true);mark(false);}});
    };
    const obs=typeof ResizeObserver==="function"?new ResizeObserver(refresh):null;
    if(obs)obs.observe(canvas.current);
    else refresh();
    return ()=>{obs?.disconnect();cancelAnimationFrame(frame);};
  },[settings,ready,active,lost,task,wide,redraw]);
  useEffect(()=>{
    if(!wide)return;
    function keyboard(e){if(e.key==="Escape")expand(false);}
    window.addEventListener("keydown",keyboard);
    return ()=>window.removeEventListener("keydown",keyboard);
  },[wide]);
  function change(fields,saveUndo=true){
    if(locked)return;
    pending(null);
    const old=current.current;
    if(saveUndo)remember(list=>list.slice(-19).concat(old));
    const next={...old,...fields};
    if(fields.time&&fields.azimuth===undefined)next.azimuth=defaultAzimuth(fields.time);
    if(fields.view&&fields.turn===undefined)Object.assign(next,resetLens);
    if(fields.view){
      for(const field of ["probe","roomNo","cut"])if(!Object.hasOwn(fields,field))delete next[field];
    }
    if(next.garden==="none"||!poolFits(model))next.pool=false;
    current.current=next;
    set(next);report("");
  }
  function undo(){
    if(!back.length)return;
    change(back[back.length-1],false);remember(back.slice(0,-1));
  }
  function lens(turn,tilt,zoom,record=true){
    const c=current.current;
    change({turn:(c.turn+turn)%360,tilt:clamp(c.tilt+tilt,-18,35),zoom:clamp(c.zoom*zoom,.7,2.4)},record);
  }
  function down(e){
    if(locked)return;
    e.currentTarget.setPointerCapture(e.pointerId);
    if(!track.current.size)change({});
    track.current.set(e.pointerId,[e.clientX,e.clientY]);
  }
  function drag(e){
    if(locked)return;
    const map=track.current,p=map.get(e.pointerId);
    if(!p)return;
    const other=Array.from(map.values()).find(a=>a!==p);
    const x=e.clientX,y=e.clientY;
    if(other){
      const gap=(u,v)=>Math.max(10,Math.hypot(u-other[0],v-other[1]));
      lens(0,0,gap(x,y)/gap(...p),false);
    }else{
      const k=e.currentTarget.clientWidth;
      lens((x-p[0])*145/k,(y-p[1])*60/k,1,false);
    }
    map.set(e.pointerId,[x,y]);
  }
  function up(e){track.current.delete(e.pointerId);if(!track.current.size&&!locked)set({...current.current});}
  function keyboard(e){
    if(locked||e.shiftKey||e.ctrlKey||e.metaKey||e.altKey)return;
    const controls={ArrowLeft:[-6,0,1],ArrowRight:[6,0,1],ArrowUp:[0,3,1],ArrowDown:[0,-3,1],"+":[0,0,1.1],"-":[0,0,.91]};
    if(e.key==="Home")change(resetLens);
    else if(Object.hasOwn(controls,e.key))lens(...controls[e.key]);
    else return;
    e.preventDefault();
  }
  function select(key){
    const names={bath:tr("Salle d’eau","Bathroom"),facade:tr("Enduit","Render"),floor:tr("Sol intérieur","Interior floor"),trim:tr("Menuiseries","Frames"),
      wood:tr("Bois","Wood"),textile:tr("Tissu","Fabric"),time:tr("Lumière","Light"),garden:tr("Paysage","Landscape")};
    return <label key={key} className="min-w-0 space-y-1"><span className="block font-medium">{names[key]}</span>
      <select style={paper} className={input} value={settings[key]} data-testid={"render-"+key}
        onChange={e=>change({[key]:e.target.value})}>{palette[key].map(row=><option key={row[0]} value={row[0]}>{row[fr?1:2]}</option>)}</select></label>;
  }
  function pick(id){change({view:id});overlay(null);}
  function next(step){
    const n=views.indexOf(view);
    pick(views[(n+step+views.length)%views.length].id);
  }
  async function output(type){
    if(unavailable||!studio.current||(type==="keep"&&shots.length>=6))return;
    const job=new AbortController();
    movie.current=job;
    const ok=()=>!job.signal.aborted&&editable.current&&studio.current;
    const small=window.innerWidth<740;
    block(type);report("");overlay(null);tick(0);
    try{
      await new Promise(resolve=>requestAnimationFrame(resolve));
      if(!ok())return;
      if(type==="series"){
        const pack=await seriesPackage(studio.current,model,views,shots,profile,fr,job.signal,tick);
        if(ok()){
          downloadLocal(pack,"SMK-P75-"+profile+".zip");
          report(tr("Série prête. Décompressez le dossier et suivez LISEZ-MOI.txt sur votre ordinateur.","Series ready. Extract and follow LISEZ-MOI.txt on your computer."));
        }
      }else if(type==="cycles"){
        const kit=view.eye?await cyclesArchive(model,view,settings,fr,job.signal):await exteriorArchive(studio.current,model,view,settings,fr,job.signal);
        if(ok()){
          downloadLocal(kit,"SMK-P75-"+view.id+".zip");
          report(tr("Dossier Blender préparé. Décompressez le ZIP sur un ordinateur et ouvrez LISEZ-MOI.txt.","Blender files ready. Extract the ZIP on a computer and open LISEZ-MOI.txt."));
        }
      }else if(type==="glb"){
        studio.current.draw(settings,small?640:960,0,false);
        const modelFile=await studio.current.exportScene();
        if(ok())downloadLocal(modelFile,"SMK-Scene-"+settings.view+".glb");
      }else if(type==="film"){
        const clip=await orbit(studio.current,canvas.current,settings,job.signal,tick,small);
        if(clip&&ok())downloadLocal(clip,"SMK-Visite-"+view.id+".webm");
      }else{
        studio.current.draw(settings,small?1280:1920);
        if(type==="keep"){
          const url=canvas.current.toDataURL("image/jpeg",.94);
          if(!url.startsWith("data:image/jpeg;base64,"))throw Error("image");
          if(ok())save([...shots,{url,style:settings,label}]);
        }else{
          const blob=await frameBlob(canvas.current,"image/png");
          if(ok())downloadLocal(blob,"SMK-"+view.id+"-"+settings.time+".png");
        }
      }
    }catch(error){
      if(ok())report(error.message==="memory"?tr("Trop de données. Retirez une vue extérieure.","Reduce the number of exterior views."):(type==="cycles"||type==="series")?tr("La préparation du dossier Blender a échoué. Vérifiez la connexion et la géométrie de la pièce.","Could not prepare the Blender package. Check your connection and room geometry."):error.message==="codec"?tr("L’encodeur WebP est indisponible. Essayez Chrome ou exportez une planche.","WebP encoding unavailable. Try Chrome or export stills."):
        tr("Export impossible. Essayez le mode léger.","Export failed. Try the lightweight mode."));
    }finally{
      if(movie.current===job){movie.current=null;block("");}
    }
  }
  async function readCamera(e){
    const value=e.target.files?.[0];
    e.target.value="";
    if(!value||locked)return;
    try{
      if(value.size>6144)throw Error("size");
      const nextState=restore(await value.text(),views);
      overlay(null);change(nextState);
      report(tr("Cadrage recalculé sur cette étude. Vérifiez la pièce.","Camera recalculated on this study. Verify the room."));
    }catch{
      report(tr("Fichier incompatible ou pièce absente de cette étude.","Incompatible file or missing room in this study."));
    }
  }
  async function attach(e){
    const file=e.target.files?.[0];
    e.target.value="";
    if(!file||unavailable||shots.length>=6)return;
    const job=new AbortController();
    movie.current=job;block("import");report("");
    try{
      const original=assisted&&shots.slice().reverse().find(s=>!s.ai&&sameCamera(s.style,settings));
      if(assisted&&!original){
        report(tr("Retenez la vue brute ou joignez le PNG d’origine avec ce cadrage avant d’importer sa finition.","Save an unedited view or attach its original PNG with this camera before importing a finish."));
        return;
      }
      const url=await importPlate(file);
      if(job.signal.aborted||!editable.current)return;
      const source=assisted?tr(" · Finition IA"," · AI finish"):tr(" · PNG importé"," · Imported PNG");
      const shot={url,label:label+source,style:settings,external:true};
      if(assisted){
        const result=await inspectPair(original.url,url);
        if(!job.signal.aborted&&editable.current){
          pending({shot:{...shot,ai:true,source:original,review:result},source:original,result});
          markAssisted(false);
        }
        return;
      }
      markAssisted(false);
      save([...shots,shot]);overlay(shot);slide(50);
      report(tr("Image ajoutée. Vérifiez la pièce et le cadrage avec le curseur avant de présenter.","Image added. Check that room and camera match with the slider before presenting."));
    }catch{
      if(!job.signal.aborted)report(tr("PNG incompatible. Format 16:10, largeur de 320 à 4 096 px, 32 Mo maximum.","Incompatible PNG. Use 16:10, width 320–4096 px, 32 MB maximum."));
    }finally{
      if(movie.current===job){movie.current=null;block("");}
    }
  }
  function book(){
    if(unavailable||!shots.length)return;
    const html=portfolio(shots,title,fr);
    downloadLocal(new Blob([html],{type:"text/html;charset=utf-8"}),"SMK-Collection.html");
  }
  return <div className={wide?"fixed inset-0 z-[999] overflow-y-auto p-4 text-xs":"mt-4 min-w-0 text-xs"}
    style={wide?{background:"var(--surface)"}:undefined} data-testid="render-atelier">
    <div className="mx-auto max-w-6xl space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><h4 className="text-sm font-bold">{tr("Atelier de rendu","Render studio")}</h4>
          <p style={quiet}>{tr("Calcul sur cet appareil · Aucune image envoyée","On-device rendering · No images sent")}</p></div>
        <div className="flex gap-1">
          <Button id="undo" disabled={!back.length||locked} onClick={undo}><Undo2 size={14}/>{tr("Annuler","Undo")}</Button>
          <Button id="wide" label={wide?tr("Réduire","Minimize"):tr("Agrandir","Expand")} onClick={()=>expand(!wide)}>
            {wide?<Minimize2 size={16}/>:<Maximize2 size={16}/>}</Button>
        </div>
      </div>
      <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_250px]">
        <div className="min-w-0 space-y-2">
          <div className="flex min-w-0 items-center gap-1.5">
            <Button id="prev" disabled={locked} label={tr("Vue précédente","Previous view")} onClick={()=>next(-1)}><ArrowLeft size={14}/></Button>
            <select className={input+" flex-1"} style={paper} aria-label={tr("Caméra","Camera")} data-testid="render-view" value={settings.view} disabled={locked} onChange={e=>pick(e.target.value)}>
              {views.map(v=><option value={v.id} key={v.id}>{fr?v.fr:v.en}</option>)}
            </select>
            <Button id="next" disabled={locked} label={tr("Vue suivante","Next view")} onClick={()=>next(1)}><ArrowRight size={14}/></Button>
          </div>
          <div className="relative overflow-hidden rounded-xl border" style={{...edge,background:"#e9e3da",aspectRatio:"8/5"}}>
            <canvas key={retry} ref={canvas} className="block h-full w-full touch-none cursor-grab active:cursor-grabbing"
              data-testid="render-canvas" tabIndex={0} aria-label={tr("Perspective 3D. Pivoter avec les flèches.","3D view. Rotate with arrow keys.")}
              onPointerDown={down} onPointerMove={drag} onPointerUp={up} onPointerCancel={up} onLostPointerCapture={up} onKeyDown={keyboard}/>
            {compare&&<div className="pointer-events-none absolute inset-0" style={{clipPath:"inset(0 "+(100-split)+"% 0 0)"}}>
              <img src={compare.url} alt="" className="h-full w-full"/>
              <span className="absolute left-2 top-2 rounded-md bg-black/70 px-2 py-1 text-white">{compare.external?tr("Import","Imported"):tr("Mémoire","Saved")}</span>
            </div>}
            {compare&&<div className="pointer-events-none absolute inset-y-0 border-l-2 border-white" style={{left:split+"%"}}/>}
            {!ready&&<div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-[#ede8df] p-3 text-center text-[#284549]" role="status">
              {lost?<><p>{tr("Rendu indisponible. Vérifiez WebGL 2 ou utilisez le volume 3D classique.","Rendering unavailable. Check WebGL 2 or use the standard 3D volume.")}</p>
                <Button id="retry" onClick={()=>{fail(false);restart(r=>r+1);}}>{tr("Réessayer","Retry")}</Button></>:
                <><Aperture size={24}/>{tr("Préparation des matières et de la lumière…","Preparing materials and light…")}</>}
            </div>}
          </div>
          {compare&&<div className="flex gap-2"><input className="min-w-0 flex-1" data-testid="render-split" aria-label={tr("Comparaison","Compare")} type="range" min="0" max="100" value={split} onChange={e=>slide(+e.target.value)}/>
            <Button id="hide" onClick={()=>overlay(null)}>{tr("Fermer","Close")}</Button></div>}
          <div className="flex flex-wrap items-center gap-1">
            <Button id="reset" label={tr("Recadrer","Reset framing")} onClick={()=>change(resetLens)} disabled={locked}><RotateCcw size={14}/></Button>
            <Button id="minus" label={tr("Élargir","Zoom out")} onClick={()=>lens(0,0,.9)} disabled={locked}>−</Button>
            <Button id="plus" label={tr("Rapprocher","Zoom in")} onClick={()=>lens(0,0,1.12)} disabled={locked}>+</Button>
            <span className="ml-1" style={quiet}>{label} · {tr("Glisser ou pincer","Drag or pinch")}</span>
          </div>
          <ModelTools {...{model,view,settings,change,fr,locked,pick,views}}/>
          <div className="flex flex-wrap gap-1">
            <Button id="keep" active disabled={unavailable||shots.length>=6} onClick={()=>output("keep")}><Bookmark size={14}/>{tr("Retenir la vue","Keep view")} {shots.length}/6</Button>
            <Button id="png" disabled={unavailable} onClick={()=>output("png")}><Camera size={14}/> PNG</Button>
            <Button id="glb" disabled={unavailable} onClick={()=>output("glb")}><Download size={14}/> GLB</Button>
            <Button id="film" disabled={unavailable} onClick={()=>output("film")}><Clapperboard size={14}/> WebM · 5 s</Button>
          </div>
          <section className="rounded-xl border p-3 space-y-2" style={edge}>
            <div className="flex gap-2 items-center justify-between flex-wrap">
              <h5 className="font-semibold text-sm">{tr("Matières et perspectives","Materials and views")}</h5>
              <a className="underline py-2" href="/smk85/index.html" target="_blank" rel="noreferrer">{tr("Maison R+2 · Carnet P85","Townhouse · P85 studies")} ↗</a>
              <Button id="demo" aria-expanded={demo} onClick={()=>showDemo(!demo)}>
                {demo?tr("Fermer le comparatif","Close comparison"):tr("Exemple avant / après","Before / after example")}
              </Button>
            </div>
            {demo&&<div>
              <iframe title={tr("Comparatif · Maison de démonstration","Example house comparison")} className="w-full rounded-lg border-0" style={{height:"clamp(385px,65vh,725px)"}} src={"/smk85/index.html?embed=1"+(fr?"":"&en=1")}/>
              <a className="inline-block underline py-2" href={"/smk85/index.html"+(fr?"":"?en=1")} target="_blank" rel="noreferrer">{tr("Voir la maison de démonstration en grand","Open demo in a new tab")} ↗</a>
            </div>}
            {view.eye&&<div className="flex flex-wrap gap-2">
              <Button id="angle-1" disabled={locked} onClick={()=>change(resetLens)}>{tr("Vue principale","Primary view")}</Button>
              <Button id="angle-2" disabled={locked} onClick={()=>change({turn:25,tilt:0,zoom:.8})}>{tr("Champ élargi","Wider field")}</Button>
            </div>}
            {view.study?<p style={quiet}>{tr("Exportez cette maquette en PNG ou GLB. Les coupes et les parcours restent hors de la série Blender et des métrés.","Export this study as PNG or GLB. Sections and route studies are excluded from Blender series and quantities.")}</p>:(!view.eye||cyclesView(view,model))?<>
              <p style={quiet}>{tr("Calcul haute définition sur ordinateur avec Blender 4.3. Le ZIP contient la géométrie privée du projet, le cadrage, les finitions et les instructions. L’habillage est adapté pour Cycles.","High-resolution rendering on a computer using Blender 4.3. The ZIP includes private project geometry, camera, finishes and instructions. Styling is adapted to Cycles.")}</p>
              <div className="flex flex-wrap gap-2">
              <Button id="cycles" active disabled={unavailable} onClick={()=>output("cycles")}><Download size={14}/>{tr("Scène Blender · ZIP","Blender scene · ZIP")}</Button>
              <Button id="plate" disabled={unavailable||!!pair||shots.length>=6} onClick={()=>plate.current?.click()}>{tr("Joindre le rendu PNG","Attach rendered PNG")}</Button>
              <input ref={plate} type="file" hidden accept=".png,image/png" data-testid="render-plate-file" onChange={attach}/>
              </div>
              <label className="flex gap-2 items-center py-1">
                <input data-testid="render-assisted" type="checkbox" checked={assisted} onChange={e=>markAssisted(e.target.checked)} disabled={locked}/>
                {tr("Identifier le prochain PNG comme finition IA","Label the next PNG as AI finished")}
              </label>
              {pair&&<ReviewPair pair={pair} fr={fr} disabled={unavailable||shots.length>=6||!shots.includes(pair.source)}
                reject={()=>pending(null)}
                accept={()=>{save([...shots,pair.shot]);overlay(pair.shot);slide(50);pending(null);}}/>}
              <details>
                <summary className="cursor-pointer py-1 font-medium" data-testid="render-finishing">{tr("Finition photo facultative","Optional photographic finish")}</summary>
                <p style={quiet} className="py-2">{tr("Téléchargez une consigne de retouche à utiliser séparément avec le PNG. SMK ne lance aucun service d’IA. Vérifiez les droits de partage et les ouvertures avant toute présentation.","Download an editing brief to use separately with the PNG. SMK does not contact an AI service. Verify sharing rights and openings before presenting.")}</p>
                <Button id="brief" disabled={unavailable} onClick={()=>downloadLocal(finishBrief(fr,settings),"SMK-Finition.txt")}>{tr("Consigne de finition · TXT","Finishing brief · TXT")}</Button>
              </details>
              <p className="leading-relaxed" style={quiet}>{tr("Après le calcul, joignez le PNG 16:10 à cette vue pour le comparer et l’inclure dans la présentation. Cette association est manuelle.","After rendering, attach a 16:10 PNG to this view to compare and include in your presentation. Linking is manual.")}</p>
            </>:<p style={quiet}>{tr("Sélectionnez un séjour, une salle d’eau ou une chambre pour préparer un rendu haute définition avec Blender sur ordinateur.","Select a living room, bathroom or bedroom to prepare a high-resolution render with Blender on a computer.")}</p>}
          </section>
          {task&&<div role="status" className="flex flex-wrap items-center gap-2">
            {(task==="film"||task==="series")?<><progress max="100" value={percent}/> {percent} % <Button id="stop" onClick={()=>movie.current?.abort()}>{tr("Interrompre","Stop")}</Button></>:task==="cycles"?tr("Préparation du ZIP…","Preparing ZIP…"):tr("Calcul de l’image…","Rendering still…")}</div>}
          {notice&&<p role="status">{notice}</p>}
          {!canExport&&<p style={quiet}>{tr("Confirmer le plan pour exporter.","Confirm the plan to export.")}</p>}
        </div>
        <fieldset className="min-w-0 space-y-3" disabled={locked}>
          {view.study?<div className="space-y-2"><p>{tr("Éclairage de maquette","Model lighting")}</p>{select("floor")}
            {!view.axis&&<>{select("wood")}{select("textile")}</>}</div>:<>
          <div className="flex flex-wrap gap-1">{styleChoices.map(({fr:f,en:e,...values},i)=><button type="button" key={f} data-testid={"render-style-"+i}
            className="min-h-10 rounded-full border px-2 font-medium" style={edge} onClick={()=>change({...values,furnished:true,exposure:1})}>{fr?f:e}</button>)}</div>
          <div className="grid min-w-0 grid-cols-2 gap-2">{["facade","wood","floor","trim"].map(select)}</div>
          <div className="grid grid-cols-1 gap-2">{["textile","garden","bath"].map(select)}</div>
          {settings.facade==="rose"&&<p style={quiet}>{tr("Arcades pleines et encadrements en option, hors IFC. Saillies de 38 à 86 cm à vérifier sur place. Les faces mitoyennes déclarées restent planes.","Optional blind arches and surrounds outside IFC. Check projections of 38–86 cm on site. Declared party walls stay flat.")}</p>}
          <label className="block">
            <input type="checkbox" data-testid="render-pool" checked={settings.pool}
              disabled={!poolFits(model)||settings.garden==="none"} onChange={e=>change({pool:e.target.checked})}/>
            {" "}{tr("Bassin à l’est · 6 × 2,8 m","East pool · 6 × 2.8 m")}
          </label>
          {!poolFits(model)?<p style={quiet}>{tr("Espace insuffisant pour cette option.","Insufficient space for this study.")}</p>:settings.pool&&<>
            <p style={quiet}>{tr("Terrain à confirmer. Option paysagère indicative, hors plans et IFC.","Verify site dimensions. Landscape concept excluded from plans and IFC.")}</p>
            <Button id="pool-view" onClick={()=>{overlay(null);change({view:"entry",turn:gardenEntrance(model).sign<0?46:-134,tilt:16,zoom:.73});}}>
              {tr("Voir le bassin","View pool")}</Button></>}
          {select("time")}</>}
          <label className="block">{view.study?tr("Orientation de la lumière","Light direction"):settings.time==="night"?tr("Direction de la lune","Moon direction"):tr("Azimut du soleil","Sun azimuth")} · {settings.azimuth}°
            <input type="range" className="mt-1 block w-full accent-[#986c42]" data-testid="render-azimuth" min="0" max="359" value={settings.azimuth} onChange={e=>change({azimuth:+e.target.value})}/></label>
          <label className="block">{tr("Exposition","Exposure")} · {Math.round(settings.exposure*100)} %
            <input type="range" className="mt-1 block w-full accent-[#986c42]" data-testid="render-exposure" min="60" max="150" value={Math.round(settings.exposure*100)} onChange={e=>change({exposure:+e.target.value/100})}/></label>
          <div className="flex flex-wrap items-center gap-3">
            <label><input type="checkbox" checked={settings.furnished} data-testid="render-furnished" onChange={e=>change({furnished:e.target.checked})}/> {tr("Mobilier","Furniture")}</label>
            <label><input type="checkbox" checked={!settings.detail} data-testid="render-lite" onChange={e=>change({detail:!e.target.checked})}/> {tr("Mode léger","Lite mode")}</label>
          </div>
        </fieldset>
      </div>
      {!view.study&&<>
      <StudioStyles {...{fr,settings,change,canExport}} disabled={locked}/>
      <div className="space-y-2 border-t pt-3" style={edge}>
        <label className="font-semibold" htmlFor="smk-directions">{tr("Changer l’ambiance par mots-clés","Set the mood with keywords")}</label>
        <div className="flex flex-wrap gap-2">
          <input data-testid="render-direction" id="smk-directions" maxLength={240} className={input+" flex-1"} style={{...paper,flexBasis:210}}
            disabled={locked} placeholder={tr("Ivoire, noyer, jardin sec, crépuscule","Ivory, walnut, dry garden, dusk")}
            onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();if(words)change(words);}}}
            value={text} onChange={e=>write(e.target.value)}/>
          <Button id="apply" active disabled={locked||!words} onClick={()=>change(words)}>{tr("Appliquer","Apply")}</Button>
        </div>
        <p data-testid="render-words" style={quiet} aria-live="polite">{!text?tr("Utiliser les noms des finitions et des ambiances. Le plan reste inchangé.","Use finish and mood names. The plan stays unchanged."):
          words?tr("Changements reconnus · ","Recognized changes · ")+describe(words,fr):tr("Choisir un seul mot par finition, sans instruction géométrique.","Use one value per finish and omit geometry changes.")}</p>
      </div>
      </>}
      <details className="rounded-lg border p-3" style={edge}>
        <summary className="cursor-pointer font-semibold" data-testid="render-portable">{tr("Réutiliser le cadrage et les matières","Reuse the camera and finishes")}</summary>
        <p style={quiet} className="my-2">{tr("Le fichier JSON conserve la caméra, l’éclairage et les matières. Après une révision, le point de vue est recalculé pour le même numéro de pièce. Le GLB reprend la scène affichée, sans le ciel. Choisir une pièce pour emporter le mobilier de son étage. Son éclairage dépend du logiciel de lecture.",
          "The JSON saves camera, lighting and finishes. A revision repositions the camera in the same room number. GLB includes the current scene without the sky. Choose a room to include furniture on its floor. Lighting depends on the viewer.")}</p>
        <div className="flex flex-wrap gap-2">
          <Button id="config" disabled={unavailable} onClick={()=>downloadLocal(cameraFile(settings),"SMK-Camera.json")}>{tr("Enregistrer le cadrage","Save camera")}</Button>
          <Button id="import" disabled={locked} onClick={()=>file.current?.click()}>{tr("Ouvrir un cadrage","Load camera")}</Button>
          <input ref={file} type="file" accept=".json" onChange={readCamera} hidden data-testid="render-read"/>
        </div>
      </details>
      {shots.length>0&&<div className="space-y-3 rounded-xl border p-3" style={edge}>
        <h4 className="font-semibold">{tr("Présentation client","Client presentation")}</h4>
        <details className="space-y-2 rounded-lg border p-3" style={edge}>
          <summary className="cursor-pointer font-semibold" data-testid="render-queue">{tr("Calculer une série dans Blender","Render a series in Blender")} · {queue.length}/{shots.length}</summary>
          <p>{tr("Seules les vues 3D retenues et compatibles sont recalculées. Les maquettes en coupe, les études de passage, les images importées et les pièces sans mobilier sont exclues.",
            "Only compatible saved 3D views are rendered. Section studies, route studies, imported images and unfurnished interiors are excluded.")}</p>
          <ol className="list-decimal pl-5">{queue.map(({view,style},i)=><li key={i}>{fr?view.fr:view.en} · {describe({time:style.time,bath:view.eye?style.bath:undefined,pool:style.pool},fr)}</li>)}</ol>
          <label className="block">{tr("Qualité du calcul","Render quality")}
            <select className={input} style={paper} value={profile} data-testid="render-quality" disabled={locked} onChange={e=>quality(e.target.value)}>
              {profiles.map(row=><option key={row[0]} value={row[0]}>{row[fr?1:2]}</option>)}
            </select></label>
          <Button id="series" active disabled={unavailable||!queue.length} onClick={()=>output("series")}><Download size={14}/>{tr("Série privée · ZIP","Private series · ZIP")}</Button>
          <p style={quiet}>{tr("Le ZIP contient la géométrie du projet. Sur PC, Blender 4.3 calcule chaque vue à la suite sur deux fils d’exécution. Relancer la commande reprend les vues manquantes. Commencez par une épreuve.",
            "This archive includes project geometry. On a PC, Blender 4.3 renders each view in turn with two threads. Run the command again to resume. Start with a proof.")}</p>
        </details>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {shots.map((s,i)=><div key={i} className="min-w-0 space-y-1">
            <button type="button" disabled={locked} className="w-full text-left" data-testid={"render-restore-"+i} onClick={()=>{change(s.style);overlay(s.external?s:null);if(s.external)slide(100);}}>
              <img loading="lazy" className="w-full rounded-lg" src={s.url} alt=""/><span className="block py-1 font-medium">{i+1} · {s.label}</span>
            </button>
            <div className="flex flex-wrap gap-1">
              <Button id={"compare-"+i} disabled={locked} onClick={()=>{overlay(s);slide(50);}}>{tr("Comparer","Compare")}</Button>
              <Button id={"remove-"+i} disabled={locked} label={tr("Retirer la vue et ses finitions liées","Remove view and linked finishes")} onClick={()=>{save(shots.filter(x=>x!==s&&x.source!==s));overlay(null);pending(null);}}><X size={14}/></Button>
            </div>
          </div>)}
        </div>
        <div className="flex flex-wrap gap-2">
          <input maxLength={72} data-testid="render-title" className={input+" flex-1"} style={{...paper,flexBasis:190}} value={title} onChange={e=>name(e.target.value)} aria-label={tr("Titre du projet","Project title")} placeholder={tr("Titre du projet","Project title")}/>
          <Button id="book" active disabled={unavailable} onClick={book}><Download size={14}/>{tr("Dossier client · HTML","Client booklet · HTML")}</Button>
        </div>
        <p style={quiet}>{tr("Cliquer sur une image pour retrouver son cadrage. Les vues restent en mémoire jusqu’au changement d’étude ou au départ de la page. Ouvrir le dossier hors ligne et imprimer en PDF paysage.","Select a still to restore its camera. Views remain until the study changes or the page closes. Open the booklet offline and print to landscape PDF.")}</p>
      </div>}
      <p className="leading-relaxed" style={quiet}>{tr("Rendu d’intention. Soleil, végétation, voisinage, toiture et habillages sont illustratifs. Les exports techniques ne changent pas.","Concept render. Sun, planting, surroundings, roof and finishes are illustrative. Technical exports stay unchanged.")}</p>
    </div>
  </div>;
}

export default Frame;
