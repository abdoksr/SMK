import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { CloudUpload } from "lucide-react";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { FOLDERS as folders } from "@/org/lib/documentFolders";
import { DOCUMENT_CATEGORIES } from "@/org/lib/i18n";
import { Field, GhostBtn, Modal, PrimaryBtn, SelectField } from "./kit";
import { fingerprint, sameFile, sendToDrive, uploadsPath } from "./driveTransfer";

function suggestCategory(folder, file) {
  const ext = file?.name.split(".").pop().toLowerCase();
  if (folder === "aps" && ext === "dwg") return "dwg";
  if (folder === "aps" && ["pln", "dxf"].includes(ext)) return "plan";
  if (folder === "3d" && ["glb", "pln", "ifc", "skp"].includes(ext)) return "maquette_3d";
  return folders.find(f => f.id === folder)?.category || "plan";
}

const muted = { color: "var(--ink-muted)" };
const accent = { color: "var(--org-accent)" };
const percent = (n, size) => Math.floor(100 * n / size);
function sizeLabel(size, fr) {
  const power = size >= 1024 ** 3 ? 3 : size >= 1024 ** 2 ? 2 : size >= 1024 ? 1 : 0;
  const units = fr ? ["o", "Kio", "Mio", "Gio"] : ["B", "KiB", "MiB", "GiB"];
  return (size / (1024 ** power)).toLocaleString(fr ? "fr-FR" : "en", { maximumFractionDigits: 2 }) + " " + units[power];
}

export default function DriveUpload({ projectId, defaultFolder, onUploaded }) {
  const [open, setOpen] = useState(false);
  const fr = useLang().lang === "fr";
  const title = fr ? "Déposer sur Drive" : "Upload to Drive";
  return <>
    <button type="button" data-testid="drive-upload-open" onClick={() => setOpen(true)}
      className="inline-flex items-center gap-1.5 text-sm font-medium" style={accent}>
      <CloudUpload size={17} />{title}
    </button>
    {open && <DriveDialog title={title} projectId={projectId} defaultFolder={defaultFolder}
      onUploaded={onUploaded} close={() => setOpen(false)} />}
  </>;
}

function DriveDialog({ title, projectId, defaultFolder, onUploaded, close }) {
  const { lang, t } = useLang();
  const fr = lang === "fr";
  const path = uploadsPath(projectId);
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["drive-uploads", projectId], retry: false, gcTime: 0,
    refetchOnWindowFocus: false, refetchOnReconnect: false, networkMode: "always",
    queryFn: async ({ signal }) => (await api.get(path, { signal, timeout: 20000 })).data,
  });
  const ready = data?.state === "ready" && Number.isSafeInteger(data.chunk_size) &&
    data.chunk_size > 0 && data.chunk_size <= 16 * 1024 * 1024 && Number.isSafeInteger(data.max_size) &&
    data.max_size > 0 && Array.isArray(data.extensions) && !!data.extensions.length && Array.isArray(data.pending);
  if (!isError && ready) return <Transfer path={path} defaultFolder={defaultFolder} options={data}
    close={close} title={title} onUploaded={onUploaded} />;
  return <Modal open title={title} testId="drive-upload-dialog" onClose={close}>
    {isPending ? <p role="status">{t("loading")}</p> : <>
      <p role="status" className="text-sm">
        {isError ? (fr ? "Impossible de vérifier l’accès à Drive." : "Could not check Drive access.")
          : data?.state === "running" ? (fr ? "Création des dossiers en cours." : "Creating project folders.")
            : (fr ? "Le dossier privé du cabinet n’est pas encore disponible." : "The studio’s private folder is not available yet.")}
      </p>
      <Link className="text-sm font-medium underline" style={accent} to="?tab=overview">
        {fr ? "Vérifier Google Drive dans la vue d’ensemble" : "Check Google Drive in the overview"}
      </Link>
      <p className="text-xs" style={muted}>
        {fr ? "Vous pouvez aussi créer une fiche avec un lien HTTPS privé dans Nouveau document."
          : "You can also add a private HTTPS link under New document."}
      </p>
      <div><GhostBtn onClick={() => refetch()}>{t("retry")}</GhostBtn></div>
    </>}
  </Modal>;
}

