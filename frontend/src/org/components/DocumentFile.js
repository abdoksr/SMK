import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Download, Paperclip } from "lucide-react";
import { toast } from "sonner";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";

const formats = [".pdf", ".docx", ".xlsx", ".dwg", ".dxf", ".pln", ".ifc", ".skp", ".glb", ".jpg", ".jpeg", ".png"];
const path = id => "/documents/" + encodeURIComponent(id) + "/file";

export function validPrivateLink(value) {
  const link = value?.trim();
  if (!link || link.length > 4096 || !/^https:\/\/[^/%@?#]+(?:[/?#]|$)/i.test(link) || /[\s\\]/.test(link)) return false;
  try {
    const url = new URL(link);
    return !!url.hostname && !url.username && !url.password && url.port !== "0";
  } catch { return false; }
}

export function FilePicker({ onChange, disabled = false, onReject }) {
  const fr = useLang().lang === "fr";
  function select(e) {
    const file = e.target.files[0];
    if (file && (!file.size || file.size > 12000000 || !formats.some(ext => file.name.toLowerCase().endsWith(ext)))) {
      toast.error(file.size > 12000000 ?
        (fr ? "Au-delà de 12 Mo, utilisez un lien privé dans la fiche du document." : "Use a private link for files over 12 MB.") :
        (fr ? "Vérifiez le format et la taille du fichier." : "Check the file format and size."));
      e.target.value = "";
      onChange(null);
      onReject?.();
      return;
    }
    onChange(file || null);
  }
  return <label className="block min-w-0 text-xs" style={{ color: "var(--ink-muted)" }}>
    {fr ? "Pièce jointe · 12 Mo max." : "Attachment · up to 12 MB"}
    <input data-testid="document-file" type="file" accept={formats.join(",")} onChange={select} disabled={disabled}
      className="my-1 block w-full min-w-0 text-sm file:mr-2 file:rounded-md file:border-0 file:p-2 file:cursor-pointer" />
    PDF, Word, Excel, DWG, DXF, PLN (Archicad 17+), IFC, SKP, GLB, JPEG, PNG
  </label>;
}

export function uploadDocumentFile(id, file) {
  return api.put(path(id), file, { headers: {
    "Content-Type": "application/octet-stream", "X-File-Name": encodeURIComponent(file.name),
  } });
}

export default function DocumentFile({ documentId, attachment, readonly }) {
  const { lang, t } = useLang();
  const fr = lang === "fr";
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState(null);
  const [open, setOpen] = useState(false);

  async function transfer() {
    setBusy(true);
    try {
      if (attachment) {
        const { data } = await api.get(path(documentId), { responseType: "blob" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(data);
        a.download = attachment.name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 30000);
      } else {
        await uploadDocumentFile(documentId, file);
        await qc.invalidateQueries({ queryKey: ["documents"] });
        setFile(null);
        setOpen(false);
        toast.success(t("saved"));
      }
    } catch (e) {
      toast.error(typeof e.response?.data?.detail === "string" ? apiError(e.response.data.detail)
        : fr ? "Transfert impossible. Réessayez." : "Transfer failed. Try again.");
    } finally { setBusy(false); }
  }
  if (!attachment && readonly) return null;
  const action = "inline-flex max-w-full items-center gap-2 text-sm font-medium disabled:opacity-60";
  return <div className="mt-3 min-w-0" style={{ color: "var(--org-accent)" }}>
    {attachment ? <button type="button" className={action} disabled={busy} onClick={transfer}
        data-testid={"document-download-" + documentId}>
      <Download size={16} className="shrink-0" />
      <span className="break-all">{attachment.name}</span>
      <span className="shrink-0 text-xs">{Math.ceil(attachment.size / 1000)} {fr ? "Ko" : "KB"}</span>
    </button> : open ? <div className="space-y-2">
      <FilePicker onChange={setFile} disabled={busy} />
      <button type="button" className={action} disabled={busy || !file} onClick={transfer}>{busy ? "…" : t("save")}</button>
      <button type="button" className="ml-4 text-sm" disabled={busy} onClick={() => { setOpen(false); setFile(null); }}>{t("cancel")}</button>
    </div> : <button type="button" className={action} onClick={() => setOpen(true)}>
      <Paperclip size={15} />{fr ? "Joindre un fichier" : "Attach a file"}
    </button>}
  </div>;
}
