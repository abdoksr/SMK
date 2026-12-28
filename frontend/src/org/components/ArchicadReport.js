export const types = {
  Wall: ["Murs", "Walls"], Door: ["Portes", "Doors"], Window: ["Fenêtres", "Windows"],
  Slab: ["Dalles", "Slabs"], Roof: ["Toitures", "Roofs"], Column: ["Poteaux", "Columns"],
  Beam: ["Poutres", "Beams"], Zone: ["Zones", "Zones"],
};
const outputKeys = ["format", "version", "build", "counts", "measured_zones", "area_m2", "created_at"];

function shape(obj, keys) {
  return obj && typeof obj === "object" && !Array.isArray(obj) && Object.keys(obj).length === keys.length
    && keys.every(k => Object.prototype.hasOwnProperty.call(obj, k));
}

// Only allow known scalar fields through the preview. No raw files or names are submitted.
export function validReport(row) {
  const count = n => Number.isInteger(n) && n >= 0 && n <= 1000000;
  return !!(shape(row, outputKeys) && row.format === "smk.archicad.1"
    && count(row.version) && row.version >= 24 && row.version <= 99 && count(row.build) && row.build > 0
    && typeof row.created_at === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(row.created_at)
    && Number.isFinite(Date.parse(row.created_at))
    && new Date(row.created_at).toISOString().replace(".000Z", "Z") === row.created_at
    && shape(row.counts, Object.keys(types)) && Object.values(row.counts).every(count)
    && count(row.measured_zones) && row.measured_zones <= row.counts.Zone
    && (row.measured_zones === 0 ? row.area_m2 === null :
      row.version >= 25 && Number.isFinite(row.area_m2) && row.area_m2 >= 0 && row.area_m2 <= 1e12));
}
