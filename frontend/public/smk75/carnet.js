"use strict";
const by=id=>document.getElementById(id);
const query=new URLSearchParams(location.search);
const en=query.get("en")==="1",t=(a,b)=>en?b:a;
document.documentElement.lang=en?"en":"fr";
const ref="../smk65/";
const views=[
  ["facade",ref+"facade",t("Façade","Facade"),t("Terre rose et lumière rasante","Rose plaster in low sun"),
    t("Le grain de l’enduit et les reflets des baies nuancent les grands aplats. La végétation cadre le seuil et les arcades pleines.",
      "Mineral grain and glass reflections break up the plaster planes. Planting frames the entrance and blind arches."),
    t("Les 31 maillages de l’enveloppe gardent leurs 28 248 sommets. La caméra est identique à celle de P65.",
      "The 31 shell meshes keep all 28,248 vertices. The camera matches P65.")],
  ["foret",ref+"foret",t("Vasque","Basin"),t("Émail vert et pierre brute","Green glaze and raw stone"),
    t("La lumière des deux appliques se diffuse sur les carreaux irréguliers. Le bord adouci de la vasque contraste avec son flanc en pierre éclatée.",
      "The two sconces wash the uneven glazed tiles. The smooth basin rim contrasts with the chipped stone outside."),
    t("Variante A · Le meuble reprend une emprise de 550 × 430 mm. Voir l’élévation cotée dans l’onglet Détail A3.",
      "Option A · The vanity retains its 550 × 430 mm footprint. See the dimensioned A3 detail.")],
  ["grenat",ref+"grenat",t("Douche","Shower"),t("Reflets grenat","Garnet reflections"),
    t("Les émaux verticaux rencontrent un marbre clair. La robinetterie, le flexible et la tablette éclairée donnent l’échelle de la douche.",
      "Vertical glazed tiles meet light marble. The taps, hose and illuminated shelf give the shower its scale."),
    t("Variante B · Emprise de 850 × 850 mm. Le choix du grenat ou du vert s’applique à la pièce entière.",
      "Option B · 850 × 850 mm footprint. The garnet or green palette applies to the whole room.")],
  ["repas",ref+"repas",t("Repas","Dining"),t("Une vue dégagée","A clear sight line"),
    t("Les deux suspensions sont remontées. Un éclairage de plafond remplace la barre qui coupait la silhouette de la lampe du fond.",
      "Two raised pendants open up the view. A ceiling light replaces the bar that intersected the rear pendant."),
    t("À 1 280 × 800, la projection du diffuseur et du tableau passe de 31 px de chevauchement à 32 px de séparation.",
      "At 1280 × 800, the diffuser and artwork go from 31 px of overlap to 32 px of separation.")],
  ["bassin",ref+"bassin",t("Bassin","Pool"),t("La maison côté jardin","From the garden"),
    t("Le relief de l’eau, les bords de pierre et les plantations font apparaître les différentes profondeurs du jardin.",
      "Rippling water, coping and planting bring out the different depths of the garden."),
    t("Bassin de 6 × 2,8 m sur une parcelle fictive. Implantation et niveaux à vérifier, hors IFC.",
      "6 × 2.8 m concept pool on a fictional site. Verify placement and levels. Excluded from IFC.")],
  ["soir",null,t("Crépuscule","Twilight"),t("Après le coucher du soleil","After sunset"),
    t("La lumière indirecte souligne les retraits des arcades et la profondeur des embrasures. Les vitrages changent de teinte.",
      "Indirect lighting traces the recesses of the arches. The panes take on a warmer tone."),
    t("Cadrage de l’entrée. Vue complémentaire P75. Les points lumineux sont des propositions d’ambiance.",
      "Entrance camera. Additional P75 study with illustrative lighting.")],
  ["miroir","miroir65",t("Miroir 3D","3D mirror"),t("Un reflet dans la pièce","A room reflected"),
    t("Dans l’atelier, le miroir reflète la paroi opposée. Le reflet est recalculé après chaque déplacement de la caméra.",
      "The studio mirror reflects the opposite wall. The reflection is recalculated when the camera comes to rest."),
    t("Aperçu WebGL détaillé sur appareils compatibles. Le mode léger garde un reflet simplifié.",
      "Detailed WebGL preview on supported devices. Lite mode retains a simplified reflection."),"WebGL"],
  ["table","table65",t("Table 3D","3D dining"),t("Six places à l’écran","Six seats on screen"),
    t("L’aperçu interactif reprend les piétements tournés, les assises rembourrées, les suspensions et le tableau du séjour.",
      "The interactive preview includes turned table bases, upholstered chairs, pendants and the artwork."),
    t("Un support mural continu est requis pour le tableau. La position du tapis tient compte des portes.",
      "The artwork needs solid wall backing. Rug placement accounts for doors."),"WebGL"],
  ["eau","eau65",t("Eau 3D","3D water"),t("Le reflet du bassin","The pool reflection"),
    t("La surface combine la réflexion de la façade avec de légères ondulations et la couleur du fond.",
      "The water combines a reflected facade with small ripples and the colour of the pool floor."),
    t("Aperçu WebGL. Le reflet suit le point de vue à l’arrêt. Cette option ne modifie pas le modèle technique.",
      "WebGL preview. The reflection follows the stationary viewpoint. The technical model is unchanged."),"WebGL"],
  ["detail",null,t("Détail A3","A3 detail"),t("Du plan aux élévations","From plan to elevations"),
    t("Le plan du rez-de-chaussée repère les deux murs. Les élévations partielles montrent deux finitions alternatives et les hauteurs indicatives des équipements.",
      "The ground floor locates both walls. Partial elevations show two alternative finishes and indicative fixture heights."),
    t("Écart brut entre la vasque et le WC de 1 234 mm. La planche vectorielle est dans le dossier. À vérifier avant exécution.",
      "Unfinished gap of 1,234 mm between the basin and WC. See vector sheet in the archive. Verify before construction."),"A3"]
];
by("series").textContent=t("Maison R+2","Three-storey home")+"  /  P75";
by("language").textContent=t("EN","FR");
by("menu").setAttribute("aria-label",t("Vues de la maison","House views"));
by("prev").setAttribute("aria-label",t("Vue précédente","Previous view"));
by("next").setAttribute("aria-label",t("Vue suivante","Next view"));
by("foot").textContent=t("Maison fictive · Esquisse hors exécution · Calcul local, sans retouche IA.",
  "Fictional home · Concept study only · Rendered locally, without AI edits.");
