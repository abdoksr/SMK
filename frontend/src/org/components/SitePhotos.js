import { useRef, useState } from "react";
import { useLang } from "@/org/context/LangContext";
import { toast } from "sonner";

async function compress(file) {
  if (!file || file.size > 24000000 || !/^image\/(jpeg|png|webp|heic|heif)$/i.test(file.type)) throw Error();
  const source = new Image();
  const url = URL.createObjectURL(file);
  try {
    source.src = url;
    await source.decode();
    const canvas = document.createElement("canvas");
    const k = Math.min(1, 1500 / Math.max(source.naturalWidth, source.naturalHeight));
    canvas.width = Math.max(1, Math.round(source.naturalWidth * k));
    canvas.height = Math.max(1, Math.round(source.naturalHeight * k));
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
    for (const q of [0.86, 0.73, 0.6, 0.45]) {
      const data = canvas.toDataURL("image/jpeg", q).split(",")[1];
      if (data && data.length <= 840000) return data;
    }
    throw Error();
  } finally { URL.revokeObjectURL(url); }
}

function Shape({ mark }) {
  const { x, y, x2, y2, kind } = mark;
  const width = Math.abs(x2 - x), height = Math.abs(y2 - y);
  const style = { fill: "none", stroke: "#ed3232", strokeWidth: 3, vectorEffect: "non-scaling-stroke" };
  if (kind === "box") return <rect {...style} x={Math.min(x, x2)} y={Math.min(y, y2)} width={width} height={height} />;
  if (kind === "circle") return <ellipse {...style} cx={(x+x2)/2} cy={(y+y2)/2} rx={width/2} ry={height/2} />;
  return <line {...style} x1={x} y1={y} x2={x2} y2={y2} />;
}

const button = "rounded-[8px] border px-3 py-2 text-sm disabled:opacity-50";

function Photo({ photo, patch, remove, readOnly, tr }) {
  const [tool, toolSet] = useState("");
  const [draft, preview] = useState(null);
  const drag = useRef(null);
  const drawing = tool && !readOnly && photo.marks.length < 30;
  function location(e) {
    const b = e.currentTarget.getBoundingClientRect();
    const clamp = (v) => Math.max(0, Math.min(1, v));
    return { x: clamp((e.clientX-b.left)/b.width), y: clamp((e.clientY-b.top)/b.height) };
  }
  function start(e) {
    if (!drawing || !e.isPrimary) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { ...location(e), kind: tool };
  }
  function move(e, finish) {
    if (!drag.current || !e.isPrimary) return;
    const { x, y } = location(e);
    const mark = { ...drag.current, x2: x, y2: y };
    if (!finish) return preview(mark);
    drag.current = null;
    preview(null);
    if (!drawing || Math.hypot(x-mark.x, y-mark.y) < 0.01) return;
    patch({ marks: [...photo.marks, mark] });
    toolSet("");
  }
  return <figure className="space-y-2 rounded-lg border p-2" style={{ borderColor: "var(--org-border)" }}>
    <div className="relative">
      <img className="block w-full" draggable={false} alt={photo.caption || tr("Photo de chantier", "Site photo")} src={"data:image/jpeg;base64," + photo.image} />
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="absolute inset-0 h-full w-full" data-testid="photo-overlay"
        style={{ touchAction: drawing ? "none" : "auto", cursor: drawing ? "crosshair" : "auto" }}
        onPointerDown={start} onPointerMove={(e) => move(e, false)} onPointerUp={(e) => move(e, true)}
        onPointerCancel={() => { drag.current = null; preview(null); }}>
        {photo.marks.map((mark, i) => <Shape mark={mark} key={i} />)}
        {draft && <Shape mark={draft} />}
      </svg>
    </div>
    {readOnly ? <figcaption className="text-sm">{photo.caption}</figcaption> : <>
      <div className="flex flex-wrap gap-1">
        {[["box", "Cadre", "Box"], ["circle", "Cercle", "Circle"], ["line", "Trait", "Line"]].map(([key, fr, en]) =>
          <button key={key} type="button" className={button} aria-pressed={tool === key} data-testid={"mark-" + key}
            disabled={photo.marks.length >= 30} style={tool === key ? { background: "var(--org-accent)", color: "white" } : {}}
            onClick={() => toolSet(tool === key ? "" : key)}>{tr(fr, en)}</button>)}
        <button className={button} disabled={!photo.marks.length} onClick={() => patch({ marks: photo.marks.slice(0, -1) })}>{tr("Annuler le tracé", "Undo")}</button>
        <button className={button} onClick={() => window.confirm(tr("Retirer cette photo ?", "Remove this photo?")) && remove()}>{tr("Retirer", "Remove")}</button>
      </div>
      {drawing && <p className="text-xs">{tr("Faites glisser le doigt sur la photo.", "Drag across the photo.")}</p>}
      <input className="w-full rounded border bg-transparent p-2 text-sm" data-testid="photo-caption" maxLength={250}
        aria-label={tr("Légende et localisation", "Caption and location")} placeholder={tr("Légende et localisation", "Caption and location")} value={photo.caption}
        onChange={(e) => patch({ caption: e.target.value })} />
    </>}
  </figure>;
}

export default function SitePhotos({ target, photos, update, readOnly, lock }) {
  const { lang } = useLang();
  const tr = (a, b) => lang === "fr" ? a : b;
  const capture = useRef(null), picker = useRef(null);
  const attached = photos.map((photo, i) => ({ photo, i })).filter(({ photo }) => photo.target === target);
  async function add(e) {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file || readOnly || photos.length >= 12) return;
    lock(true);
    try {
      const image = await compress(file);
      update([...photos, { target, image, caption: "", marks: [] }]);
    } catch {
      toast.error(tr("Photo illisible ou trop lourde. Essayez JPEG ou PNG, 24 Mo maximum.", "Unreadable photo. Try JPEG or PNG up to 24 MB."));
    } finally { lock(false); }
  }
  if (readOnly && !attached.length) return null;
  return <div className="space-y-2" data-testid={"photos-" + target}>
    {attached.map(({ photo, i }) => <Photo key={i} photo={photo} tr={tr} readOnly={readOnly}
      patch={(patch) => update(photos.map((p, j) => i === j ? { ...p, ...patch } : p))}
      remove={() => update(photos.filter((_, j) => i !== j))} />)}
    {!readOnly && photos.length < 12 && <div className="flex flex-wrap gap-2">
      <input type="file" hidden ref={capture} capture="environment" accept="image/*" onChange={add} />
      <input type="file" hidden ref={picker} data-testid={"import-" + target} accept="image/jpeg,image/png,image/webp,image/heic,image/heif" onChange={add} />
      <button type="button" className={button} onClick={() => capture.current.click()}>{tr("Prendre une photo", "Take photo")}</button>
      <button type="button" className={button} onClick={() => picker.current.click()}>{tr("Importer une photo", "Upload a photo")}</button>
    </div>}
  </div>;
}
