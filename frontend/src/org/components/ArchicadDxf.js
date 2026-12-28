// Narrow model-space reader. A returned file is compared in memory only.
// No DXF entity is executed, rendered, attached or used to change a plan.
const layers = {
  "SMK-MARCHES":"stair_treads", "SMK-GARDE-CORPS":"stair_rails", "SMK-SENS-ESCALIER":"stair_route",
  "SMK-MURS":"walls", "SMK-CLOISONS":"partitions", "SMK-SURFACES":"surfaces",
  "SMK-PORTES":"doors", "SMK-FENETRES":"windows", "SMK-LIMITES":"limits", "SMK-COUR":"court",
};
const closedLayers = new Set(["walls","partitions","surfaces","court"]);
const own = (obj,key) => Object.prototype.hasOwnProperty.call(obj,key);
const numeric = value => {
  if (value === undefined || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value)) return NaN;
  return Number(value);
};
const same = ([x,y],[u,v]) => x===u && y===v;
const validPoint = p => p.every(n => Number.isFinite(n) && Math.abs(n)<1e9);

// Match studio_dxf._path's closing convention, including door jambs.
function stroke(points, closed) {
  const repeated = points.length>1 && same(points[0],points[points.length-1]);
  return {closed:closed || repeated, points:repeated ? points.slice(0,-1) : points};
}

function read(text, roundTrip, keys) {
  const invalid = {status:"invalid"}, units = {status:"units"};
  if (!text || text.length>2000000 || text.includes("\0")) return invalid;
  const lines = text.replace(/^\uFEFF/, "").trimEnd().split(/\r?\n/,120001);
  if (lines.length%2 || lines.length>120000) return invalid;
  const geometry = Object.fromEntries(keys.map(k=>[k,[]]));
  const labels=[];
  let mm=false, section="", entity=null, complete=false, count=0;
  function collect() {
    if (!entity || entity.paper) return true;
    const {type,layer,x,y,closed,curved,end} = entity;
    // Compare editable model-space text against the selected original, not
    // against the UI language. Labels are kept in memory, never in receipts.
    if ((layer==="SMK-TEXTES" || layer==="SMK-COUR") && (type==="TEXT" || type==="MTEXT")) {
      const anchor=entity.h || entity.v ? end : [x[0],y[0]];
      if (type!=="TEXT" || entity.bad || !entity.text || entity.text.includes("�") ||
          anchor.length!==2 || !validPoint(anchor) || ++count>5000 ||
          ![entity.h,entity.v,entity.angle].every(Number.isFinite) ||
          (entity.z!==undefined && entity.z!==0)) return false;
      labels.push(JSON.stringify([layer,...lattice([anchor])[0],entity.h,entity.v,
        Math.round(((entity.angle%360+360)%360)*1000)%360000,entity.text.normalize("NFC")]));
      return true;
    }
    if (!own(layers,layer) || !own(geometry,layers[layer])) return true;
    const key=layers[layer];
    if (++count>5000 || curved || entity.bad || x.length!==y.length) return false;
    let points;
    if (type==="LINE" && x.length===1 && end.length===2 && !closed) {
      points=[[x[0],y[0]],end];
    } else if (type==="LWPOLYLINE" && x.length===entity.count && !end.length) {
      points=x.map((a,i)=>[a,y[i]]);
    } else return false;
    if (points.length<(closed?3:2) || !points.every(validPoint) ||
        (closedLayers.has(key) && !closed)) return false;
    // Keep the actual closure flag. An open surface must never pass, even
    // when its final vertex happens to coincide with its starting vertex.
    geometry[key].push(roundTrip && closed ? stroke(points,true) : {closed,points});
    return true;
  }
  for (let i=0;i<lines.length;i+=2) {
    const code=numeric(lines[i].trim()), value=lines[i+1].trim();
    if (!Number.isInteger(code) || complete) return invalid;
    if (code===0) {
      if (!collect()) return invalid;
      entity=null;
      if (value==="SECTION") {
        if (section || lines[i+2]?.trim()!=="2") return invalid;
        section=lines[i+3]?.trim(); i+=2;
      } else if (value==="ENDSEC") section="";
      else if (value==="EOF" && !section) complete=true;
      else if (section==="ENTITIES") entity={type:value,x:[],y:[],end:[],closed:false,h:0,v:0,angle:0};
    } else if (section==="HEADER" && code===9 && value==="$INSUNITS") {
      if (mm || lines[i+2]?.trim()!=="70" || lines[i+3]?.trim()!=="4") return units;
      mm=true;
    } else if (entity) {
      if (code===8) {
        if (entity.layer!==undefined) return invalid;
        entity.layer=value;
      }
      // An incomplete vertex, duplicate endpoint or contradictory closure
      // must never be reconstructed by zipping unrelated group codes.
      if ([1,11,21,50,67,70,72,73,90].includes(code)) {
        if (entity[code]) entity.bad=true;
        entity[code]=true;
      }
      if ((code===10 && entity.x.length!==entity.y.length) ||
          (code===20 && entity.y.length+1!==entity.x.length) ||
          (code===21 && entity.end.length!==1) ||
          (code===67 && !["0","1"].includes(value))) entity.bad=true;
      if (code===1) entity.text=value;
      if (code===72) entity.h=numeric(value);
      if (code===73) entity.v=numeric(value);
      if (code===50) entity.angle=numeric(value);
      if ((code===30 || code===31) && numeric(value)!==0) entity.z=numeric(value);
      if (code===67) entity.paper=value==="1";
      if (code===70) {
        entity.closed=value==="1" || (roundTrip && value==="129");
        if (!entity.closed && value!=="0" && !(roundTrip && value==="128")) entity.curved=true;
      }
      if (([30,31,38,39,40,41,42,43,210,220].includes(code) && numeric(value)!==0) ||
          (code===230 && numeric(value)!==1)) entity.curved=true;
      if (code===90) entity.count=numeric(value);
      if (code===10) entity.x.push(numeric(value));
      if (code===20) entity.y.push(numeric(value));
      if (code===11) entity.end[0]=numeric(value);
      if (code===21) entity.end[1]=numeric(value);
    }
  }
  if (!complete) return invalid;
  return mm ? {geometry,labels:labels.sort()} : units;
}

