import { useEffect, useRef, useState } from "react";
import { mountHouse } from "./HouseScene";
import { downloadLocal } from "./studyFiles";
import "./HouseView.css";

export default function HouseView({model, fr, fallback}) {
  const tr=(a,b)=>fr?a:b;
  const [view,setView]=useState(0);
  const [low,setLow]=useState(true);
  const [furniture,setFurniture]=useState(true);
  const [depth,setDepth]=useState(22);
  const [spin,setSpin]=useState(false);
  const [failed,setFailed]=useState(false);
  const [error,setError]=useState(false);
  const [pending,setPending]=useState(false);
  const canvas=useRef(null), api=useRef(null), captureIndex=useRef(0);
  const single=Number.isInteger(view);
  const rooms=single ? model.floors[view].cells : [];
  const views=[...model.floors.map((floor,i)=>[i,floor.label]),
    ["building",tr("Ensemble","Building")],["section",tr("Coupe","Section")],
    ["exploded",tr("Éclaté","Exploded")]];
  useEffect(()=>{
    if (failed) return;
    try { api.current=mountHouse(canvas.current,model,()=>setFailed(true)); }
    catch { setFailed(true); }
    return ()=>{api.current?.dispose();api.current=null;};
  },[model,failed]);
  useEffect(()=>{
    try {api.current?.update({view,low,furniture,depth});}
    catch {setFailed(true);}
  },[model,view,low,furniture,depth]);
  useEffect(()=>{api.current?.spin(spin);},[spin,model]);
  const capture=()=>{
    setError(false);
    canvas.current.toBlob(blob=>{
      if(!blob) {setError(true);return;}
      downloadLocal(blob,"frame-"+String(++captureIndex.current).padStart(4,"0")+".png");
    },"image/png");
  };
  const exportBuilding=async()=>{
    setPending(true);
    setError(false);
    try {
      const {buildingGLB}=await import("./HouseExport");
      const file=await buildingGLB(model,furniture);
      if(canvas.current) downloadLocal(file,"smk-maquette.glb");
    } catch {
      setError(true);
    } finally {
      setPending(false);
    }
  };
  if(failed) return fallback;
  return <div data-testid="house" className="smk-house">
    <nav aria-label={tr("Choisir la vue 3D","Choose a 3D view")}>
      {views.map(([id,label])=><button key={id} type="button" data-testid={"house-"+id}
        aria-pressed={id===view} onClick={()=>{setSpin(false);setView(id);}}>{label}</button>)}
    </nav>
    <canvas ref={canvas} aria-label={tr("Maquette architecturale 3D","Architectural 3D model")}
      onPointerDown={()=>setSpin(false)}/>
    {view==="section" && <label>{tr("Coupe depuis la rue","Section from street")} · {depth} %
      <input type="range" min="2" max="95" value={depth} data-testid="house-depth"
        onChange={e=>setDepth(Number(e.target.value))}/></label>}
    <div className="smk-tools">
      {single && <button type="button" data-testid="house-low" aria-pressed={low}
        onClick={()=>setLow(!low)}>{tr("Murs bas","Low walls")}</button>}
      <button type="button" data-testid="house-furniture" aria-pressed={furniture}
        onClick={()=>setFurniture(!furniture)}>{tr("Mobilier","Furniture")}</button>
      <button type="button" data-testid="house-top"
        onClick={()=>{setSpin(false);api.current?.top();}}>{tr("Vue du dessus","Top view")}</button>
      <button type="button" aria-pressed={spin} data-testid="house-spin"
        onClick={()=>setSpin(!spin)}>{spin?tr("Pause","Pause"):tr("Rotation","Rotate")}</button>
      <button type="button" data-testid="house-reset"
        onClick={()=>{setSpin(false);api.current?.reset();}}>{tr("Recentrer","Reset")}</button>
      <button type="button" data-testid="house-capture" onClick={capture}>{tr("Capture PNG","Save PNG")}</button>
      <button type="button" data-testid="house-glb" onClick={exportBuilding} disabled={pending}>
        {pending ? tr("Export en cours…","Exporting…") : tr("Bâtiment entier · GLB","Whole building · GLB")}
      </button>
    </div>
    {error && <p role="alert">{tr("Export impossible","Export failed")}</p>}
    <p className="smk-summary">{single
      ? rooms.map(room=>room.name).join(" · ")
      : view==="exploded" ? tr("Espacement des étages augmenté pour la lecture.","Level separation increased for viewing.")
      : view==="section" ? tr("Coupe visuelle mobile, parallèle à la rue.","Move the visual section parallel to the street.")
      : tr("Vue extérieure, côté rue. Faites tourner la maison pour voir la cour.","Street view. Rotate the house to see the court.")}</p>
    <p className="smk-note">{tr("Glissez pour tourner, pincez pour zoomer. ","Drag to orbit, pinch to zoom. ")}
      {single && low && tr("Murs affichés jusqu’à 1,22 m. ","Walls shown up to 1.22 m. ")}
      {tr("Esquisse à valider. Mobilier, finitions et hauteurs des baies indicatifs.",
        "For design review. Indicative furniture, finishes and opening heights.")}</p>
  </div>;
}
