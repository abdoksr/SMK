// Decode a local RGB/RGBA PNG into a fresh canvas. Keep a JPEG copy for the
// private presentation, never the original metadata or the source filename.
export function plateSize(bytes){
  const header=new DataView(bytes);
  if(header.byteLength<33||header.getUint32(0)!==0x89504e47||header.getUint32(4)!==0x0d0a1a0a||
    header.getUint32(8)!==13||header.getUint32(12)!==0x49484452)throw Error("PNG");
  const width=header.getUint32(16),height=header.getUint32(20);
  if(width<320||width>4096||Math.abs(height-width*.625)>1)throw Error("size");
  return {width,height};
}
export async function importPlate(file){
  if(!file||file.size>32*1024*1024)throw Error("file");
  const size=plateSize(await file.slice(0,33).arrayBuffer());
  const image=new Image(),src=URL.createObjectURL(file);
  try{
    image.src=src;
    await image.decode();
    if(image.naturalWidth!==size.width||image.naturalHeight!==size.height)throw Error("size");
    const canvas=document.createElement("canvas");
    canvas.width=Math.min(size.width,window.innerWidth<740?1536:2560);
    canvas.height=Math.round(size.height*canvas.width/size.width);
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="#fff";
    ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(image,0,0,canvas.width,canvas.height);
    const result=canvas.toDataURL("image/jpeg",.95);
    if(!result.startsWith("data:image/jpeg;base64,"))throw Error("jpeg");
    return result;
  }finally{URL.revokeObjectURL(src);}
}

// A local drafting aid only. Neither the view nor this text is submitted.
export function finishBrief(fr,style){
  const time={
    dawn:["matin","morning"],noon:["midi","noon"],honey:["fin d’après-midi","late afternoon"],
    dusk:["crépuscule","twilight"],night:["nuit","night"]
  }[style.time][fr?0:1];
  const notes=fr?
    `Produis une unique photographie d’architecture 16:10 à partir de cette perspective validée d’un projet marocain. Finition photographique uniquement. Garde le cadrage pixel pour pixel, la hauteur de caméra, les verticales, la focale, les dimensions, toutes les ouvertures et leurs allèges. Conserve le nombre, l’emplacement et les proportions de chaque meuble et objet. Aucun ajout, aucune suppression, aucun texte, logo ou personnage.

Respecte les couleurs et les finitions de la vue. Si ces matières sont présentes, affine la trame du lin, les coutures, les plis et le poids des coussins, les fibres du tapis, les pores de la pierre, le veinage du bois et les légères irrégularités des reflets du zellige. Préserve toute la géométrie de la menuiserie, des niches, du plafond et des luminaires.

Ambiance de ${time}. Respecte la direction des ombres. Donne de la profondeur aux embrasures, nuance la lumière réfléchie et les ombres au contact du sol. Restitue une exposition photographique naturelle, des hautes lumières retenues et un extérieur réaliste aux emplacements existants. Garde le dessin du projet strictement identique.`:
    `Produce one 16:10 editorial architectural photograph based on this approved Moroccan project perspective. Photographic finishing only. Keep the exact framing, eye height, verticals, lens, dimensions, all openings and sill heights, the position, size and number of pieces of furniture and accessories. Do not add or remove anything. No text, logos or people.

Keep existing colours and finishes. Where present, refine the linen weave, seams, folds, cushion weight, rug fibres, stone pores, wood grain and subtle individual zellige reflections. Preserve all joinery, niches, ceiling geometry and fixtures.

Maintain the ${time} lighting and shadow directions. Add realistic reveal depth, indirect bounce, soft contact shadows, restrained highlights and natural detail in the existing outdoor view. Maintain the exact project design.`;
  const exterior=["entry","street","sky","back"].includes(style.view);
  const focus=exterior?(fr?"Conserve exactement les arcs pleins, les vitrages, les accès et les refends. Ne transforme aucune niche en baie. Ne déplace ni le chemin ni les arbres.":"Preserve blind arches, glazing, access, walls, trees and paths. Never turn a recess into a window."):
    (fr?"Préserve les joints du carrelage, les reflets des miroirs et les positions de plomberie.":"Preserve grout lines, mirror reflections and plumbing positions.");
  return new Blob(["\uFEFF",notes,"\n\n",focus," PNG · 1600 × 1000 px."],{type:"text/plain;charset=utf-8"});
}
