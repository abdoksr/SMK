import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Folder, FileCheck2 } from "lucide-react";
import { useAuth } from "@/org/context/AuthContext";
import { useLang } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import { fingerprint, readBlock } from "./driveTransfer";

const accent = { color: "var(--org-accent)" };
const muted = { color: "var(--ink-muted)" };
const border = { borderColor: "var(--org-border)" };
const MIB = 1024 * 1024;
const HEADER = "ROF FDB ";

export default function DrivePlan({ id }) {
  const { user } = useAuth();
  const { lang } = useLang();
  const [open, setOpen] = useState(false);
  if (user?.role !== "direction") return null;
  return <details className="min-w-0 text-sm sm:col-span-2" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer font-medium" style={accent} data-testid="drive-plan-open">
      {lang === "fr" ? "Aperçu du classement et contrôle local Archicad" : "Folder preview and local Archicad check"}
    </summary>
    {open && <Plan key={id} id={id} lang={lang} />}
  </details>;
}

function FolderList({ folders, parent, depth = 0 }) {
  const rows = folders.filter(item => item.parent === parent || (!depth && !item.parent));
  if (!rows.length || depth > 6) return null;
  return <ul className={depth ? "ml-2 mt-1 space-y-1 border-l pl-3" : "space-y-2"} style={border}>
    {rows.map(row => <li key={row.key} className="min-w-0 break-words">
      <div className="flex items-start gap-2">
        <Folder className="mt-0.5 shrink-0" size={15} style={accent} />
        <span style={depth ? muted : undefined}>{row.name}</span>
      </div>
      <FolderList folders={folders} parent={row.key} depth={depth + 1} />
    </li>)}
  </ul>;
}

function Plan({ id, lang }) {
  const fr = lang === "fr";
  const tr = (a, b) => fr ? a : b;
  const { data, isError, refetch } = useQuery({
    queryKey: ["drive-plan", id], retry: false, refetchOnWindowFocus: false,
    queryFn: async ({ signal }) => (await api.get("/projects/" + encodeURIComponent(id) + "/drive/plan",
      { signal, timeout: 20000 })).data,
  });
  if (isError) return <p role="alert" className="mt-3">
    {tr("Aperçu indisponible.", "Preview unavailable.")}{" "}
    <button type="button" className="underline" onClick={() => refetch()}>{tr("Réessayer", "Retry")}</button>
  </p>;
  if (!data) return <p role="status">{tr("Chargement…", "Loading…")}</p>;
  return <div data-testid="drive-plan" className="mt-3 grid min-w-0 gap-5 rounded-[10px] border p-4 lg:grid-cols-2"
    style={{ ...border, backgroundColor: "var(--surface)" }}>
    <div className="min-w-0">
      <h3 className="break-words font-semibold">SMK – Projets / {data.category}</h3>
      <p className="mb-4 mt-1 text-xs" style={muted}>
        {data.connected ? tr("Compte connecté.", "Account connected.")
          : data.configured ? tr("Compte non connecté.", "Not connected.") : tr("Drive non configuré.", "Drive not configured.")}{" "}
        {tr("Structure prévue pour ce projet. Cet aperçu ne consulte pas Google et ne crée aucun dossier.",
          "Planned folders for this project. This preview does not contact Google or create folders.")}
      </p>
      <FolderList folders={data.folders} parent="project" />
    </div>
    <div className="min-w-0 space-y-4">
      <section>
        <h3 className="mb-2 font-semibold">{tr("Exemples de classement", "Example destinations")}</h3>
        <dl className="space-y-1">
          {data.examples.map(({ extension, folder }) => <div key={extension} className="flex gap-2">
            <dt className="w-14 shrink-0 font-medium" style={accent}>{extension.toUpperCase()}</dt>
            <dd className="min-w-0 break-words">{folder}</dd>
          </div>)}
        </dl>
      </section>
      <LocalCheck destination={data.examples.find(item => item.extension === "pln")?.folder} fr={fr} />
    </div>
  </div>;
}