// Re-export may reverse a stroke, rotate a contour or insert collinear
// vertices. Work on the same micrometre grid without fitting or rescaling.
const lattice = points => points.map(([x,y])=>[Math.round(x*1000),Math.round(y*1000)]);

function direction([x,y],[u,v]) {
  let a=Math.abs(u-x), b=Math.abs(v-y);
  while (b) [a,b]=[b,a%b];
  return [(u-x)/a,(v-y)/a];
}

function signature({points,closed}, simplify=false) {
  const grid=lattice(points);
  if (grid.length<(closed?3:2) || new Set(grid.map(String)).size!==grid.length) return null;
  // Never join distinct polygons, open a closed outline or collapse a reversal.
  const seq=grid.filter((p,i)=>{
    if (!simplify || !closed) return true;
    const n=grid.length;
    return !same(direction(grid[(i+n-1)%n],p),direction(p,grid[(i+1)%n]));
  }).map(String);
  if (seq.length<(closed?3:2)) return null;
  if (closed) {
    const i=seq.reduce((best,x,j)=>x<seq[best]?j:best,0);
    seq.push(...seq.splice(0,i));
  }
  const reversed=closed ? [seq[0],...seq.slice(1).reverse()] : [...seq].reverse();
  return (closed?"C":"L")+[seq.join(";"),reversed.join(";")].sort()[0];
}

// Some translators break an OPEN path into individual LINEs. For each
// undirected supporting line, keep the starts and ends of covered intervals,
// with multiplicity. An internal split cancels at exactly the same location
// and direction. Gaps, duplicates and overlaps leave unmatched events.
function sameOpenInk(source,result) {
  const events=new Map();
  function mark(point,axis,delta) {
    const key=point+"|"+axis;
    const count=(events.get(key)||0)+delta;
    if (count) events.set(key,count); else events.delete(key);
  }
  function add(path,delta) {
    if (path.closed) return true;
    if (!signature(path)) return false;
    const pts=lattice(path.points);
    for (let i=1;i<pts.length;i++) {
      let a=pts[i-1], b=pts[i];
      if (a[0]>b[0] || (a[0]===b[0] && a[1]>b[1])) [a,b]=[b,a];
      const axis=direction(a,b);
      mark(a,axis,delta); mark(b,axis,-delta);
    }
    return true;
  }
  return source.every(p=>add(p,1)) && result.every(p=>add(p,-1)) && !events.size;
}

function surfaceArea(strokes) {
  return strokes.reduce((sum,{points})=>sum+Math.abs(points.reduce((area,[x,y],i)=>{
    const [u,v]=points[(i+1)%points.length];
    return area+x*v-y*u;
  },0))/2000000,0);
}

