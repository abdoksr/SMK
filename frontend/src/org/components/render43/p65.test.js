import {Group} from "three";
import {poolFits,buildGarden} from "./garden";
import {compareEdges,sameCamera} from "./review";
import {initialStyle} from "./engine";
import {exteriorSpec} from "./cycles";
import {restore} from "./memory";
import {readFinishes,writeFinishes,swatches,suggest} from "./moods";

const model={W:10600,D:8800,T:200,top:8800,parts:[],allowance:{east:6150}};
const style={...initialStyle,pool:true};
test("Clearance includes the coping, and the same option is passed to Blender",()=>{
  for(const [m,cfg,ok] of [[model,style,true],[model,initialStyle,false],
    [{...model,D:6800},style,false],[{...model,allowance:{east:6149}},style,false],
    [{...model,allowance:{east:0}},style,false],[model,{...style,garden:"none"},false]]){
    const g=new Group();
    buildGarden(g,m,{...cfg,detail:false});
    expect(!!g.getObjectByName("SMK Basin")).toBe(ok);
    expect(!!g.getObjectByName("SMK Deck")).toBe(ok);
    expect(exteriorSpec(m,{id:"entry"},cfg).pool).toBe(ok);
    if(ok){
      const pool=g.getObjectByName("SMK Basin");
      expect(pool.position.toArray()).toEqual([15.1,-.08,-4.4]);
      expect(pool.geometry.parameters).toMatchObject({width:2.8,height:6});
    }
  }
  expect(poolFits({...model,D:7000})).toBe(true);
});
test("A P55 camera never opts into a pool",()=>{
  const read=pool=>restore(JSON.stringify({format:"SMK-CAMERA-43",style:{...style,pool}}),[{id:"entry"}]);
  expect(read(undefined)).toEqual(initialStyle);
  expect(read(true)).toEqual(style);
  expect(()=>read("0")).toThrow();
  expect(sameCamera(style,initialStyle)).toBe(false);
});
test("A small missing window is detected even if global differences are small",()=>{
  const ref=new Uint8ClampedArray(320*200*4);
  function paint(x,y,w,h){
    for(let i=y;i<y+h;i++)ref.fill(210,(320*i+x)*4,(320*i+x+w)*4);
  }
  for(let i=0;i<7;i++)paint(4+i*42,60,21,130);
  const candidate=ref.slice();
  paint(130,10,20,20);
  let result=compareEdges(ref,candidate);
  expect(result.missing).toBeLessThan(20);expect(result.pass).toBe(false);
  expect(result.zones).toContainEqual({x:3,y:0,loss:true,delta:100});
  expect(compareEdges(candidate,ref).zones[0].loss).toBe(false);
  expect(compareEdges(ref,ref).pass).toBe(true);
});
test("Reference colours ignore transparent pixels and distinguish forest, garnet and terracotta",()=>{
  for(const [rgb,patch] of [[[45,61,24],{bath:"jade"}],[[90,30,39],{bath:"wine"}],[[204,116,94],{facade:"rose"}]]){
    const input=[...rgb,255,255,0,50,0,...rgb,255,186,170,174,255];
    const colors=swatches(input);
    expect(colors[0].weight).toBeCloseTo(2/3);
    expect(suggest(colors)).toMatchObject(patch);
  }
  expect(()=>swatches([0,0,0,0])).toThrow();
});
test("Reusable palettes are a six-field allowlist with no camera or project identifiers",()=>{
  const file=writeFinishes({...style,address:"private",img:"photo"});
  expect(Object.keys(readFinishes(file))).toHaveLength(6);
  expect(file).not.toMatch(/pool|private|entry|photo/);
  expect(()=>readFinishes(file.replace("jade","other"))).toThrow();
  expect(()=>readFinishes(file+" ".repeat(2048))).toThrow();
});
