import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileCheck2 } from "lucide-react";
import { useLang } from "@/org/context/LangContext";
import { useAuth } from "@/org/context/AuthContext";
import api from "@/org/lib/api";
import { GhostBtn, PrimaryBtn } from "./kit";
import ArchicadTest from "./ArchicadTest";

const types = {
  Wall: ["Murs", "Walls"], Door: ["Portes", "Doors"], Window: ["Fenêtres", "Windows"],
  Slab: ["Dalles", "Slabs"], Roof: ["Toitures", "Roofs"], Column: ["Poteaux", "Columns"],
  Beam: ["Poutres", "Beams"], Zone: ["Zones", "Zones"],
};
const muted = { color: "var(--ink-muted)" };
const border = { borderColor: "var(--org-border)" };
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

function Summary({ row, fr }) {
  const locale = fr ? "fr-MA" : "en-GB";
  const partial = row.measured_zones < row.counts.Zone;
  const format = n => n.toLocaleString(locale, { maximumFractionDigits: 4 });
  return <div className="space-y-2">
    <p>Archicad {row.version} · {row.build} · {new Date(row.created_at).toLocaleString(locale, { timeZone: "Africa/Casablanca" })} ({fr ? "Maroc" : "Morocco"})</p>
    <dl className="grid grid-cols-2 gap-x-5 gap-y-1 sm:grid-cols-4">
      {Object.entries(types).map(([key, labels]) => <div key={key} className="flex justify-between gap-1">
        <dt style={muted}>{labels[fr ? 0 : 1]}</dt><dd className="tabular-nums">{format(row.counts[key])}</dd>
      </div>)}
    </dl>
    <p className="font-medium">{fr ? "Zones mesurées" : "Measured zones"} · {row.measured_zones}/{row.counts.Zone}
      {row.area_m2 === null ? (fr ? " · Surface indisponible" : " · Area unavailable") :
        " · " + format(row.area_m2) + " m²" + (partial ? (fr ? " (somme partielle)" : " (partial sum)") : "")}</p>
  </div>;
}

export default function ArchicadBridge({ id, plan }) {
  const { user } = useAuth();
  const { lang } = useLang();
  const [open, toggle] = useState(false);
  if (user?.role !== "direction") return null;
  return <details data-testid="archicad-bridge" className="min-w-0 rounded-[10px] border p-4 text-sm"
    style={{ ...border, backgroundColor: "var(--surface)", color: "var(--ink)" }}
    onToggle={e => toggle(e.currentTarget.open)}>
    <summary data-testid="archicad-open" className="cursor-pointer font-medium">
      {lang === "fr" ? "Archicad et AutoCAD · Vérifier le DXF et lire une maquette Archicad" : "Archicad and AutoCAD · Check DXF and read an Archicad model"}
    </summary>
    {open && <Reader key={id} id={id} plan={plan} fr={lang === "fr"} />}
  </details>;
}

