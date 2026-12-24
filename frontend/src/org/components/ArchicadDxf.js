// Deliberately narrow reader for the untouched, text-based SMK DXF. Compare
// model-space geometry locally. This is independent of the ezdxf export audit
// and cannot tell whether a CAD application successfully imported the file.
const contours = {
  "SMK-MURS": "walls", "SMK-CLOISONS": "partitions", "SMK-SURFACES": "surfaces",
};

const numeric = value => {
  if (value === undefined || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value)) return NaN;
  return Number(value);
};

// Some CAD writers change entity order, winding and the start vertex. Keep
// the original export check strict and normalise only explicit return files.
function boundaryKey(path) {
  const points=path.map(([x,y])=>Math.round(x*1000)+","+Math.round(y*1000));
  if(points[0]===points[points.length-1]) points.pop();
  if(points.length<3 || new Set(points).size!==points.length) return null;
  const start=points.reduce((best,x,i)=>x<points[best]?i:best,0);
  const sequence=points.slice(start).concat(points.slice(0,start));
  const reversed=[sequence[0],...sequence.slice(1).reverse()];
  return [sequence.join(";"),reversed.join(";")].sort()[0];
}

export function checkDrawing(text, plan, roundTrip=false) {
  if (!text || text.length > 2000000 || text.includes("\0")) return "invalid";
  const lines = text.replace(/^\uFEFF/, "").trimEnd().split(/\r?\n/, 120001);
  if (lines.length % 2 || lines.length > 120000) return "invalid";
  const geometry = { walls:[], partitions:[], surfaces:[] };
  let units = 0, section = "", entity = null, complete = false;
  function collect() {
    if (!entity || entity.paper) return true;
    const key = Object.prototype.hasOwnProperty.call(contours, entity.layer) && contours[entity.layer];
    if (!key) return true;
    if (entity.type !== "LWPOLYLINE" || !entity.closed || entity.curved ||
        entity.x.length < 3 || entity.x.length !== entity.y.length || entity.x.length !== entity.count) return false;
    const points = entity.x.map((x,i) => [x, entity.y[i]]);
    if (points.some(p => !p.every(Number.isFinite))) return false;
    geometry[key].push(points);
    return true;
  }
  for (let i = 0; i < lines.length; i += 2) {
    const code = numeric(lines[i].trim()), value = lines[i+1].trim();
    if (!Number.isInteger(code) || complete) return "invalid";
    if (code === 0) {
      if (!collect()) return "invalid";
      entity = null;
      if (value === "SECTION") {
        if (section || lines[i+2]?.trim() !== "2") return "invalid";
        section = lines[i+3]?.trim();
        i += 2;
      } else if (value === "ENDSEC") section = "";
      else if (value === "EOF" && !section) complete = true;
      else if (section === "ENTITIES") entity = { type:value, x:[], y:[] };
    } else if (section === "HEADER" && code === 9 && value === "$INSUNITS") {
      if (units || lines[i+2]?.trim() !== "70" || lines[i+3]?.trim() !== "4") return "units";
      units++;
    } else if (entity) {
      if (code === 8) entity.layer = value;
      if (code === 67) entity.paper = value === "1";
      if (code === 70) entity.closed = value === "1" || (roundTrip && value === "129");
      if (roundTrip && (([30,38,210,220].includes(code) && numeric(value)!==0)
          || (code===230 && numeric(value)!==1))) entity.curved=true;
      if (code === 90) entity.count = numeric(value);
      if (code === 10) entity.x.push(numeric(value));
      if (code === 20) entity.y.push(numeric(value));
      if (code === 42 && numeric(value) !== 0) entity.curved = true;
    }
  }
  if (!complete || !units) return complete ? "units" : "invalid";
  const paths = { ...plan.geometry, surfaces:plan.cells.map(c => c.polygon) };
  for (const key of Object.keys(geometry)) {
    if (!geometry[key].length || geometry[key].length!==paths[key]?.length) return "mismatch";
    if (roundTrip) {
      const keys=geometry[key].map(boundaryKey).sort();
      const expected=paths[key].map(boundaryKey).sort();
      if (keys.some((k,i)=>!k || k!==expected[i])) return "mismatch";
    } else if (JSON.stringify(geometry[key])!==JSON.stringify(paths[key])) return "mismatch";
  }
  return "ok";
}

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
