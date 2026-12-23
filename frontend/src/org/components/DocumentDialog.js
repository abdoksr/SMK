import { useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { Modal, Field, TextArea, SelectField, PrimaryBtn, GhostBtn } from "@/org/components/kit";
import { CONTRACT_CATEGORIES, DOCUMENT_CATEGORIES, DOCUMENT_STATUSES } from "@/org/lib/i18n";
import { folderOptions } from "@/org/lib/documentFolders";
import { FilePicker, uploadDocumentFile } from "./DocumentFile";
import { toast } from "sonner";

export function DocumentDialog({ defaultProject, defaultFolder = "", lockProject = false,
  initialVersion = "", initialTitle = "", onClose, onCreated, categories = DOCUMENT_CATEGORIES,
  defaultCategory = "plan", contractsOnly = false }) {
  const { t, label, lang } = useLang();
  const fr = lang === "fr";
  const { data: projects = [] } = useQuery({
    queryKey: ["projects-min"],
    queryFn: async () => (await api.get("/projects")).data,
  });
  const [form, setForm] = useState({
    title: initialTitle, project_id: defaultProject || "", category: defaultCategory,
    version: initialVersion, status: "brouillon", external_link: "", comment: "", folder: defaultFolder,
  });
  const [file, setFile] = useState(null);
  const [created, setCreated] = useState(null);
  const set = k => v => setForm(f => ({ ...f, [k]: v }));
  const mut = useMutation({
    retry: false,
    mutationFn: async () => {
      // Keep the creation response if uploading fails. Retrying sends the file only.
      const record = created || (await api.post("/documents", {
        ...form, title: form.title.trim(), project_id: form.project_id || null,
        folder: form.project_id && form.folder ? form.folder : null, awaiting_file: !!file,
      })).data;
      if (file) {
        setCreated(record);
        await uploadDocumentFile(record.id, file);
      }
      return record;
    },
    onSuccess: record => { toast.success(t("created")); onCreated(record); },
  });

  const close = () => {
    if (!mut.isPending) {
      if (created) onCreated(created);
      else onClose();
    }
  };
  const invalid = !form.title.trim() || (CONTRACT_CATEGORIES.includes(form.category) && !form.project_id);
  return (
    <Modal open onClose={close} title={t(contractsOnly ? "new_contract" : "new_document")} testId="document-dialog"
      footer={<><GhostBtn testId="cancel-document" onClick={close}>{t(created ? "close" : "cancel")}</GhostBtn>
        <PrimaryBtn testId="submit-document" disabled={invalid || mut.isPending || (created && !file)} onClick={() => mut.mutate()}>
          {t(mut.isPending ? "saving" : created ? "retry" : "create")}
        </PrimaryBtn></>}>
      <fieldset disabled={mut.isPending || !!created} className="flex min-w-0 flex-col gap-4">
        <Field label={t("title")} testId="document-title-input" value={form.title} onChange={set("title")} autoFocus />
        {lockProject && defaultProject
          ? <p className="text-sm" style={{ color: "var(--ink-muted)" }}>{projects.find(p => p.id === defaultProject)?.name}</p>
          : <SelectField label={t("project")} testId="document-project-select" value={form.project_id} onChange={set("project_id")}
            options={[{ value: "", label: t("unassigned") }, ...projects.map(p => ({ value: p.id, label: p.name }))]} />}
        <SelectField label={t("category")} testId="document-category-select" value={form.category} onChange={set("category")}
          options={categories.map(c => ({ value: c, label: label(c) }))} />
        {form.project_id && !contractsOnly &&
          <SelectField label={fr ? "Dossier du projet" : "Project folder"} testId="document-folder-select"
            value={form.folder} onChange={set("folder")}
            options={[{ value: "", label: fr ? "Automatique selon la catégorie" : "Automatic by category" }, ...folderOptions(lang)]} />}
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("version")} testId="document-version-input" value={form.version} onChange={set("version")} placeholder="V01" />
          <SelectField label={t("status")} testId="document-status-select" value={form.status} onChange={set("status")}
            options={DOCUMENT_STATUSES.map(s => ({ value: s, label: label(s) }))} />
        </div>
        <Field label={t("external_link")} testId="document-link-input" value={form.external_link} onChange={set("external_link")} placeholder="https://…" />
        <TextArea label={t("comment")} testId="document-comment-input" value={form.comment} onChange={set("comment")} rows={2} />
      </fieldset>
      <fieldset disabled={mut.isPending} className="min-w-0">
        <FilePicker onChange={setFile} />
      </fieldset>
      {mut.isError && <p role="alert" className="text-sm" style={{ color: "var(--danger)" }}>
        {created && (fr ? "Fiche enregistrée, fichier en attente. Réessayez ou complétez la fiche plus tard. "
          : "Record saved, file pending. Retry now or attach the file later. ")}
        {apiError(mut.error.response?.data?.detail || mut.error.message)}
      </p>}
    </Modal>
  );
}
