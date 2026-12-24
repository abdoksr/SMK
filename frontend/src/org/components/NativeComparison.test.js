import { compareCounts } from "./NativeComparison";

const q={walls:10, doors:6, windows:3, storeys:2, stairs:1, spaces:8, area_m2:67.1234};
const measurement={format:"smk.archicad.1",version:27,build:5000,created_at:"2026-01-01T00:00:00Z",
  counts:{Wall:10,Door:6,Window:3,Zone:8,Slab:3,Column:0,Beam:0,Roof:0},measured_zones:8,area_m2:67.1234};
test("all storeys include stair landings, zones, openings, walls and net floor area",()=>{
  expect(compareCounts(q,measurement).map(v=>v.delta)).toEqual([0,0,0,0,0,0]);
  const mismatched={...measurement,area_m2:66.9,counts:{...measurement.counts,Door:4}};
  expect(compareCounts(q,mismatched).map(v=>v.delta)).toEqual([0,-2,0,0,0,-.2234]);
});
test("partial records do not pass and unknown fields stay out of the comparison",()=>{
  expect(compareCounts(q,{...measurement,measured_zones:3}).at(-1).actual).toBeNull();
  expect(()=>compareCounts(q,{...measurement,name:"unexpected"})).toThrow();
  expect(()=>compareCounts(q,{...measurement,area_m2:NaN})).toThrow();
});