function Transfer({ path, defaultFolder, options, title, close, onUploaded }) {
  const { lang, label, t } = useLang();
  const fr = lang === "fr";
  const tr = (a, b) => fr ? a : b;
  const qc = useQueryClient();
  const controller = useRef(null);
  const initial = folders.find(f => f.id === defaultFolder);
  const [folder, setFolder] = useState(initial?.id || "");
  const [chosenCategory, setCategory] = useState("");
  const [name, setName] = useState("");
  const [job, setJob] = useState(null);
  const [file, setFile] = useState(null);
  const category = chosenCategory || suggestCategory(folder, file);
  const [stage, setStage] = useState("idle");
  const [error, setError] = useState("");
  const [checked, setChecked] = useState(0);
  const [offline, setOffline] = useState(navigator.onLine === false);
  const busy = stage === "checking" || stage === "sending";
  const pending = options.pending.filter(item => !item.complete);
  const failed = {
    file: tr("Vérifiez le format et la taille du fichier.", "Check the file format and size."),
    different: tr("Sélectionnez le fichier d’origine, sans modification.", "Select the original, unchanged file."),
    read: tr("Lecture impossible. Sélectionnez le fichier à nouveau.", "Cannot read this file. Please select it again."),
    access: tr("Vérifiez le compte et les autorisations Drive dans la vue d’ensemble.", "Check your Drive account and permissions in the overview."),
    network: tr("Envoi interrompu. Vérifiez la connexion puis reprenez.", "Transfer interrupted. Check your connection and resume."),
    state: tr("Avancement non confirmé. Reprenez pour vérifier la dernière partie reçue.", "Progress not confirmed. Resume to check the last part received."),
    invalid: tr("Fichier ou informations refusés. Vérifiez le format, le titre et le dossier.", "File or details rejected. Check the format, title and folder."),
    conflict: tr("Un dépôt de ce fichier existe déjà. Vérifiez le titre, la catégorie et les transferts à reprendre.", "This file was previously submitted. Check the title, category and unfinished uploads."),
    retry: tr("Drive est indisponible. Réessayez dans un instant.", "Drive is unavailable. Try again shortly."),
  };

  function pause() {
    if (!controller.current) return;
    controller.current.abort();
    controller.current = null;
    setStage("paused");
  }

  useEffect(() => {
    function lost() { setOffline(true); pause(); }
    function online() { setOffline(false); }
    window.addEventListener("offline", lost);
    window.addEventListener("online", online);
    return () => {
      window.removeEventListener("offline", lost);
      window.removeEventListener("online", online);
      controller.current?.abort();
    };
  }, []);

  function resume(item) {
    setJob(item);
    setFile(null);
    setFolder(item?.folder || initial?.id || "");
    setCategory(item?.category || "");
    setName(item?.title || "");
    setStage(item ? "paused" : "idle");
    setError("");
  }

  function choose(event) {
    const picked = event.target.files[0];
    event.target.value = "";
    if (!picked) return;
    setFile(null);
    setError("");
    const ext = picked.name.split(".").pop().toLowerCase();
    if (!picked.size || picked.size > options.max_size || !picked.name.includes(".") ||
        !options.extensions.includes(ext)) return setError("file");
    if (job && (picked.name !== job.name || picked.size !== job.size)) return setError("different");
    setFile(picked);
    const withoutExtension = filename => filename.replace(/\.[^.]+$/, "");
    if (!job && (!name.trim() || (file && name === withoutExtension(file.name)))) setName(withoutExtension(picked.name));
  }

  async function start() {
    if (controller.current || offline || !file || !folder || !name.trim()) return;
    const current = new AbortController();
    controller.current = current;
    const { signal } = current;
    setStage("checking");
    setChecked(0);
    setError("");
    try {
      const digest = await fingerprint(file, options.chunk_size, signal, setChecked);
      if (signal.aborted) return;
      const item = { name: file.name, size: file.size, folder, category, title: name.trim(), sha256: digest };
      if (job && !sameFile(job, item)) {
        setFile(null);
        setError("different");
        setStage("paused");
        return;
      }
      const match = job || pending.find(p => sameFile(p, item));
      if (match && (match.title !== item.title || match.category !== item.category)) {
        setError("conflict");
        setStage("idle");
        return;
      }
      const request = match || { ...item, id: crypto.randomUUID(), offset: 0 };
      setJob(request);
      setName(request.title);
      setCategory(request.category);
      setStage("sending");
      await sendToDrive(path, request, options.chunk_size, file, signal, setJob);
      if (signal.aborted) return;
      setFile(null);
      setStage("done");
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["drive"] });
      onUploaded?.(folder);
    } catch (err) {
      if (signal.aborted) return;
      const code = err.response?.status;
      const detail = err.response?.data?.detail;
      const conflict = code === 409 && typeof detail === "string" && detail.includes("autres paramètres");
      const access = code === 409 && typeof detail === "string" && /autorisations|compte|connectez/i.test(detail);
      if (access || code === 401 || code === 403) setError("access");
      else if (conflict) setError("conflict");
      else if (err.message === "read") setError("read");
      else if (err.message === "state" || code === 409) setError("state");
      else if ([413, 415, 422].includes(code)) setError("invalid");
      else setError(code ? "retry" : "network");
      setStage("paused");
    } finally {
      if (controller.current === current) controller.current = null;
    }
  }

  const prompt = tr("Sélectionnez le fichier d’origine pour reprendre.", "Select the original file to resume.");
  const total = job?.size || file?.size;
  const progress = stage === "checking" ? checked : job?.offset || 0;
  const done = stage === "done";
  const exit = () => { if (!controller.current) close(); };
  return <Modal open title={title} testId="drive-upload-dialog" onClose={exit} footer={
    busy ? <GhostBtn testId="drive-upload-pause" onClick={pause}>{tr("Mettre en pause", "Pause")}</GhostBtn> : <>
      <GhostBtn onClick={exit}>{t("close")}</GhostBtn>
      {!done && <PrimaryBtn testId="drive-upload-start" disabled={offline || !folder || !file || !name.trim()} onClick={start}>
        {job || stage === "paused" ? tr("Reprendre", "Resume") : tr("Déposer", "Upload")}
      </PrimaryBtn>}
    </>
  }>
    {done ? <div className="space-y-2 text-sm" role="status" data-testid="drive-upload-success">
      <p className="break-all font-medium">{job.name}</p>
      <p>{tr("Fichier déposé sur le Drive du cabinet et lié au projet.", "File uploaded to the studio’s Drive and linked to this project.")}</p>
      {/^https:\/\/drive\.google\.com\//.test(job.url) && <a href={job.url} rel="noopener noreferrer" target="_blank"
        className="inline-flex underline" style={accent}>{tr("Ouvrir dans Drive", "Open in Drive")}</a>}
    </div> : <>
      {pending.length > 0 && !job && !busy && <div className="space-y-2 text-sm">
        <h3 className="font-medium">{tr("Dépôts à reprendre", "Unfinished uploads")}</h3>
        {pending.map(item => <button type="button" key={item.id} data-testid="drive-upload-pending"
          className="flex w-full items-center justify-between gap-2 rounded-lg border p-2 text-left"
          style={{ borderColor: "var(--org-border)" }} onClick={() => resume(item)}>
          <span className="min-w-0 break-all">{item.name}
            <span className="block text-xs" style={muted}>{folders.find(f => f.id === item.folder)?.[lang]}</span>
          </span>
          <span className="shrink-0 tabular-nums" style={accent}>{percent(item.offset, item.size)} %</span>
        </button>)}
      </div>}
      <fieldset disabled={busy || !!job} className="min-w-0 space-y-3">
        <SelectField testId="drive-upload-folder" label={tr("Dossier du projet", "Project folder")} value={folder}
          onChange={id => { setFolder(id); setCategory(""); }}
          options={[{ value: "", label: tr("Choisir un dossier", "Choose a folder") },
            ...folders.map(f => ({ value: f.id, label: f[lang] }))]} />
        <Field testId="drive-upload-title" label={t("title")} value={name} onChange={setName} />
        <SelectField testId="drive-upload-category" label={t("category")} value={category} onChange={setCategory}
          options={DOCUMENT_CATEGORIES.map(c => ({ value: c, label: label(c) }))} />
      </fieldset>
      {job && !busy && <div className="text-xs" style={muted}>
        {!file && <p>{prompt}</p>}
        <button type="button" className="underline" onClick={() => resume(null)} data-testid="drive-upload-other">
          {tr("Préparer un autre dépôt", "Start another upload")}
        </button>
      </div>}
      {!busy && <label className="block min-w-0 text-xs" style={muted}>
        <span className="mb-1.5 inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium focus-within:ring"
          style={{ ...accent, borderColor: "var(--org-border)" }}>
          <CloudUpload size={16} />
          {file ? tr("Changer de fichier", "Change file") : tr("Choisir un fichier", "Choose file")}
          <input type="file" data-testid="drive-upload-file" accept={options.extensions.map(ext => "." + ext).join(",")}
            onChange={choose} className="sr-only" />
        </span>
        <span className="block">{sizeLabel(options.max_size, fr)} max. · {options.extensions.join(", ").toUpperCase()}</span>
      </label>}
      {total > 0 && <div className="space-y-1 text-sm">
        <p className="break-all font-medium">{file?.name || job?.name} · {sizeLabel(total, fr)}</p>
        {(busy || job) && <>
          <div className="flex justify-between gap-2 text-xs" style={muted}>
            <span role="status">{stage === "checking" ? tr("Vérification du fichier", "Checking file")
              : busy ? tr("Dépôt sur Drive", "Uploading to Drive") : tr("En pause", "Paused")}</span>
            <span className="tabular-nums">{percent(progress, total)} %</span>
          </div>
          <progress className="h-2 w-full" style={{ accentColor: "var(--org-accent)" }}
            aria-label={tr("Progression", "Progress")} data-testid="drive-upload-progress" max={total} value={progress} />
        </>}
      </div>}
      <p className="text-xs" style={muted}>
        {busy ? tr("Mettez en pause avant de fermer cette fenêtre.", "Pause before closing this dialog.")
          : tr("Après une interruption, sélectionnez à nouveau le même fichier pour reprendre le dépôt privé.",
            "After an interruption, select the same file again to resume the private upload.")}
      </p>
      {(offline || error) && <p role="alert" className="text-sm" style={{ color: "var(--danger)" }}>
        {offline ? tr("Hors connexion. Reprenez une fois le réseau rétabli.", "Offline. Resume once you reconnect.") : failed[error]}
      </p>}
    </>}
  </Modal>;
}
