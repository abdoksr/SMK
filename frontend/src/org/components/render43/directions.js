// Deliberately finite local vocabulary. A command only changes presentation;
// no free-form input is ever executed, sent to a service or applied to plan coordinates.
export const palette={
  bath:[["jade","Zellige forêt","Forest tile"],["wine","Zellige grenat","Garnet tile"]],
  facade:[["sand","Sable","Sand"],["ivory","Ivoire","Ivory"],["clay","Terre cuite","Terracotta"],["rose","Rose à arcades","Rose arches"]],
  floor:[["marble","Marbre","Marble"],["oak","Parquet","Oak"],["zellige","Zellige","Zellige"]],
  trim:[["bronze","Bronze","Bronze"],["black","Noir mat","Matte black"]],
  wood:[["cedar","Cèdre","Cedar"],["walnut","Noyer","Walnut"]],
  textile:[["olive","Olive","Olive"],["linen","Lin","Linen"],["rust","Rouille","Rust"],["ivoire","Ivoire et bordeaux","Ivory and burgundy"]],
  time:[["dawn","Matin","Morning"],["noon","Midi","Noon"],["honey","Heure dorée","Golden hour"],
    ["dusk","Crépuscule","Twilight"],["night","Nuit","Night"]],
  garden:[["riad","Riad","Riad"],["dry","Sec","Dry"],["none","Aucun","None"]]
};
const rules={
  bath:[/\b(foret|jade|forest)\b/,/\b(grenat|garnet)\b/],
  facade:[/\b(sable|sand|beige)\b/,/\b(ivoire|ivory|blanche?|white|creme)\b/,/\b(terre cuite|terra ?cotta|argile|clay|ocre)\b/,/\b(rose|arcades?)\b/],
  floor:[/\b(marbre|marble)\b/,/\b(parquet|chene|oak)\b/,/\bzellige\b/],
  wood:[/\b(cedre|cedar)\b/,/\b(noyer|walnut)\b/],
  textile:[/\bolive\b/,/\b(lin|linen)\b/,/\b(rouille|rust)\b/,/\b(bordeaux|burgundy)\b/],
  trim:[/\bbronze\b/,/\b(noire?s?|black)\b/],
  time:[/\b(aube|morning|matin|dawn|sunrise)\b/,/\b(midi|jour|noon|midday|daylight)\b/,
    /\b(doree?|soir|golden(?: hour)?|sunset|coucher du soleil)\b/,/\b(crepuscule|dusk|twilight|heure bleue)\b/,/\b(nuit|night|nocturne)\b/],
  garden:[/\b(riad|palmiers?|palms?|lush)\b/,/\b(sec|dry|desert|aride)\b/,/\b(sans (le )?jardin|sans vegetation|no garden|no plants|without garden)\b/]
};
export const styleChoices=[
  {fr:"Marrakech",en:"Marrakech",facade:"sand",wood:"cedar",floor:"marble",textile:"olive",garden:"riad",time:"honey",trim:"bronze"},
  {fr:"Atlas",en:"Atlas",facade:"clay",wood:"walnut",floor:"zellige",textile:"linen",garden:"dry",time:"dawn",trim:"black"},
  {fr:"Médina",en:"Medina",facade:"ivory",wood:"cedar",floor:"oak",textile:"rust",garden:"riad",time:"dusk",trim:"bronze"},
  {fr:"Studio SMK",en:"SMK Studio",facade:"sand",wood:"walnut",floor:"marble",textile:"ivoire",garden:"riad",time:"honey",trim:"bronze",azimuth:222},
  {fr:"Palmeraie",en:"Palm grove",facade:"rose",wood:"walnut",floor:"marble",textile:"ivoire",garden:"riad",time:"honey",trim:"bronze",azimuth:55,bath:"jade"},
  {fr:"Grenat",en:"Garnet",facade:"rose",wood:"walnut",floor:"marble",textile:"rust",garden:"dry",time:"dawn",trim:"black",azimuth:304,bath:"wine"}
];
export function direction(input){
  if(typeof input!=="string"||input.length>240)return null;
  const text=input.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
  if(/\b(ajout\w*|supprim\w*|modifi\w* (les|la|le) (plans?|murs?)|add|remove|deplac\w*|move|pas|not|fenetres?|windows?|murs?|walls?|etages?|balcon\w*|piscine|pool|dimensions?|hauteur)\b/.test(text))return null;
  const patch={};
  for(const [field,expressions] of Object.entries(rules)){
    const hits=expressions.map((re,i)=>re.test(text)?palette[field][i][0]:null).filter(Boolean);
    if(hits.length>1)return null;
    if(hits.length)patch[field]=hits[0];
  }
  if(/\b(sans mobilier|sans meubles|unfurnished|no furniture|without furniture)\b/.test(text))patch.furnished=false;
  else if(/\b(meuble|avec mobilier|furnished|with furniture)\b/.test(text))patch.furnished=true;
  return Object.keys(patch).length?patch:null;
}

export function describe(o,fr){
  return Object.entries(palette).map(([field,list])=>list.find(row=>row[0]===o[field])?.[fr?1:2])
    .concat(o.pool?(fr?"Bassin est":"East pool"):null)
    .concat(typeof o.furnished==="boolean"?o.furnished?(fr?"Meublé":"Furnished"):(fr?"Sans mobilier":"Unfurnished"):null)
    .filter(Boolean).join(" · ");
}
