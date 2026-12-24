import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { PrimaryBtn, GhostBtn } from "./kit";

const types = { docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document", pdf: "application/pdf" };

function PreviewFiles({ preview, tr }) {
  const [files, setFiles] = useState(null);
  useEffect(() => {
    const urls = {};
    for (const [fmt, type] of Object.entries(types)) {
      const bytes = Uint8Array.from(atob(preview[fmt]), c => c.charCodeAt(0));
      urls[fmt] = URL.createObjectURL(new Blob([bytes], { type }));
    }
    setFiles(urls);
    return () => Object.values(urls).forEach(url => URL.revokeObjectURL(url));
  }, [preview]);
  if (!files) return null;
  return <>
    <div className="flex flex-wrap items-center gap-4">
      {Object.entries(files).map(([fmt, url]) =>
        <a className="inline-flex items-center gap-1 py-2 font-medium underline"
          data-testid={"contract-preview-" + fmt} key={fmt} href={url} download={(preview.layout ? "SMK-ESSAI" : "SMK-APERCU-V" + preview.version) + "." + fmt}>
          <Download size={15} />{tr("Aperçu", "Preview")} {fmt === "pdf" ? "PDF" : "Word"}
        </a>)}
    </div>
    {navigator.pdfViewerEnabled === true
      ? <iframe title={tr("Aperçu du contrat PDF", "Agreement PDF preview")} className="h-[55vh] w-full rounded-lg border"
          src={files.pdf} referrerPolicy="no-referrer" />
      : <p data-testid="contract-download-help" className="text-sm" style={{ color: "var(--ink-muted)" }}>
          {preview.layout ? tr("Ouvrez l’aperçu PDF téléchargé pour vérifier le rendu.", "Open the downloaded PDF to check the layout.") : tr("Sélectionnez « Aperçu PDF » puis ouvrez le fichier téléchargé pour vérifier la mise en page avant de confirmer.",
            "Select “Preview PDF” and open the downloaded file to check the layout before confirming.")}
        </p>}
  </>;
}

export function encodedSource(file) {
  if (!file) return Promise.resolve("");
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = reader.onabort = () => reject(new Error("File unavailable"));
    reader.readAsDataURL(file);
  });
}

export default function ContractReview({ preview, tr, onConfirm, onCancel, busy, children }) {
  const [accepted, accept] = useState(false);
  const [expired, expire] = useState(false);
  useEffect(() => {
    if (!preview.ready || preview.layout) return;
    const timer = setTimeout(() => expire(true), Math.max(0, preview.expires * 1000 - Date.now()));
    return () => clearTimeout(timer);
  }, [preview]);
  const tags = keys => keys.map(k => "{{" + k + "}}").join(", ");
  const version = "V" + preview.version;
  return <section className="space-y-3 rounded-lg border p-3" data-testid="contract-review"
    style={{ borderColor: "var(--org-border)" }}>
    <h4 className="font-semibold">{preview.layout ? tr("Essai de mise en page", "Layout test") : tr("Vérification du gabarit", "Template review") + " · " + version}</h4>
    {preview.layout && <p data-testid="layout-notice">{preview.sample && tr("Exemple sans clauses. ", "Sample without clauses. ")}
      {tr("Les balises sont remplacées par des libellés fictifs. Ce document n’a aucune valeur contractuelle.",
          "Tags use placeholder text. This document has no contractual value.")}</p>}
    <p className="text-xs">{tr("Aucune version créée. Le gabarit du studio reste inchangé.",
      "No version created. The studio template is unchanged.")}</p>
    {!preview.ready && <div role="alert" data-testid="contract-diagnostics" className="space-y-2 break-words" style={{ color: "var(--danger)" }}>
      {!preview.used.length && <p>{tr("Ajoutez au moins une balise reconnue au gabarit.", "Add at least one recognized tag to the template.")}</p>}
      {!!preview.unknown.length && <p>{tr("Balises inconnues", "Unknown tags")} · {tags(preview.unknown)}</p>}
      {!!preview.malformed && <p>{tr("Balises incomplètes ou vides", "Incomplete or empty tags")} · {preview.malformed}</p>}
      {!!preview.missing_values.length && <p>{tr("Données du projet à compléter", "Missing project data")} · {tags(preview.missing_values)}</p>}
    </div>}
    {!!preview.used.length && <p className="break-words text-xs">{tr("Balises trouvées", "Detected tags")} · {tags(preview.used)}</p>}
    {!!preview.unused.length && <p className="break-words text-xs" style={{ color: "var(--ink-muted)" }}>
      {tr("Balises absentes du gabarit, à vérifier selon vos besoins", "Tags absent from the template, review as needed")} · {tags(preview.unused)}
    </p>}
    {preview.ready && <>
      {children}
      <PreviewFiles preview={preview} tr={tr} />
      {preview.layout ? null : expired ? <p role="alert">{tr("Aperçu expiré. Préparez un nouvel aperçu.", "Preview expired. Prepare a new preview.")}</p> :
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" data-testid="accept-contract" checked={accepted}
            onChange={e => accept(e.target.checked)} />
          <span>{tr("J’ai vérifié l’aperçu de ", "I reviewed the preview of ")}{version}.
            {preview.uploaded && (preview.replacing ?
              tr(" Je confirme le remplacement du gabarit pour tous les projets du studio.", " I confirm replacement of the template for all studio projects.") :
              tr(" Je confirme l’enregistrement du gabarit pour tous les projets du studio.", " I confirm saving the template for all studio projects."))}
          </span>
        </label>}
    </>}
    <div className="flex flex-wrap gap-3">
      {preview.ready && !preview.layout && <PrimaryBtn testId="confirm-contract" disabled={!accepted || expired || busy} onClick={onConfirm}>
        {tr("Créer la version", "Create version")} {version}
      </PrimaryBtn>}
      <GhostBtn testId="cancel-contract-preview" onClick={onCancel}>{tr("Fermer sans enregistrer", "Close without saving")}</GhostBtn>
    </div>
  </section>;
}
