import {act,useState} from "react";
import {createRoot} from "react-dom/client";
import {SiteReview,CoordinationReview,sitePayload,siteFields} from "./SiteReview";
import {downloadLocal} from "./studyFiles";
jest.mock("./studyFiles",()=>({downloadLocal:jest.fn()}));
globalThis.IS_REACT_ACT_ENVIRONMENT=true;

let root,host;
const find=id=>host.querySelector(`[data-testid="${id}"]`);
const click=id=>act(()=>find(id).click());
beforeEach(()=>{
  jest.clearAllMocks();host=document.createElement("div");document.body.append(host);root=createRoot(host);
});
afterEach(()=>{act(()=>root.unmount());host.remove();});
test("plot dimensions round-trip in whole mm without assuming blank setbacks",()=>{
  expect(sitePayload({width:"10,601",depth:"12",east:"",west:"0",party:[],office:"3"}))
    .toEqual({site:{width:10601,depth:12000,west:0,party:[],office:3}});
  expect(sitePayload(siteFields({south:750,party:["west"],street:"north",dressing:0})))
    .toEqual({site:{south:750,party:["west"],street:"north",dressing:0}});
  for(const input of [{width:"0"},{depth:"0.0001"},{west:"-20"},{office:"1.2"},{parking:"120"}])
    expect(sitePayload(input)).toBeNull();
  expect(sitePayload({})).toEqual({});
});
test("party walls can be added and removed and inputs honor busy state",()=>{
  function App({busy}){
    const [values,update]=useState({});
    return <><SiteReview fr {...{values,update,busy}}/><output>{JSON.stringify(sitePayload(values))}</output></>;
  }
  act(()=>root.render(<App/>));
  click("levels-party-west");
  expect(host.querySelector("output").textContent).toBe('{"site":{"party":["west"]}}');
  click("levels-party-west");
  expect(host.querySelector("output").textContent).toBe('{}');
  act(()=>root.render(<App busy/>));
  expect(find("levels-site-width").disabled).toBe(true);
});
test("unsolved ducts remain visible and private review excludes approval token",()=>{
  const plan={id:"floor",level:{label:"RDC",index:0},width:9,depth:8,
    cells:[{number:1,name:"Bain",role:"bath",polygon:[[0,0],[1,1],[0,2]],label:[0,1]}],geometry:{},objects:[]};
  const result={token:"private",floors:[plan],access:{routes:{"0-1":["0-0","0-1"]},ok:true,doors:[1],windows:[0],openings:[],spaces:1,reachable:1},
    metrics:{swing_conflicts:0},services:{shafts:[],rooms:[{room:1,level:0,name:"Bain",strategy:"unresolved"}],unresolved:1}};
  const render=canExport=>act(()=>root.render(<CoordinationReview fr index={0} {...{result,canExport}}/>));
  render(false);
  expect(find("levels-route-result").textContent).toContain("Extérieur → RDC · Bain");
  expect(find("levels-services").textContent).toContain("Passage de gaine à résoudre");
  click("levels-coordination-download");expect(downloadLocal).not.toHaveBeenCalled();
  render(true);
  click("levels-coordination-download");expect(downloadLocal).toHaveBeenCalledTimes(1);
  const blob=downloadLocal.mock.calls[0][0];
  return new Promise(resolve=>{
    const reader=new FileReader();reader.onload=()=>resolve(JSON.parse(reader.result));reader.readAsText(blob);
  }).then(data=>{
    expect(data.floor_ids).toEqual(["floor"]);expect(data).not.toHaveProperty("token");
    expect(data.services.unresolved).toBe(1);
  });
});
test("the optional kitchen screen toggles without changing the model",()=>{
  const plan={id:"floor",level:{label:"RDC",index:0},width:9,depth:8,
    cells:[{number:1,name:"Séjour",role:"living",polygon:[[0,0],[1,1],[0,2]],label:[0,1]}],geometry:{},objects:[]};
  const divider={box:[7213,200,7293,2200],clear:[6843,2200,7743,3300],width_mm:1100,length_mm:2000,gap_mm:1930};
  const result={floors:[plan],access:{routes:{"0-1":["0-0","0-1"]},ok:true,doors:[1],windows:[0],openings:[],spaces:1,reachable:1},
    metrics:{swing_conflicts:0},services:{shafts:[],rooms:[],unresolved:0,divider}};
  const before=JSON.stringify(result);
  act(()=>root.render(<CoordinationReview fr index={0} result={result}/>));
  expect(find("levels-panel-overlay")).toBeNull();
  click("levels-divider");
  expect(find("levels-panel-overlay").querySelectorAll("rect")).toHaveLength(2);
  expect(host.textContent).toContain("1930 mm");
  click("levels-divider");
  expect(find("levels-panel-overlay")).toBeNull();
  expect(JSON.stringify(result)).toBe(before);
});