function compare(expected, actual, keys, roundTrip, cells) {
  return keys.map(key=>{
    const source=expected[key], result=actual[key];
    const have=new Map();
    for (const path of result) {
      const sig=signature(path,roundTrip);
      if (sig) have.set(sig,(have.get(sig)||0)+1);
    }
    const missing=[];
    let matched=0;
    source.forEach((path,i)=>{
      const sig=signature(path,roundTrip);
      if (sig && have.get(sig)) {
        matched++; have.set(sig,have.get(sig)-1);
      } else if (key==="surfaces") missing.push(cells[i].name || "#"+(i+1));
    });
    const whole=source.length===result.length && matched===source.length;
    const sameClosed=source.filter(p=>p.closed).length===result.filter(p=>p.closed).length &&
      ![...have].some(([sig,count])=>sig.startsWith("C") && count>0) &&
      result.every(p=>!p.closed || signature(p,true));
    const split=roundTrip && !whole && !closedLayers.has(key) && sameClosed && sameOpenInk(source,result);
    const ok=split || (whole && (roundTrip || JSON.stringify(source)===JSON.stringify(result)));
    const areas = key==="surfaces" ? {area:surfaceArea(source),returnedArea:surfaceArea(result)} : {};
    return {key,ok,split,matched,expected:source.length,actual:result.length,missing,...areas};
  });
}

function minXY(paths) {
  let left=Infinity, bottom=Infinity;
  for (const path of paths) for (const [x,y] of path.points) {
    left=Math.min(left,x); bottom=Math.min(bottom,y);
  }
  return [left,bottom];
}

// Diagnose a different CAD origin or quarter turn only when *all* layers
// match under the same rigid motion. This is still a failed check.
function displacement(expected,actual,keys,cells) {
  if (!actual.walls.length || keys.some(k=>closedLayers.has(k) && expected[k].length!==actual[k].length)) return null;
  const [a,b]=minXY(actual.walls);
  const rotations=[([x,y])=>[x,y],([x,y])=>[-y,x],([x,y])=>[-x,-y],([x,y])=>[y,-x]];
  for (const [i,rotate] of rotations.entries()) {
    const [x0,y0]=minXY(expected.walls.map(p=>({points:p.points.map(rotate)})));
    const dx=a-x0, dy=b-y0;
    const adjusted=Object.fromEntries(keys.map(k=>[k,expected[k].map(p=>({
      closed:p.closed, points:p.points.map(point=>{
        const [x,y]=rotate(point);
        return [x+dx,y+dy];
      }),
    }))]));
    if (compare(adjusted,actual,keys,true,cells).every(r=>r.ok)) return {degrees:i*90,dx,dy};
  }
  return null;
}

export function inspectDrawing(text,plan,roundTrip=false,original=null) {
  const paths={...plan.geometry,surfaces:plan.cells.map(c=>c.polygon)};
  const keys=Object.values(layers).filter(k=>own(paths,k));
  if (!paths.walls?.length || !paths.partitions?.length || !paths.surfaces.length) return {status:"mismatch"};
  const readback=read(text,roundTrip,keys);
  if (readback.status) return readback;
  const expected=Object.fromEntries(keys.map(k=>[k,paths[k].map(path=>stroke(path,closedLayers.has(k)))]));
  const rows=compare(expected,readback.geometry,keys,roundTrip,plan.cells);
  const ok=rows.every(r=>r.ok);
  const motion=roundTrip && !ok ? displacement(expected,readback.geometry,keys,plan.cells) : null;
  const labels=readback.labels;
  const labelCheck=original?.status==="ok" && original.labels?.length
    ? JSON.stringify(original.labels)===JSON.stringify(labels) : null;
  return {status:!ok ? "mismatch" : labelCheck===false ? "annotations" : "ok",
    rows,motion,labels,labelCheck};
}

export const checkDrawing=(text,plan,roundTrip=false)=>inspectDrawing(text,plan,roundTrip).status;

// Values are measured in mm. Do not silently scale a reading entered in metres.
export function measuredMm(input) {
  const value = input.trim();
  if (!/^(?:\d{1,8}|\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,2})(?:[,.]\d{1,3})?$/.test(value)) return null;
  const n = Number(value.replace(/\s/g, "").replace(",", "."));
  return n > 0 ? n : null;
}

export function scaleCheck(expected, entries) {
  const values = entries.map(measuredMm);
  if (entries.some((raw, i) => raw.trim() && values[i] === null)) return "invalid";
  if (values.includes(null)) return "pending";
  if (values.every((n,i) => n === expected[i])) return "ok";
  return "mismatch";
}
