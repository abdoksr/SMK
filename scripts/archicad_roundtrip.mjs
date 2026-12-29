// Test the source modules as-is. A detection is any rejection of the
// deliberately changed copy. Rigid motion also needs the right diagnosis.
import fs from "node:fs";
const files=fs.readdirSync(".").filter(f=>f.endsWith(".dxf"));
if (!files.length) throw new Error("No synthetic drawings");
for (const name of ["baseline","current"]) {
  if (!fs.existsSync(name+".mjs")) continue;
  const reader=await import("./"+name+".mjs");
  const modes=[{},{}], failures=[], originals=new Map();
  for (const file of files) {
    const [id,scenario]=file.split(".");
    const mode=modes[Number(id.split("-")[1])];
    const text=fs.readFileSync(file,"utf8");
    const plan=JSON.parse(fs.readFileSync(id+".json"));
    const rt=scenario!=="original", clean=!rt || ["reserialized","collinear","exploded"].includes(scenario);
    if (!originals.has(id)) originals.set(id,reader.inspectDrawing(fs.readFileSync(id+".original.dxf","utf8"),plan));
    const report=reader.inspectDrawing(text,plan,rt,rt ? originals.get(id) : null);
    const ok=report.status==="ok";
    let correct=ok===clean;
    if (name==="current" && scenario.startsWith("label")) correct=report.status==="annotations";
    if (name==="current" && ["falseLabel","falseAnchor","falseFactor","missingDimension"].includes(scenario))
      correct=report.status==="dimensions" && report.dimensionCheck?.ok===false;
    if (name==="current" && clean && rt) correct=correct && report.labelCheck===true;
    if (name==="current" && ["offset","turn"].includes(scenario)) {
      const motion=reader.inspectDrawing(text,plan,true).motion;
      const [dx,dy,degrees]=scenario==="turn"?[90,120,90]:[120,-90,0];
      correct=correct && motion?.degrees===degrees &&
        Math.abs(motion.dx-dx)<1e-6 && Math.abs(motion.dy-dy)<1e-6;
    }
    if (!correct) failures.push(file);
    mode[scenario]??=[0,0];
    mode[scenario][0]+=Number(correct);
    mode[scenario][1]++;
  }
  console.log(JSON.stringify({name,standard:modes[0],balanced:modes[1],errors:failures.length}));
  if (name==="current" && failures.length) throw new Error(failures.slice(0,5).join(", "));
}
