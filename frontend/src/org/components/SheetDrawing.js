import { useEffect, useState } from "react";

const border = { borderColor:"var(--org-border)" };

// SVG is an image, never HTML inserted into the application's DOM.
function useSheetImage(svg) {
  const [image,setImage] = useState();
  useEffect(()=>{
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
  return <>
    <div className="overflow-auto rounded-lg border bg-white" style={{...border,maxHeight:zoomed ? "75vh" : undefined}}>
      <img src={image} className={zoomed ? "w-[1600px] max-w-none" : "w-full"} alt={label}/>
    </div>
    <button type="button" className="text-xs underline underline-offset-4" data-testid={zoomId}
      aria-pressed={zoomed} onClick={()=>zoom(!zoomed)}>
      {zoomed ? tr("Afficher la planche entière","Fit sheet") : tr("Agrandir pour lire les cotes","Enlarge to read dimensions")}
    </button>
  </>;
}
