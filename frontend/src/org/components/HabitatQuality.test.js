import { act } from "react";
import { createRoot } from "react-dom/client";
import { HabitatQuality } from "./HabitatQuality";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const study = {
  version:1, exposed:[], bedrooms:2, unbuffered:[],
  daylight:[{room:"Chambre 1", percentage:76, direct:true}],
  through_air:{state:"doors",facades:["north","south"],path:["Séjour","Entrée","Cuisine"]},
};

function view(variants, fr=true) {
  const container=document.createElement("div");
  const root=createRoot(container);
  act(()=>root.render(<HabitatQuality variants={variants} index={0} fr={fr}/>));
  const text=container.textContent;
  act(()=>root.unmount());
  return text;
}

test("legacy proposals never acquire invented comfort measurements",()=>{
  expect(view([{}])).toBe("");
});

test("shows measured area samples, conditional ventilation and a more private option",()=>{
  const exposed=[{room:"Chambre 1",kind:"bed",sources:["entry"]}];
  const text=view([{comfort_study:{...study,exposed}},{comfort_study:study}]);
  expect(text).toContain("Chambre 1 · 76 %");
  expect(text).toContain("Portes à ouvrir · nord / sud");
  expect(text).toContain("visible depuis l’entrée");
  expect(text).toContain("variante 2");
});

test("English distinguishes a lack of windows from a measured zero and reports the actual move",()=>{
  const text=view([{comfort_study:{...study,daylight:[{room:"Kitchen",direct:false}]},
    coordination:{privacy_adjustment:{checked:true,before:[{}],after:[],detail:"Door 3 shifted."}}}],false);
  expect(text).toContain("Door 3 shifted.");
  expect(text).toContain("1 → 0");
  expect(text).toContain("Kitchen · no dedicated window");
  expect(text).not.toContain("0 %");
});
