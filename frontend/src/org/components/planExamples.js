// Editable briefs only. Every example takes the usual analysis, feasibility
// and confirmation path. No coordinates or precomputed results are embedded.
export function planExamples(fr, studio) {
  const tr = (a,b) => fr ? a : b;
  const home = tr(
    ["Entrée", "Séjour", "Cuisine", "Chambre parentale", "Chambre 2", "Chambre 3", "Salle de bain", "WC", "Dégagement"],
    ["Entry", "Living room", "Kitchen", "Master bedroom", "Bedroom 2", "Bedroom 3", "Bathroom", "WC", "Corridor"]);
  const office = tr(
    ["Accueil", "Bureau 1", "Bureau 2", "Salle de réunion", "WC", "Dégagement"],
    ["Reception", "Office 1", "Office 2", "Meeting room", "WC", "Corridor"]);
  const day = tr(
    ["Entrée au nord.", "Séjour au sud.", "Cuisine ouverte sur le séjour.", "Chaque chambre a un accès par le dégagement."],
    ["Entry facing north.", "Living room facing south.", "Kitchen open to the living room.", "Each bedroom accessed from the corridor."]);
  function brief(title, dimensions, rooms, areas, constraints, shape="") {
    return [
      title,
      tr("Enveloppe extérieure ","Building footprint ")+dimensions+" m."+shape,
      tr("Murs extérieurs 25 cm. Cloisons 10 cm.","Exterior walls 25 cm. Partitions 10 cm."),
      tr("Programme","Rooms"),
      ...rooms.map((name,i)=>"- "+name+" : "+areas[i]+" m²"),
      tr("Contraintes","Constraints"),
      ...constraints.map(c=>"- "+c),
    ].join("\n");
  }
  return [
    {id:"dialogue",label:tr("Studio à compléter","Studio with missing details"),
      text:studio.replace(tr(" Cloisons 10 cm."," Partitions 10 cm."),"")},
    {id:"interior",label:tr("Aménagement intérieur","Interior fit-out"),
      text:tr("Aménagement intérieur. ","Interior fit-out. ")+studio},
    {id:"office",label:tr("Cabinet professionnel","Professional office"),
      text:brief(tr("Cabinet professionnel de plain-pied.","Single-storey professional office."),
        "11 × 8.5",office,[12,18,16,20,4,10],[tr("Accueil au nord.","Reception facing north.")])},
    {id:"patio",label:tr("Villa avec patio","Courtyard villa"),
      text:brief(tr("Villa de plain-pied.","Single-storey villa."),
        "12 × 12",[...home,"Patio"],[5,30,13,16,13,12,8,3,12,16],
        [...day,tr("Patio central à ciel ouvert.","Central open-air patio.")])},
    {id:"villa",label:tr("Villa de plain-pied","Single-storey villa"),
      text:brief(tr("Villa de plain-pied.","Single-storey villa."),
        "15 × 12",home,[9,44,18,24,18,17,10,4,18],day)},
    ...["L","U"].map(shape => ({
      id:shape, label:tr("Maison en "+shape,shape+"-shaped house"),
      text:brief(tr("Maison de plain-pied.","Single-storey house."), "11 × 9",
        [...home.slice(0,3),tr("Chambre 1","Bedroom 1"),home[4],...home.slice(6)],
        [5,shape==="L" ? 18 : 19,9,14,12,6,4,10],day,
        tr(" Forme en "+shape+". Retrait de 3 × 2 m."," "+shape+"-shaped. Notch of 3 × 2 m.")),
    })),
    {id:"levels",label:tr("R+1 · programme par niveau","Two storeys · room schedule"),
      text:tr("Maison R+1.\nRDC : Entrée 4 m², séjour 25 m², cuisine 10 m².\nR+1 :\n- Chambre 1 : 14 m²\n- Chambre 2 : 12 m²\n- Salle de bain : 5 m².",
        "House with 2 storeys.\nGround floor: Entry 4 m², living room 25 m², kitchen 10 m².\nFloor 1:\n- Bedroom 1: 14 m²\n- Bedroom 2: 12 m²\n- Bathroom: 5 m².")},
  ];
}
