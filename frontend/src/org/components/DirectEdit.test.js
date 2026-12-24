import { act } from "react";
import { createRoot } from "react-dom/client";
import DirectEdit, { CompareRevision } from "./DirectEdit";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const room = (number,x) => ({number, name:"Chambre "+number,area:10,role:"bedroom",
  polygon:[[x,200],[x+2500,200],[x+2500,4200],[x,4200]],label:[x+1250,2200]});
const source = {width:5.5,depth:4.4,envelope:{partition:.1},kind:"architecture",
  cells:[room(1,200),room(2,2800)],
  geometry:{partitions:[[[2700,200],[2800,200],[2800,4200],[2700,4200]]]},
  openings:[{kind:"window",a:1,b:0,box:[500,0,1500,200]}]};
let host,root,submit;
const find = id=>host.querySelector('[data-testid="direct-'+id+'"]');
const click = id=>act(()=>find(id).click());
function change(id,value) {
  act(()=>{
    const el = find(id);
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
    el.dispatchEvent(new Event(el.tagName==="SELECT" ? "change" : "input",{bubbles:true}));
  });
}
function mount(props={}) {
  act(()=>root.render(<DirectEdit source={source} fr={true} locked={[]} envelope={true}
    onDraft={submit} {...props}/>));
}
beforeEach(()=>{
  submit=jest.fn();
  host=document.createElement("div");
  document.body.append(host);
  root=createRoot(host);
});
afterEach(()=>{act(()=>root.unmount()); host.remove();});

test("exact offsets, undo, redo, locks and cancelling an unapplied value",()=>{
  mount();
  expect(find("partition-1-2")).toBeTruthy();
  change("offset","20"); click("add");
  expect(submit).toHaveBeenLastCalledWith("Cloison 1/2 +20 mm");
  change("offset","31.5");
  expect(find("add").disabled).toBe(true);
  expect(submit).toHaveBeenLastCalledWith("");
  click("undo");
  expect(submit).toHaveBeenLastCalledWith("Cloison 1/2 +20 mm");
  change("select","window-1");
  expect(find("offset").disabled).toBe(true);
  mount({envelope:false});
  change("offset","-35"); click("add");
  expect(submit).toHaveBeenLastCalledWith("Cloison 1/2 +20 mm, Fenêtre 1 -35 mm");
  click("undo");
  expect(submit).toHaveBeenLastCalledWith("Cloison 1/2 +20 mm");
  click("redo");
  expect(submit).toHaveBeenLastCalledWith("Cloison 1/2 +20 mm, Fenêtre 1 -35 mm");
  mount({locked:[1],envelope:false});
  expect(find("offset").disabled).toBe(true);
});

test("English edits keep the sign and replace the same offset instead of adding twice",()=>{
  mount({fr:false});
  change("offset","-50"); click("add");
  change("offset","+100"); click("add");
  expect(submit).toHaveBeenLastCalledWith("Partition 1/2 +100 mm");
  click("undo");
  expect(submit).toHaveBeenLastCalledWith("Partition 1/2 -50 mm");
  change("offset","0"); click("add");
  expect(submit).toHaveBeenLastCalledWith("");
  expect(find("redo").disabled).toBe(true);
});

test("orange overlay contains the old partition only on explicit comparison",()=>{
  const plan={...source,geometry:{partitions:[source.geometry.partitions[0].map(([x,y])=>[x+20,y])]}};
  act(()=>root.render(<CompareRevision source={source} plan={plan} fr/>));
  expect(find("before")).toBeNull();
  click("overlay");
  expect(find("before").querySelector("polygon").getAttribute("points")).toContain("2700,200");
  expect(host.querySelector('[data-layer="partitions"] polygon').getAttribute("points")).toContain("2720,200");
});
