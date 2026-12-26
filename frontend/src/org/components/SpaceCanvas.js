import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei/core/OrbitControls";
import { ExtrudeGeometry, Shape, Vector2 } from "three";
import { acceleratedRaycast, MeshBVH } from "three-mesh-bvh";
import { downloadLocal } from "./studyFiles";

const colors = {
  wc:"#55888b", laundry:"#55888b", bedroom:"#a6bcaa", kitchen:"#d9aa72",
  storage:"#b49d87", stairs:"#687884", entry:"#dfc8ad", corridor:"#dfc8ad",
  shop:"#b67557", living:"#c48563", family:"#c48563"
};
const control = "rounded-lg border px-2 py-1.5 text-xs disabled:opacity-50";
const border = {borderColor:"var(--org-border)"};

// Keep each mesh local to the viewer. Accelerating picking here must never
// patch THREE.Mesh globally or change the authoritative drawing coordinates.
function Room({cell, height, active, choose}) {
  const geometry = useMemo(() => {
    const ring = cell.polygon.map(([x,y]) => new Vector2(x/1000, y/1000));
    const prism = new ExtrudeGeometry(new Shape(ring), {depth:height/1000, bevelEnabled:false});
    prism.clearGroups();
    prism.boundsTree = new MeshBVH(prism);
    return prism;
  }, [cell, height]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  return <mesh geometry={geometry} raycast={acceleratedRaycast}
    onClick={event => {
      event.stopPropagation();
      if (event.delta < 5) choose();
    }}>
    <meshStandardMaterial color={active ? "#eb993b" : colors[cell.role] || "#cfb393"} roughness={0.88}/>
    <lineSegments>
      <edgesGeometry args={[geometry]}/>
      <lineBasicMaterial color={active ? "#9b5013" : "#413c33"} transparent opacity={active ? 0.95 : 0.35}/>
    </lineSegments>
  </mesh>;
}

function Camera({radius, reset}) {
  const {camera, size, invalidate} = useThree();
  const controls = useRef(null);
  useLayoutEffect(() => {
    const orbit = controls.current;
    camera.zoom = Math.min(size.width, size.height) / (2.15 * radius);
    camera.position.set(1.0, 0.84, 1.5).normalize().multiplyScalar(3 * radius);
    camera.far = 10 * radius;
    camera.updateProjectionMatrix();
    orbit.target.set(0,0,0);
    orbit.update();
    invalidate();
  }, [camera, radius, reset, size.width, size.height, invalidate]);
  return <OrbitControls ref={controls} enablePan={false} enableDamping={false}
    minZoom={0.1} maxZoom={500} maxPolarAngle={Math.PI * 0.495}/>;
}

function frame(floors, level, spread) {
  const rows = floors.map((floor,i) => ({
    floor, i, base: floor.elevation_mm + (spread && level < 0 ? 1900*i : 0)
  })).filter(({i}) => level < 0 || i === level);
  let xmin = Infinity, ymin = Infinity, xmax = -Infinity, ymax = -Infinity;
  for (const {floor} of rows) for (const cell of floor.cells) for (const [x,y] of cell.polygon) {
    xmin = Math.min(xmin, x); ymin = Math.min(ymin, y);
    xmax = Math.max(xmax, x); ymax = Math.max(ymax, y);
  }
  const lo = Math.min(...rows.map(r => r.base));
  const hi = Math.max(...rows.map(r => r.base + r.floor.height_mm));
  return {
    rows, offset: [-(xmin+xmax)/2000, -(ymin+ymax)/2000, -(lo+hi)/2000],
    radius: Math.hypot(xmax-xmin, ymax-ymin, hi-lo)/2000
  };
}

export default function SpaceCanvas({model, fr, fallback}) {
  const [level, setLevel] = useState(-1);
  const [spread, setSpread] = useState(true);
  const [active, select] = useState(null);
  const [reset, refresh] = useState(0);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState(false);
  const [lost, setLost] = useState(false);
  const canvas = useRef(null);
  const counter = useRef(0);
  const tr = (a,b) => fr ? a : b;
  const {rows,offset,radius} = useMemo(() => frame(model.floors,level,spread), [model,level,spread]);
  function capture() {
    if (!canvas.current || !ready) return;
    setError(false);
    canvas.current.toBlob(blob => {
      if (!blob) { setError(true); return; }
      const number = String(++counter.current).padStart(4,"0");
      downloadLocal(blob, "frame-"+number+".png");
    }, "image/png");
  }
  if (lost) return fallback;
  return <div className="space-y-2 text-xs" data-testid="space-canvas">
    <div className="flex flex-wrap items-center gap-3">
      <select className={control} style={border} value={level} aria-label={tr("Vue 3D par niveau","3D storey")}
        onChange={e => {setLevel(Number(e.target.value)); select(null);}}>
        <option value={-1}>{tr("Tous les niveaux","All storeys")}</option>
        {model.floors.map((floor,i) => <option key={i} value={i}>{floor.label}</option>)}
      </select>
      {level < 0 && <label className="flex items-center gap-2">
        <input type="checkbox" checked={spread} onChange={e=>setSpread(e.target.checked)}/>
        {tr("Vue éclatée","Exploded view")}
      </label>}
      <button type="button" className={control} style={border}
        onClick={() => {refresh(n=>n+1); select(null);}}>{tr("Recentrer","Recenter")}</button>
      <button type="button" className={control} style={border} data-testid="space-capture"
        disabled={!ready} onClick={capture}>{tr("Capture PNG","Save PNG")}</button>
    </div>
    <div className="overflow-hidden rounded-lg" style={{height:"clamp(300px,50vh,560px)"}}>
      <Canvas ref={canvas} orthographic dpr={[1,2]} frameloop="demand" fallback={fallback}
        gl={{preserveDrawingBuffer:true, antialias:true}}
        onCreated={({gl}) => {
          gl.domElement.addEventListener("webglcontextlost", () => setLost(true), {once:true});
          setReady(true);
        }} onPointerMissed={() => select(null)}>
        <color attach="background" args={["#f7f4ef"]}/>
        <hemisphereLight intensity={1.6} color="#ffffff" groundColor="#dac9af"/>
        <directionalLight position={[-7,12,5]} intensity={2.1}/>
        <Camera radius={radius} reset={reset}/>
        <group rotation={[-Math.PI/2,0,0]}>
          <group position={offset}>
            {rows.map(({floor,base,i}) => <group key={i} position={[0,0,base/1000]}>
              {floor.cells.map((cell,j) => <Room key={j} cell={cell} height={floor.height_mm}
                active={active?.cell===cell} choose={() => select({floor,cell})}/>)}
            </group>)}
          </group>
        </group>
      </Canvas>
    </div>
    <p role="status">{active
      ? active.floor.label+" · "+active.cell.name+tr(" · Hauteur sol à sol "," · Floor-to-floor height ")+active.floor.height_mm+" mm"
      : tr("Glissez pour tourner, pincez pour zoomer et touchez une pièce pour l’identifier.",
        "Drag to rotate, pinch to zoom and tap a room to identify it.")}</p>
    {error && <p role="alert">{tr("Capture impossible.","Could not capture this view.")}</p>}
  </div>;
}
