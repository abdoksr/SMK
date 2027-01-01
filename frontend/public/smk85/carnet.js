"use strict";
const by=id=>document.getElementById(id);
const query=new URLSearchParams(location.search);
const en=query.get("en")==="1",t=(a,b)=>en?b:a;
document.documentElement.lang=en?"en":"fr";
const ref="../smk75/";
const views=[
  ["facade",t("Façade","Facade"),t("La chaux à la lumière du soir","Lime plaster in low sunlight"),
    t("Une lumière rasante révèle le grain de l’enduit rose. Les palmes se détachent sur le mur et les vitrages reflètent le jardin.",
      "Low light traces the grain of the rose plaster. Palms cast shadows across the facade and garden reflections appear in the glazing."),
    t("Même enveloppe et même caméra. Les grandes arcades en relief sont pleines. Voir la façade nord sans habillage sur la planche A3.",
      "Same shell and camera. The large relief arches are blind. See the north elevation without decorative finishes on the A3 sheet.")],
  ["foret",t("Vasque","Basin"),t("Un second plan dans le miroir","Depth in the mirror"),
    t("Le miroir reflète désormais une niche claire, du noyer et du linge. Ces éléments ont été modélisés sur la paroi opposée.",
      "The mirror now reflects a pale niche, walnut and folded linen. These elements are modelled on the opposite wall."),
    t("L’émail vert et les appliques en laiton encadrent une vasque en pierre brute. Variante de finition à valider avec le studio.",
      "Green glaze and brass sconces frame a raw stone basin. Finishes subject to studio review.")],
  ["grenat",t("Douche","Shower"),t("Marbre clair et grenat","Pale marble and garnet"),
    t("Veines obliques du marbre, joints verticaux et ligne d’ombre sous la tablette donnent des repères d’échelle.",
      "Oblique marble veins, vertical joints and the shadow under the shelf give a sense of scale."),
    t("Autre finition de la même salle d’eau. L’emprise de la douche reste de 850 × 850 mm. Les réseaux sont à étudier.",
      "Alternative finish for the same bathroom. The shower footprint remains 850 × 850 mm. Services to be checked.")],
  ["repas",t("Repas","Dining"),t("Autour de la table","Around the table"),
    t("Le jour traverse le voile. Les détails de la table, des sièges et des textiles donnent plus de relief au premier plan.",
      "Daylight filters through the sheer curtain. The table setting, upholstery and textiles add depth in the foreground."),
    t("Même groupe de six places. Le mobilier reste une proposition d’aménagement et peut être masqué dans la maquette de l’atelier.",
      "Same six seats. The furniture layout is illustrative and can be hidden in the studio model.")],
  ["bassin",t("Bassin","Pool"),t("De la terrasse à l’eau","From terrace to water"),
    t("La lumière se fragmente sur les ondulations du bassin. Les feuillages de différentes hauteurs accompagnent le chemin vers l’entrée.",
      "Light breaks across the ripples. Varied planting heights frame the path to the entrance."),
    t("Bassin d’intention de 6 × 2,8 m, hors IFC. La lumière sur le fond est simulée par un motif procédural.",
      "6 × 2.8 m concept pool, excluded from IFC. A procedural pattern approximates the light on the pool floor.")],
  ["soir",t("Crépuscule","Twilight"),t("L’entrée à l’heure bleue","Entrance at blue hour"),
    t("Les ouvertures éclairées, les retraits des arcs et le seuil donnent trois profondeurs à la façade.",
      "Lit openings, recessed arches and the threshold give the facade three layers of depth."),
    t("Ambiance indicative. L’étude du luminaire et de son implantation reste à faire.",
      "Concept lighting only. Fixtures and positions require a separate study.")],
  ["etages",t("Étages","Floors"),t("La maison ouverte","Open floor model"),
    t("Suivez le séjour et son espace repas, puis les chambres à l’étage. Les murs sont coupés à 1,25 m au-dessus de chaque plancher.",
      "Explore the living and dining area, then the bedrooms upstairs. Walls are cut at 1.25 m above each floor."),
    t("Trois vues issues de la même maquette. La rotation et le zoom sont disponibles dans l’atelier du projet.",
      "Three views from a single model. Rotate and zoom in the project studio."),
    [["etage0",t("RDC","Ground")],["etage1","R+1"],["etage2","R+2"]]],
  ["coupe-a",t("Coupe A","Cut A"),t("La montée de l’escalier","Following the stair"),
    t("Regard vers l’est. La première coupe passe par la première volée. Déplacez le plan de coupe pour faire apparaître les pièces derrière l’escalier.",
      "Looking east. The first cut follows the lower flight. Move across the house to reveal the rooms beyond the stair."),
    t("Distances depuis le mur ouest. La position à 700 mm correspond à la coupe A–A du PDF. Les faces coupées apparaissent en brun.",
      "Measured from the west wall. 700 mm matches section A–A in the PDF. Cut faces are brown."),
    [[ "x0","700 mm"],["x1","3 180 mm"],["x2","5 830 mm"],["x3","9 010 mm"]]],
  ["coupe-b",t("Coupe B","Cut B"),t("À travers les trois niveaux","Across three storeys"),
    t("Regard vers le nord. La coupe à 4 400 mm traverse la circulation et montre les portes qui distribuent les pièces.",
      "Looking north. At 4,400 mm the section crosses the corridor and shows the doors to each room."),
    t("Distances depuis le mur sud. La maquette montre un mobilier simplifié. La planche B–B donne les niveaux et les cotes.",
      "Measured from the south wall. Furniture is simplified. See B–B for elevations and dimensions."),
    [["y0","1 496 mm"],["y1","2 640 mm"],["y2","4 400 mm"],["y3","6 820 mm"]]],
  ["passages",t("Passages","Paths"),t("De l’entrée à la salle d’eau","From entry to bathroom"),
    t("Le vert indique où le centre d’un gabarit carré peut aller depuis l’entrée. Quand la salle d’eau est atteinte, le trait clair indique le parcours.",
      "Green shows where the centre of a square can move from the entrance. When the bathroom can be reached, a pale line shows the grid path."),
    t("Pas de 5 cm, portes ouvertes et meubles en place. Simulation en plan, sans vérification de l’accessibilité.",
      "5 cm grid, doors open, furniture in place. Plan study only, without an accessibility assessment."),
    [["passage600","60 cm"],["passage750","75 cm"],["passage900","90 cm"]]],
  ["variante",t("Variante 95","95 cm option"),t("Deux portes décalées","Two doors moved"),
    t("Dans cette variante, les passages libres de 95 cm laissent le gabarit de 90 cm rejoindre les 19 zones depuis leur entrée ou palier. Chaque niveau est testé séparément.",
      "With 95 cm clear openings, the 90 cm square reaches all 19 zones from each floor’s entrance or landing. Storeys are tested individually."),
    t("Au R+2, les portes du bureau et de la salle d’eau se déplacent de 23 cm vers l’est. La largeur cumulée de vis-à-vis des portes passe de 205 à 0 mm. Surface des pièces inchangée. À valider.",
      "Two second-floor doors shift 23 cm east. Opposite clear doorway overlap drops from 205 to 0 mm. Room areas remain unchanged. Review required."),
    [["variante",t("RDC","Ground")],["variante2","R+2"]]],
  ["profils",t("Dessins A3","A3 sheets"),t("Deux coupes et deux façades","Two sections and two elevations"),
    t("Les axes des coupes et les baies proviennent de la maquette. Les deux façades représentent les percements du gros œuvre.",
      "Section planes and openings come from the model. The two elevations show the openings in the shell."),
    t("Téléchargez les quatre feuilles vectorielles. Imprimez le PDF sur papier A3 à 100 % pour conserver l’échelle de 1/50.",
      "Download the four vector sheets. Print the PDF on A3 at 100% to preserve 1:50 scale."),
    [["profil1","A–A"],["profil2","B–B"],["profil3",t("Nord","North")],["profil4",t("Sud","South")]]]
];
by("series").textContent=t("Maison R+2","Three-storey home")+"  /  P85";
by("language").textContent=t("EN","FR");
by("menu").setAttribute("aria-label",t("Vues de la maison","House views"));
by("prev").setAttribute("aria-label",t("Vue précédente","Previous view"));
by("next").setAttribute("aria-label",t("Vue suivante","Next view"));
by("foot").textContent=t("Maison fictive · Esquisse hors exécution · Calcul local, sans retouche IA.",
  "Fictional home · Concept study only · Rendered locally, without AI edits.");
