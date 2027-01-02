import {withHinge} from "./StudioDoor";
test("pivot selection is scoped to one tag, reversible and leaves other edits alone",()=>{
  const base={studio:true,moves:[{index:1,id:"d1",offset_mm:30}],hinges:{"N0-P01":"left"}};
  const next=withHinge(base,"N1-P06","right");
  expect(next.hinges).toEqual({"N0-P01":"left","N1-P06":"right"});
  expect(base.hinges).toEqual({"N0-P01":"left"});
  expect(withHinge(next,"N1-P06","auto")).toEqual(base);
});
