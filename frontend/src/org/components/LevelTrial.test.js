import {makeTrial,trialTotals} from "./LevelTrial";
import {changeMoves} from "./LevelEditor";

const inputs={baseline:"120",study:"55",correction:"35",changes:"8",sample:"real",decision:"yes",tool:"archicad"};
test("includes correction costs, excludes synthetic records and does not expose a path",()=>{
  const a=makeTrial("private-project",inputs,{ok:false});
  expect(JSON.stringify(a)).not.toContain("private-project");
  expect(a.layers).toBe("changed");
  const b=makeTrial("second",{...inputs,decision:"no",tool:"none",correction:"95"});
  const demo=makeTrial("test",{...inputs,sample:"demo"});
  expect(trialTotals([a,b,demo])).toEqual({projects:2,accepted:1,external:1,excluded:1,minutes:0,gain:0,changes:16});
  expect(trialTotals([b]).gain).toBe(-25);
  expect(trialTotals([demo]).gain).toBeNull();
});
test("rejects repeated projects, missing fields, impossible durations and unknown records",()=>{
  const a=makeTrial("first",inputs);
  expect(()=>trialTotals([a,{...a,decision:"no"}])).toThrow("duplicate");
  expect(()=>trialTotals([{}])).toThrow("format");
  for(const patch of [{tool:""},{baseline:"0"},{correction:""},{study:"-1"},{changes:"0.3"}]){
    expect(makeTrial("first",{...inputs,...patch})).toBeNull();
  }
});
test("accumulates millimetres on one level, preserves the others and removes a zero adjustment",()=>{
  const first=changeMoves([],2,"d1",40);
  const next=changeMoves(first,0,"d1",70);
  const back=changeMoves(next,0,"d1",-70);
  expect(first).toEqual(back);
  expect(changeMoves(next,0,"d1",-50)[0].offset_mm).toBe(20);
  expect(next[0].offset_mm).toBe(70);
});