// Deliberately no API calls in this component. Only bytes read from the file
// selected by the user enter the digest. The file is released on completion.
function LocalCheck({ destination, fr }) {
  const tr = (a, b) => fr ? a : b;
  const current = useRef(null);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [progress, setProgress] = useState(null);
  useEffect(() => () => current.current?.abort(), []);
  function clear() {
    current.current?.abort();
    current.current = null;
    setError("");
    setProgress(null);
    setResult(null);
  }
  async function select(event) {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    clear();
    if (!/\.pln$/i.test(file.name) || file.size <= HEADER.length) return setError("format");
    if (file.size > 5 * 1024 * MIB) return setError("size");
    const job = new AbortController();
    current.current = job;
    setProgress(0);
    try {
      const prefix = await readBlock(file.slice(0, HEADER.length), job.signal);
      if (job.signal.aborted) return;
      if (String.fromCharCode(...prefix) !== HEADER) return setError("format");
      const digest = await fingerprint(file, 4 * MIB, job.signal, bytes => {
        if (!job.signal.aborted) setProgress(Math.floor(bytes / file.size * 100));
      });
      if (!job.signal.aborted) setResult({ digest, name: file.name, size: file.size });
    } catch {
      if (!job.signal.aborted) setError("read");
    } finally {
      if (current.current === job) {
        current.current = null;
        setProgress(null);
      }
    }
  }
  return <section className="min-w-0 space-y-3 border-t pt-4" style={border}>
    <h3 className="font-semibold">{tr("Contrôle local d’un fichier PLN", "Local PLN file check")}</h3>
    <p className="text-xs" style={muted}>
      {tr("Archicad 17 et versions ultérieures, 5 Gio maximum. Le fichier et son empreinte restent sur cet appareil. Aucun envoi à SMK ou à Google.",
        "Archicad 17 or later, up to 5 GiB. The file and digest stay on this device. Nothing is sent to SMK or Google.")}
    </p>
    <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 font-medium focus-within:ring" style={{ ...accent, ...border }}>
      <FileCheck2 size={16} /> {tr("Choisir un fichier PLN", "Choose PLN file")}
      <input type="file" accept=".pln" data-testid="drive-plan-file" className="sr-only" onChange={select} />
    </label>
    {progress !== null && <div role="status">
      {tr("Lecture locale", "Reading locally")} · {progress} %
      <progress max="100" value={progress} className="h-2 w-full" style={{ accentColor: "var(--org-accent)" }} />
    </div>}
    {error && <p role="alert" className="text-sm" style={{ color: "var(--danger)" }}>
      {error === "format" ? tr("En-tête PLN non reconnu. Vérifiez le format Archicad.", "PLN header not recognized. Check the Archicad format.")
        : error === "size" ? tr("Fichier supérieur à 5 Gio.", "File larger than 5 GiB.")
          : tr("Lecture impossible. Sélectionnez à nouveau le fichier.", "Cannot read this file. Select it again.")}
    </p>}
    {result && <div data-testid="drive-plan-result" role="status" className="space-y-2 text-sm">
      <p className="break-all font-medium">{result.name}</p>
      <p>{tr("En-tête PLN reconnu", "PLN header recognized")} · {(result.size / MIB).toLocaleString(fr ? "fr-FR" : "en",
        { maximumFractionDigits: 2 })} {fr ? "Mio" : "MiB"}</p>
      {destination && <p className="break-words">{tr("Destination possible", "Example destination")} · {destination}</p>}
      <p className="text-xs">SHA-256</p>
      <code className="block select-all break-all text-xs" data-testid="drive-plan-digest">{result.digest}</code>
      <p style={muted} className="text-xs">{tr("Ce contrôle ne valide ni le contenu du plan ni son ouverture dans Archicad.",
        "This check does not validate the plan or test whether Archicad can open it.")}</p>
    </div>}
    {(result || progress !== null) && <div>
      <button type="button" className="text-xs underline" data-testid="drive-plan-clear" onClick={clear}>
        {progress !== null ? tr("Arrêter la lecture", "Stop reading") : tr("Effacer le résultat", "Clear result")}
      </button>
    </div>}
  </section>;
}
