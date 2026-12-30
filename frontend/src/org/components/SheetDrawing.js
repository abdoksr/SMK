import { useLayoutEffect, useRef, useState } from "react";

const border = { borderColor:"var(--org-border)" };

// SVG is an image, never HTML inserted into the application's DOM.
function useSheetImage(svg) {
  const [image,setImage] = useState();
  useLayoutEffect(()=>{
    const url = URL.createObjectURL(new Blob([svg],{type:"image/svg+xml"}));
    setImage(url);
    return ()=>URL.revokeObjectURL(url);
  },[svg]);
  return image;
}

// The engine supplies a crop in A3 paper coordinates for the plan view.
export function SheetDetail({ svg, view }) {
  const image = useSheetImage(svg);
  return <svg viewBox={view.join(" ")} className="h-20 w-auto shrink-0 rounded bg-white sm:h-28 sm:self-center" aria-hidden="true">
    {image && <image href={image} width="420" height="297"/>}
  </svg>;
}

export default function SheetDrawing({ svg, label, tr, zoomId="guide-zoom" }) {
  const image = useSheetImage(svg);
  const [zoomed,zoom] = useState(false);
  const viewport = useRef(null);
  // Start on the drawing, not the blank top-left print margin. The title
  // block occupies the right side of the sheet and stays within reach.
  useLayoutEffect(()=>{
    const el = viewport.current;
    if (!el || !zoomed) return;
    el.scrollLeft = Math.max(0,el.scrollWidth*.33-el.clientWidth/2);
    el.scrollTop = Math.max(0,(el.scrollHeight-el.clientHeight)/2);
  },[zoomed]);
  return <>
    <div ref={viewport} className="min-w-0 overflow-auto rounded-lg border bg-white" style={{...border,maxHeight:zoomed ? "75vh" : undefined}}>
      {image && <img src={image} width="1260" height="891" className={zoomed ? "h-auto w-[1600px] max-w-none" : "h-auto w-full"} alt={label}/>}
    </div>
    <button type="button" className="min-h-9 text-xs underline underline-offset-4" data-testid={zoomId}
      aria-pressed={zoomed} onClick={()=>zoom(!zoomed)}>
      {zoomed ? tr("Afficher la planche entière","Fit sheet") : tr("Agrandir la planche","Enlarge sheet")}
    </button>
  </>;
}
