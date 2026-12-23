import DocumentFile, { validPrivateLink } from "./DocumentFile";
import { folderOptions } from "@/org/lib/documentFolders";
import { StatusBadge } from "@/org/components/StatusBadge";
import { useLang } from "@/org/context/LangContext";
import { FileText, ExternalLink, Trash2, CheckCircle2, AlertTriangle } from "lucide-react";

export function DocumentCard({ doc, isLatest, onDelete, onMove, moving, readonly }) {
  const { t, label, lang } = useLang();
  const fr = lang === "fr";
  const obsolete = doc.status === "obsolete";
  const remove = () => {
    const message = fr ? "Supprimer ce document et son éventuel fichier ?" : "Delete this document and its attached file?";
    if (window.confirm(message)) onDelete(doc.id);
  };
  return (
    <div data-testid={`document-card-${doc.id}`}
      className="rounded-[10px] border p-4 shadow-sm transition-shadow hover:shadow-md"
      style={{ backgroundColor: "var(--surface)", borderColor: "var(--org-border)", opacity: obsolete ? 0.55 : 1 }}>
      <div className="flex items-start gap-3">
        <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-[8px]" style={{ backgroundColor: "var(--bg)" }}>
          <FileText size={17} strokeWidth={1.5} style={{ color: "var(--ink-muted)" }} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h3 className="truncate text-sm font-semibold" style={{ color: "var(--ink)" }}>{doc.title}</h3>
            {doc.version && <span className="text-[11px]" style={{ color: "var(--ink-muted)" }}>{doc.version}</span>}
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <StatusBadge status={doc.status} />
            <span className="text-[11px]" style={{ color: "var(--ink-muted)" }}>{label(doc.category)}</span>
            {isLatest && !obsolete && (
              <span data-testid={`document-latest-${doc.id}`} className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium uppercase"
                style={{ backgroundColor: "var(--success)1F", color: "var(--success)" }}>
                <CheckCircle2 size={11} />{t("latest_version")}
              </span>
            )}
            {obsolete && (
              <span className="rounded-full px-2 py-0.5 text-[10px] font-medium uppercase" style={{ backgroundColor: "var(--danger)1F", color: "var(--danger)" }}>
                {t("obsolete_doc")}
              </span>
            )}
          </div>
        </div>
        <div className="flex items-center gap-1">
          {!readonly && <button data-testid={`document-delete-${doc.id}`} onClick={remove} className="rounded-md p-1.5 hover:bg-[var(--bg)]" aria-label={t("delete")}>
            <Trash2 size={15} strokeWidth={1.5} style={{ color: "var(--danger)" }} />
          </button>}
        </div>
      </div>
      {obsolete && (
        <p data-testid={`document-obsolete-warning-${doc.id}`} className="mt-2 flex items-center gap-1.5 text-[11px]" style={{ color: "var(--danger)" }}>
          <AlertTriangle size={12} strokeWidth={1.75} /> {t("obsolete_warning")}
        </p>
      )}
      {onMove && !readonly && <label className="mt-3 flex flex-wrap items-center gap-2 text-xs" style={{ color: "var(--ink-muted)" }}>
        {fr ? "Dossier" : "Folder"}
        <select className="min-w-0 max-w-full rounded-lg border px-2 py-1.5" disabled={moving}
          style={{ background: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" }}
          value={doc.folder || "other"} data-testid={`move-document-${doc.id}`}
          onChange={e => onMove({ id: doc.id, folder: e.target.value })}>
          {folderOptions(lang).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </label>}
      {doc.awaiting_file && <p className="mt-2 text-sm" style={{ color: "var(--danger)" }}>
        {fr ? "Fichier en attente" : "File pending"}
      </p>}
      {validPrivateLink(doc.external_link) ? <a data-testid={`document-link-${doc.id}`} href={doc.external_link} target="_blank" rel="noopener noreferrer"
        onClick={e => e.stopPropagation()} className="mt-3 inline-flex max-w-full items-center gap-2 break-all text-sm font-medium" style={{ color: "var(--org-accent)" }}>
        <ExternalLink size={15} className="shrink-0" />
        {fr ? "Ouvrir le lien" : "Open link"} · {new URL(doc.external_link).hostname}
      </a> : doc.external_link && <p className="mt-2 text-xs" style={{ color: "var(--danger)" }}>
        {fr ? "Ancien lien à vérifier avant utilisation" : "Review legacy link before use"}
      </p>}
      <DocumentFile documentId={doc.id} attachment={doc.attachment} readonly={readonly} />
      {doc.comment && <p className="mt-2 text-xs" style={{ color: "var(--ink-muted)" }}>{doc.comment}</p>}
    </div>
  );
}
