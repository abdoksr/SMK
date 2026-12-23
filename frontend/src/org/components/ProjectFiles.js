import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CloudUpload, Download } from "lucide-react";
import { useAuth } from "@/org/context/AuthContext";
import { useLang } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import { PrimaryBtn } from "./kit";

export default function ProjectFiles({ id }) {
  const { user } = useAuth();
  const fr = useLang().lang === "fr";
  const [open, setOpen] = useState(false);
  if (user?.role !== "direction") return null;
  return <details className="sm:col-span-2 min-w-0 text-sm" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary data-testid="project-files-open" className="cursor-pointer font-medium" style={{ color: "var(--org-accent)" }}>
      {fr ? "Pièces du projet · Export ZIP et Google Drive" : "Project files · ZIP export and Google Drive"}
    </summary>
    {open && <FileSelection id={id} fr={fr} />}
  </details>;
}

function FileSelection({ id, fr }) {
  const tr = (a, b) => fr ? a : b;
  const path = "/projects/" + id + "/drive";
  const [selection, setSelection] = useState([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const running = useRef(null);
  useEffect(() => () => running.current?.abort(), []);
  const { data, refetch, isError, isFetching } = useQuery({
    queryKey: ["project-files", id], gcTime: 0, retry: false,
    queryFn: async ({ signal }) => (await api.get(path + "/files", { signal, timeout: 30000 })).data,
  });
  const items = data?.items || [];
  const selected = items.filter(item => selection.includes(item.id));
  const pending = selected.filter(item => item.status !== "copied");
  const ready = data?.state === "ready";
  const limit = selected.length > 500;
  const disabled = !!busy || isError || isFetching;
  const refresh = <button type="button" className="underline" disabled={!!busy || isFetching}
    onClick={() => refetch()}>{tr("Actualiser", "Refresh")}</button>;

  async function perform(action) {
    if (running.current) return;
    const enable = !data.automatic;
    if (action === "copy" && !window.confirm(tr(
      "Copier sur le Drive du studio les pièces sélectionnées, y compris les documents confidentiels éventuels ? Nombre de fichiers : ",
      "Copy the selected files to the studio Drive, including any confidential files? File count: ") + pending.length)) return;
    if (action === "auto" && enable && !window.confirm(tr(
      "Copier automatiquement sur le Drive du studio les nouvelles pièces de ce projet, y compris les documents confidentiels, les contrats et les PV validés ?",
      "Automatically copy new project files, including confidential documents, contracts and approved reports, to the studio Drive?"))) return;
    const control = new AbortController();
    running.current = control;
    const config = { signal: control.signal, timeout: 150000 };
    setBusy("…");
    setError("");
    setResult("");
    try {
      if (action === "zip") {
        const response = await api.post(path + "/archive", { keys: selected.map(x => x.id) },
          { ...config, responseType: "blob" });
        const url = URL.createObjectURL(response.data);
        const a = document.createElement("a");
        a.download = "SMK-" + id + ".zip";
        a.href = url;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 60000);
      } else if (action === "auto") {
        await api.put(path + "/automatic", { enabled: enable }, config);
      } else {
        for (const [index, item] of pending.entries()) {
          if (control.signal.aborted) return;
          setBusy(tr("Copie ", "Copying ") + (index + 1) + " / " + pending.length);
          const response = await api.post(path + "/files/" + item.id, null, config);
          if (!response.data.complete) throw new Error();
          setSelection(s => s.filter(key => key !== item.id));
        }
        setResult(tr("Copie terminée.", "Copy complete."));
      }
    } catch (e) {
      if (!control.signal.aborted) setError(e.response?.status === 413
        ? tr("Le ZIP dépasse 100 Mio. Sélectionnez moins de fichiers.", "ZIP exceeds 100 MiB. Select fewer files.")
        : tr("Opération interrompue. Vérifiez la sélection et les accès, puis réessayez. Les originaux sont conservés.",
          "Action interrupted. Check the selection and permissions, then retry. Originals are preserved."));
    } finally {
      if (!control.signal.aborted) {
        await refetch();
        setBusy("");
      }
      running.current = null;
    }
  }

  if (isError) return <p role="alert">{tr("Pièces indisponibles.", "Files unavailable.")} {refresh}</p>;
  if (!data) return <p role="status">…</p>;
  return <div className="mt-3 space-y-3 rounded-xl border p-3" style={{ borderColor: "var(--org-border)", background: "var(--surface)" }}>
    <p style={{ color: "var(--ink-muted)" }}>
      {tr("Pièces jointes, versions des contrats et PV validés. Les liens externes et les fichiers stockés uniquement sur Drive sont exclus. ZIP limité à 500 fichiers et 100 Mio.",
        "Attachments, contract versions and approved reports. External links and Drive-only files are excluded. ZIP limit of 500 files and 100 MiB.")} {refresh}
    </p>
    {(ready || data.automatic) && <label className="flex items-center gap-2">
      <input type="checkbox" data-testid="project-files-auto" checked={data.automatic} disabled={disabled}
        onChange={() => perform("auto")} />
      {tr("Copier sur Drive les nouvelles pièces de ce projet", "Copy new files for this project to Drive")}
    </label>}
    {!items.length ? <p>{tr("Aucune pièce à exporter.", "No files to export.")}</p> : <>
      <label className="flex items-center gap-2 font-medium">
        <input type="checkbox" data-testid="project-files-all" checked={selected.length === items.length}
          disabled={disabled} onChange={e => setSelection(e.target.checked ? items.map(x => x.id) : [])} />
        {tr("Tout sélectionner", "Select all")} ({selected.length}/{items.length})
      </label>
      <ul className="max-h-72 overflow-auto">
        {items.map(item => <li key={item.id} className="border-t py-2" style={{ borderColor: "var(--org-border)" }}>
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" disabled={disabled} checked={selection.includes(item.id)}
              onChange={e => setSelection(e.target.checked ? [...selection, item.id] : selection.filter(x => x !== item.id))} />
            <span className="min-w-0 break-words">{item.title} · {item.name}
              <span className="block text-xs" style={{ color: "var(--ink-muted)" }}>{item.path || tr("Projet", "Project")}</span>
            </span>
          </label>
          {item.status === "copied" && <a className="ml-5 underline" href={item.url} rel="noopener noreferrer" target="_blank">
            {tr("Copie Drive", "Drive copy")}</a>}
          {item.status === "retry" && <span className="ml-5">{tr("Copie à reprendre", "Retry copy")}</span>}
        </li>)}
      </ul>
      <div className="flex flex-wrap gap-2">
        <PrimaryBtn testId="project-files-zip" disabled={disabled || !selected.length || limit} onClick={() => perform("zip")}>
          <Download size={16} />{tr("Télécharger le ZIP", "Download ZIP")}
        </PrimaryBtn>
        {ready && <PrimaryBtn testId="project-files-copy" disabled={disabled || !pending.length} onClick={() => perform("copy")}>
          <CloudUpload size={16} />{tr("Copier sur Drive", "Copy to Drive")} ({pending.length})
        </PrimaryBtn>}
      </div>
      {limit && <p>{tr("Sélectionnez au maximum 500 pièces par ZIP.", "Select up to 500 files per ZIP.")}</p>}
    </>}
    {error && <p role="alert">{error}</p>}
    <p role="status">{busy || result}</p>
  </div>;
}
