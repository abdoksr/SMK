const views = [
  ["etage@-0", "Le dégagement central",
   "Le couloir s’élargit sans déplacer les façades. Sur trois niveaux, les pièces cèdent 5,16 m² à la circulation.",
   ["Largeur du couloir","1,03 → 1,20 m"],["Séjour","27,88 → 26,67 m²"],["Cuisine","Ouverte"]],
  ["etage@-1", "La porte de la salle d’eau",
   "En arrivant du couloir, la porte pivote à droite. Le vantail ouvert laisse la vasque visible sur la gauche. Les lits s’adossent aux murs pleins.",
   ["Pivot de la porte N1-P06","Gauche → droite"],["Baies des chambres","90 cm"],["Passage libre","80 cm"]],
  ["etage@-2", "Le dernier niveau",
   "Le palier reste aligné avec ceux des étages inférieurs. La profondeur du placard est ajustée pour préserver le passage devant le lit.",
   ["Largeur du palier","1,03 → 1,20 m"],["Chambre 4","Mur plein en tête de lit"],["Salle d’eau","Douche au fond"]],
  ["bain@-0", "La salle d’eau du RDC",
   "La cuvette pivote et s’adosse au mur de droite. Deux vitrages fixes délimitent la douche. Le passage se fait au centre. Les élévations illustrent deux finitions possibles.",
   ["Douche initiale","85 × 85 cm"],["Nouvelle douche","207,4 × 90 cm"],["Accès central","90 cm"]],
  ["seuil@", "Depuis le seuil",
   "La vasque et son miroir occupent le mur de gauche. À droite, le réservoir touche le mur. Le même cadrage et la même lumière permettent de comparer les volumes.",
   ["Finition étudiée","Zellige vert et laiton"],["Entre vasque et WC","97,4 cm"],["Hauteur de vue","1,29 m"]]
];
const id = key => document.getElementById(key);
const tabs = Array.from(document.querySelectorAll("nav button"));
const range = document.querySelector("input");
const frame = id("frame");
function slide(val) {
  range.value = val;
  const left = Number(range.value);
  frame.style.setProperty("--pos", left+"%");
  id("line").hidden = left===0 || left===100;
  id("old").setAttribute("aria-pressed",left===100);
  id("new").setAttribute("aria-pressed",left===0);
  range.setAttribute("aria-valuetext",left+" % avant, "+(100-left)+" % après");
  const version=left>50?"85":"95";
  id("open").href=id(version==="85"?"before":"after").src;
  id("open").textContent="Agrandir P"+version+"";
}
function change(i) {
  const [file,title,note,...rows]=views[i];
  for(const [el,v] of [["before",85],["after",95]]){
    id(el).src=file.replace("@",v)+".webp";
    id(el).alt=tabs[i].textContent+", P"+v;
  }
  tabs.forEach((b,j)=>b.setAttribute("aria-pressed",j===i));
  id("number").textContent="0"+(i+1)+" / 05";
  id("title").textContent=title;
  id("note").textContent=note;
  id("values").replaceChildren(...rows.map(([t,d])=>{
    const row=document.createElement("div");
    for(const [tag,value] of [["dt",t],["dd",d]]){
      const elt=document.createElement(tag);elt.textContent=value;row.append(elt);
    }
    return row;
  }));
  slide(0);
}
function drag(e){
  const box=frame.getBoundingClientRect();
  slide(Math.round(100*(e.clientX-box.left)/box.width));
}
frame.addEventListener("pointerdown",e=>{frame.setPointerCapture(e.pointerId);drag(e)});
frame.addEventListener("pointermove",e=>{if(frame.hasPointerCapture(e.pointerId))drag(e)});
tabs.forEach((btn,i)=>btn.addEventListener("click",()=>change(i)));
range.addEventListener("input",()=>slide(range.value));
id("old").onclick=()=>slide(100);
id("new").onclick=()=>slide(0);
change(0);
