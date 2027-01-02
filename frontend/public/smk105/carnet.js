const views = [
  [
    ["droite","Gonds à droite","R+1  /  PORTE N1-P06","La vasque reste visible",
     "La porte ouverte dégage la vue sur la vasque. Le débattement reste à 33,6 cm du premier équipement. Ce pivot est conservé sur les plans du dossier.",
     "Choix du dossier · côté poussant",
     ["Distance au mobilier","336 mm"],["Passage libre","80 cm"],["Collision","Aucune"]],
    ["gauche","Gonds à gauche","R+1  /  PORTE N1-P06","La porte masque la vasque",
     "Aucun équipement ne gêne le débattement. Le vantail coupe toutefois la ligne de vue entre le seuil et la vasque. Le contrôle signale le pivot et la vue à revoir.",
     "Variante de test · côté poussant",
     ["Distance au mobilier","121 mm"],["Passage libre","80 cm"],["Collision","Aucune"]]
  ],
  [["M0","","01  /  REZ-DE-CHAUSSÉE","Entrée au nord",
    "Le séjour et la cuisine ouverte occupent la façade sud. Le dégagement reste aligné avec les paliers des étages. Retrouvez les surfaces par pièce dans le tableau.",
    "Repérage sans échelle · RDC",["Cotes vérifiées","28"],["Largeur du couloir","1,20 m"],["Séjour","26,67 m²"]]],
  [["M1","","02  /  PREMIER ÉTAGE","Trois chambres et un bureau",
    "La salle de bain porte le repère 05. La porte pivote à droite. Les cotes X et Y sont mesurées à l’intérieur des pièces.",
    "Repérage sans échelle · R+1",["Cotes vérifiées","31"],["Chambre parentale","14,09 m²"],["Dressing","5,01 m²"]]],
  [["M2","","03  /  DEUXIÈME ÉTAGE","Le dernier niveau",
    "Le tableau distingue la surface demandée de la surface calculée. Le total utile exclut la trémie. Les tirets signalent les surfaces automatiques.",
    "Repérage sans échelle · R+2",["Cotes vérifiées","27"],["Largeur du palier","1,20 m"],["Placard de chambre","55 cm"]]],
  [
    ["coupe","Coupe P105","RDC  /  SALLE D’EAU","Une vue d’ensemble",
     "Le plan de coupe masque le mur d’entrée. La caméra recule de 46 cm pour montrer la cuvette entière, les appliques et le miroir. La pièce conserve ses dimensions.",
     "Coupe perspective · rendu de conception",["Caméra","Hors de la pièce"],["Douche","207,4 × 90 cm"],["Accès central","90 cm"]],
    ["seuil","Seuil P95","RDC  /  SALLE D’EAU","Depuis la porte",
     "Cette vue à hauteur de regard est conservée. Le cadrage serré coupe le bas de la cuvette et le haut de l’applique. La coupe complète cette vue pour examiner les équipements.",
     "Vue immersive · rendu de conception",["Caméra","Au seuil"],["Douche","207,4 × 90 cm"],["Accès central","90 cm"]]
  ]
];
const id=key=>document.getElementById(key);
const tabs=Array.from(document.querySelectorAll("nav button"));
let current=0;
function view(index,option=0){
  current=index;
  const [file,,tag,title,note,caption,...items]=views[index][option];
  tabs.forEach((b,i)=>b.setAttribute("aria-pressed",i===index));
  id("switch").hidden=views[index].length<2;
  for(const [i,name] of ["a","b"].entries()){
    id(name).textContent=views[index][i]?.[1]||"";
    id(name).setAttribute("aria-pressed",option===i);
  }
  id("number").textContent=tag;
  id("title").textContent=title;
  id("note").textContent=note;
  id("caption").textContent=caption;
  id("frame").className=index===4?"photo":index===0?"":"sheet";
  id("photo").alt=tag+" · "+title;
  id("photo").src=file+".webp";
  id("open").href=file+".webp";
  id("values").replaceChildren(...items.map(([t,d])=>{
    const row=document.createElement("div");
    for(const [name,value] of [["dt",t],["dd",d]]){
      const elt=document.createElement(name);elt.textContent=value;row.append(elt);
    }
    return row;
  }));
}
tabs.forEach((btn,i)=>btn.addEventListener("click",()=>view(i)));
id("a").onclick=()=>view(current,0);
id("b").onclick=()=>view(current,1);
view(0);