by("both").textContent=t("Comparer","Compare");
by("large").textContent=t("Plein format","Full size")+" ↗";
let selected=-1, variant=0,mode=100,revision=0;
function move(value){
  const n=Number(value);
  by("frame").style.setProperty("--cut",n+"%");
  by("drag").value=by("slide").value=n;
  by("divider").hidden=n===0||n===100;
  const [id,,,,,list]=views[selected];
  by("left").hidden=!!list||n<15;
  by("right").hidden=!!list||n>85;
  by("large").href=(list?list[variant][0]:(n===0?ref:"")+id)+".webp";
  if(!list)mode=n;
  for(const [key,flag] of [["now",n===100],["then",n===0],["both",n>0&&n<100]]){
    by(key).setAttribute("aria-pressed",String(flag));
  }
}
function select(index,choice,write=true){
  const previous=selected;
  selected=(index+views.length)%views.length;
  const [id,,title,desc,detail,list]=views[selected];
  variant=list?.[choice]?choice:id==="coupe-b"?2:0;
  const token=++revision;
  by("load").hidden=false;
  by("load").textContent=t("Chargement…","Loading…");
  by("new").src=(list?list[variant][0]:id)+".webp";
  by("new").alt="P85 · "+title+(list?" · "+list[variant][1]:"");
  by("old").hidden=by("buttons").hidden=by("slide").hidden=by("drag").hidden=!!list;
  by("vector").hidden=!["coupe-a","coupe-b","profils"].includes(id);
  by("frame").style.aspectRatio=id==="profils"?"1800/1273":"8/5";
  if(!list){by("old").src=ref+id+".webp";by("old").alt="P75 · "+title;}
  by("variants").hidden=!list;
  by("variants").setAttribute("aria-label",t("Variantes","Variants"));
  if(previous!==selected){
    by("variants").replaceChildren();
    list?.forEach(([,s],j)=>{
      const b=document.createElement("button");b.textContent=s;
      b.onclick=()=>select(selected,j);by("variants").appendChild(b);
    });
  }
  [...by("variants").children].forEach((b,j)=>b.setAttribute("aria-pressed",String(j===variant)));
  by("type").textContent=!list?"Blender  /  Cycles":id==="profils"?t("Planche  /  A3","Sheet  /  A3"):t("Étude  /  WebGL","Study  /  WebGL");
  by("counter").textContent=String(selected+1).padStart(2,"0")+" / "+views.length;
  by("title").textContent=title;by("caption").textContent=desc;by("detail").textContent=detail;
  if(id==="variante"){
    by("type").textContent=variant?t("R+2   /   Vers la salle d’eau · 10,15 m","Level 2   /   To bathroom · 10.15 m"):t("RDC   /   Vers la salle d’eau · 11,65 m","Ground   /   To bathroom · 11.65 m");
  }
  if(id==="passages"){
    const label=variant===2?t("1 zone sur 6. Les portes intérieures de 80 cm bloquent le passage.","1 zone out of 6. The 80 cm internal openings block this size."):
      t("6 zones sur 6. Parcours de "+(variant?"11,50":"11,40")+" m vers la salle d’eau.","6 zones out of 6. Grid path of "+(variant?"11.50":"11.40")+" m to the bathroom.");
    by("detail").textContent=label+" "+detail;
  }
  [...by("menu").children].forEach((b,j)=>b.setAttribute("aria-pressed",String(j===selected)));
  move(list?100:mode);
  const suffix=id+(list&&variant!==(id==="coupe-b"?2:0)?"-"+variant:"");
  if(write)location.hash=suffix;
  const alt=new URL(location.href);
  alt.hash=suffix;alt.searchParams.set("en",en?"0":"1");by("language").href=alt.href;
  Promise.all((list?["new"]:["old","new"]).map(key=>by(key).decode())).then(()=>{
    if(token===revision)by("load").hidden=true;
  },()=>{if(token===revision)by("load").textContent=t("Image indisponible. Rechargez la page.","Image unavailable. Reload the page.");});
}
if(query.has("embed"))document.body.classList.add("embedded");
for(const id of ["slide","drag"]){
  by(id).setAttribute("aria-label",t("Pourcentage visible de P85","Visible portion of P85"));
  by(id).oninput=e=>move(e.target.value);
}
by("then").onclick=()=>move(0);by("now").onclick=()=>move(100);by("both").onclick=()=>move(50);
by("prev").onclick=()=>select(selected-1);by("next").onclick=()=>select(selected+1);
views.forEach(([,name],i)=>{const b=document.createElement("button");b.textContent=name;b.onclick=()=>select(i);by("menu").appendChild(b);});
function sync(){
  const raw=location.hash.slice(1),key=raw.replace(/-[0-9]$/,"");
  const i=Math.max(0,views.findIndex(v=>v[0]===key));
  const v=raw===key?(key==="coupe-b"?2:0):Number(raw.slice(-1));
  if(i!==selected||v!==variant)select(i,v,false);
}
window.addEventListener("hashchange",sync);sync();