function Reader({ id, fr, plan }) {
  const [selected, select] = useState(null);
  const [busy, working] = useState(false);
  const [notice, notify] = useState("");
  const [failure, fail] = useState("");
  const tr = (a, b) => fr ? a : b;
  const base = "/projects/" + encodeURIComponent(id) + "/archicad";
  const history = useQuery({
    queryKey: ["archicad", id], retry: false, gcTime: 0,
    queryFn: async ({ signal }) => (await api.get(base, { signal })).data.items,
  });

  async function perform(task, message) {
    working(true);
    fail("");
    notify("");
    try { await task(); }
    catch { fail(message); }
    finally { working(false); }
  }

  function kit() {
    perform(async () => {
      const { data } = await api.get(base + "/kit", { responseType: "blob" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(data);
      link.download = "SMK-Archicad.zip";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    }, tr("Téléchargement impossible. Réessayez.", "Download failed. Try again."));
  }

  function choose(event) {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = "";
    select(null);
    perform(async () => {
      if (!/\.json$/i.test(file.name) || !file.size || file.size > 4096) throw new Error();
      const row = JSON.parse(await file.text());
      if (!validReport(row)) throw new Error();
      select(row);
    }, tr("Sélectionnez le rapport JSON de la passerelle (4 Kio maximum).",
      "Select the bridge JSON report (up to 4 KiB)."));
  }

  function attach() {
    perform(async () => {
      const { data } = await api.post(base, selected);
      select(null);
      notify(data.created ? tr("Relevé rattaché au projet.", "Report attached to this project.") :
        tr("Ce relevé est déjà rattaché.", "This report is already attached."));
      await history.refetch();
    }, tr("Import impossible. Vérifiez le relevé puis réessayez.", "Import failed. Check the report and retry."));
  }

  return <fieldset disabled={busy} className="mt-3 min-w-0 space-y-3">
    <ArchicadTest fr={fr} plan={plan}/>
    <h4 className="font-semibold">{tr("Lire les éléments BIM sur Windows", "Read BIM elements on Windows")}</h4>
    <p>{tr("Les traits d’un DXF ne constituent pas des zones BIM. Pour une maquette native, extrayez le kit et ouvrez uniquement la copie à lire dans Archicad.",
      "DXF linework does not define BIM zones. For a native model, extract the kit and open only the intended copy in Archicad.")}</p>
    <p style={muted}>{tr("Avec Python 3.10 ou plus récent, testez la connexion depuis le dossier extrait. Cette commande vérifie la version sans lire les éléments ni écrire de fichier.",
      "With Python 3.10 or later, test the connection in the extracted folder. This command checks the version without reading elements or creating a file.")}</p>
    <code className="block break-words text-xs">py -3 -I SMK-Archicad.py --check</code>
    <p>{tr("Pour créer le résumé JSON en lecture seule, lancez Lire-la-maquette.cmd. Le fichier reste sur votre poste jusqu’au rattachement explicite.",
      "For a read-only JSON summary, run Lire-la-maquette.cmd. The report stays on the workstation until you explicitly attach it.")}</p>
    <div className="flex flex-wrap items-center gap-2">
      <GhostBtn testId="archicad-kit" onClick={kit}><Download size={15} />{tr("Kit Windows", "Windows kit")}</GhostBtn>
      <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 font-medium focus-within:ring" style={border}>
        <FileCheck2 size={15} />{tr("Choisir le relevé JSON", "Choose a JSON report")}
        <input type="file" className="sr-only" accept=".json" data-testid="archicad-file" onChange={choose} />
      </label>
    </div>
    {selected && <div className="space-y-3 rounded-lg border p-3" style={border} data-testid="archicad-preview">
      <Summary row={selected} fr={fr} />
      <p>{tr("Vérifiez la maquette et le projet avant d’envoyer ce résumé à SMK. Aucune donnée du projet ne sera remplacée.",
        "Check the model and project before sending this summary to SMK. Existing project data will be preserved.")}</p>
      <div className="flex flex-wrap gap-2">
        <PrimaryBtn testId="archicad-attach" onClick={attach}>{tr("Rattacher au projet", "Attach to project")}</PrimaryBtn>
        <GhostBtn onClick={() => select(null)}>{tr("Annuler", "Cancel")}</GhostBtn>
      </div>
    </div>}
    {failure && <p role="alert" data-testid="archicad-error" style={{ color: "var(--danger)" }}>{failure}</p>}
    {notice && <p role="status" data-testid="archicad-status">{notice}</p>}
    {history.isError && <GhostBtn onClick={() => history.refetch()}>{tr("Recharger les relevés", "Reload reports")}</GhostBtn>}
    {history.data?.length > 0 && <section className="space-y-3 border-t pt-3" style={border} data-testid="archicad-history">
      <h4 className="font-semibold">{tr("Dernier relevé importé", "Last imported report")}</h4>
      <Summary row={history.data[0].report} fr={fr} />
      {history.data.length > 1 && <details><summary className="cursor-pointer" style={muted}>
        {tr("Imports précédents", "Previous imports")} ({history.data.length - 1})
      </summary>
      {history.data.slice(1).map(({ imported, report }, index) => <div key={imported + "-" + index} className="mt-3">
        <Summary row={report} fr={fr} />
      </div>)}</details>}
    </section>}
    <p className="text-xs" style={muted}>{tr("Les surfaces calculées des zones sont indicatives. Aucune mise à jour automatique des plans ou des contrats.",
      "Calculated zone areas are indicative only. Plans and agreements are never updated automatically.")}</p>
  </fieldset>;
}