by("both").textContent=t("Comparer","Compare");
by("large").textContent=t("Plein format","Full size")+" ↗";
let selected=0,mode=100,revision=0;
function move(value){
  const n=Number(value);
  by("frame").style.setProperty("--cut",n+"%");
  by("drag").value=by("slide").value=n;
  by("divider").hidden=n===0||n===100;
  const hasOld=!!views[selected][1];
  by("left").hidden=!hasOld||n<15;
  by("right").hidden=!hasOld||n>85;
  by("large").href=(n===0?views[selected][1]:views[selected][0])+".webp";
  if(hasOld)mode=n;
  for(const [id,flag] of [["now",n===100],["then",n===0],["both",n>0&&n<100]]){
    by(id).setAttribute("aria-pressed",String(flag));
  }
}
function select(index,write=true){
  selected=(index+views.length)%views.length;
  const [id,source,,title,desc,detail,kind="Cycles"]=views[selected];
  const token=++revision;
  by("load").hidden=false;
  by("load").textContent=t("Chargement…","Loading…");
  by("new").src=id+".webp";by("new").alt="P75 · "+title;
  by("old").hidden=by("buttons").hidden=by("slide").hidden=by("drag").hidden=!source;
  by("frame").style.aspectRatio=kind==="A3"?"1800/1273":"8/5";
  if(source){by("old").src=source+".webp";by("old").alt="P65 · "+title;}
  by("type").textContent=kind==="Cycles"?"Blender  /  Cycles":kind==="A3"?t("Planche  /  A3","Sheet  /  A3"):t("Aperçu  /  WebGL","Preview  /  WebGL");
  by("counter").textContent=String(selected+1).padStart(2,"0")+" / "+views.length;
  by("title").textContent=title;by("caption").textContent=desc;by("detail").textContent=detail;
  [...by("menu").children].forEach((b,j)=>b.setAttribute("aria-pressed",String(j===selected)));
  move(source?mode:100);
  if(write)location.hash=id;
  const alt=new URL(location.href);
  alt.hash=id;alt.searchParams.set("en",en?"0":"1");by("language").href=alt.href;
  Promise.all((source?["old","new"]:["new"]).map(key=>by(key).decode())).then(()=>{
    if(token===revision)by("load").hidden=true;
  },()=>{if(token===revision)by("load").textContent=t("Image indisponible. Rechargez la page.","Image unavailable. Reload the page.");});
}
if(query.has("embed"))document.body.classList.add("embedded");
for(const id of ["slide","drag"]){
  by(id).setAttribute("aria-label",t("Pourcentage visible de P75","Visible portion of P75"));
  by(id).oninput=e=>move(e.target.value);
}
by("then").onclick=()=>move(0);by("now").onclick=()=>move(100);by("both").onclick=()=>move(50);
by("prev").onclick=()=>select(selected-1);by("next").onclick=()=>select(selected+1);
views.forEach(([,,name],i)=>{const b=document.createElement("button");b.textContent=name;b.onclick=()=>select(i);by("menu").appendChild(b);});
function sync(){const i=Math.max(0,views.findIndex(v=>v[0]===location.hash.slice(1)));if(i!==selected||!revision)select(i,false);}
window.addEventListener("hashchange",sync);sync();
