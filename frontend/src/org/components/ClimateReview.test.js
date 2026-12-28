import { act } from "react";
import { createRoot } from "react-dom/client";
import ClimateReview, { section } from "./ClimateReview";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const summary = {rooms:1,direct_window:1,dual_direct:0,dual_open:0,dual_door:1,dual_total:1,landing_bays:1};
const diagnostics = {summary,plane_mm:800,head_mm:2100,
  landings:[{level:"R+1",width_mm:900}],
  rooms:[{main:true,level:"R+1",cell:3,room:"Chambre",elevation_mm:3000,visible:40,samples:49,max_ray_mm:4312,
    path:{kind:"door",start:"street",end:"court",doors:1,via:["Palier"]},
    bays:[{side:"street",orientation:null,width_mm:1550,reveal_mm:200,mask:null}]}]};
const a = {label:"A",climate:{diagnostics}};
const b = {label:"B",climate:{diagnostics}};
const text = (fr=true)=>fr ? ((f)=>f) : ((f,e)=>e);

function fill(node,value) {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(node,value);
  node.dispatchEvent(new Event("input",{bubbles:true}));
}

test("section uses relative head and reveal, handles missing dimensions and low obstructions",()=>{
  expect(section(6000,11100,3000,2100,800,200)).toEqual({angle:45,reach:1100});
  expect(section(6000,5000,3000,2100,800,200)).toEqual({angle:0,reach:null});
  expect(section(null,11100,3000,2100,800,200)).toBeNull();
  expect(section(1000,30000,0,2100,800,200).reach).toBe(0);
});

test("read-only mask experiment is local to the selected bay, old choices remain readable",()=>{
  const el=document.createElement("div");
  const root=createRoot(el);
  const render=(choice,fr=true)=>act(()=>root.render(<ClimateReview choice={choice} choices={[a,b]} tr={text(fr)} fr={fr}/>));
  render({label:"P17"});
  expect(el.textContent).toBe("");
  render(a);
  expect(el.textContent).toContain("Rue → Chambre → Palier → Cour");
  expect(el.textContent).toContain("orientation à préciser");
  const [distance,height]=el.querySelectorAll("input");
  act(()=>{fill(distance,"6");fill(height,"11,1");});
  expect(el.textContent).toContain("45°");
  expect(el.textContent).toContain("1,1 m");
  render(b,false);
  expect(el.textContent).not.toContain("45°");
  expect(el.querySelector("input").value).toBe("");
  expect(el.textContent).toContain("Daylight and natural ventilation");
  act(()=>root.unmount());
});
