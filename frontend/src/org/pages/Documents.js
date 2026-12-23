import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { useAuth } from "@/org/context/AuthContext";
import { DocumentCard } from "@/org/components/DocumentCard";
import { EmptyState } from "@/org/components/EmptyState";
import { PrimaryBtn } from "@/org/components/kit";
import { DocumentDialog } from "@/org/components/DocumentDialog";
import { GeneratedDocuments, useGeneratedDocuments } from "@/org/components/GeneratedDocuments";
import { ProjectFolders } from "@/org/components/ProjectFolders";
import { FOLDERS, latestDocumentIds } from "@/org/lib/documentFolders";
import { CONTRACT_CATEGORIES, DOCUMENT_CATEGORIES } from "@/org/lib/i18n";
import { toast } from "sonner";
import { Plus, FileText, ArrowRight } from "lucide-react";

export default function Documents({ embeddedProjectId, contractsOnly = false }) {
  const categories = contractsOnly ? CONTRACT_CATEGORIES : DOCUMENT_CATEGORIES;
  const { t, label, lang } = useLang();
  const { user } = useAuth();
  const readonly = user?.role === "viewer";
  const direction = user?.role === "direction";
  const fr = lang === "fr";
  const qc = useQueryClient();
  const [category, setCategory] = useState("");
  const [folder, setFolder] = useState("");
  const [projectId, setProjectId] = useState("");
  const [open, setOpen] = useState(false);
  const effProject = embeddedProjectId || projectId;
  const showFolders = !!embeddedProjectId && !contractsOnly;
  const activeFolder = showFolders && FOLDERS.find(f => f.id === folder);
  const generated = useGeneratedDocuments(showFolders ? embeddedProjectId : null, direction);
  const generatedCategory = { site: "pv_chantier", contracts: "contrat_initial" };
  const originals = showFolders ? Object.keys(generatedCategory).filter(id =>
    (!activeFolder || id === folder) && (!category || category === generatedCategory[id]) && generated[id]) : [];
  const hasOriginals = originals.some(id => generated[id].data?.length || generated[id].isLoading || generated[id].isError);
  const selectFolder = value => { setFolder(value); setCategory(""); };

  const { data: projects = [] } = useQuery({
    queryKey: ["projects-min"], queryFn: async () => (await api.get("/projects")).data,
  });
  const { data: records = [], isLoading, isError, refetch } = useQuery({
    queryKey: ["documents", effProject],
    queryFn: async () => (await api.get("/documents", { params: effProject ? { project_id: effProject } : {} })).data,
  });
  const docs = records.filter(d =>
    (!contractsOnly || CONTRACT_CATEGORIES.includes(d.category)) &&
    (!activeFolder || d.folder === activeFolder.id) &&
    (!category || d.category === category));
  const latestIds = latestDocumentIds(docs);
  const refresh = () => qc.invalidateQueries({ queryKey: ["documents"] });
  const onError = e => toast.error(apiError(e.response?.data?.detail));
  const del = useMutation({
    mutationFn: id => api.delete(`/documents/${id}`),
    onSuccess: () => { refresh(); toast.success(t("deleted")); },
    onError,
  });
  const move = useMutation({
    mutationFn: ({ id, folder }) => api.put(`/documents/${id}`, { folder }),
    onSuccess: async (_, { folder }) => {
      await refresh();
      const destination = FOLDERS.find(f => f.id === folder);
      toast.success((fr ? "Classé dans " : "Moved to ") + destination[lang]);
    },
    onError,
  });
  const create = !readonly && <PrimaryBtn testId="new-document-btn" onClick={() => setOpen(true)}>
    <Plus size={16} /> {t(contractsOnly ? "new_contract" : "new_document")}
  </PrimaryBtn>;
  const selectStyle = { backgroundColor: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" };
  const selectClass = "min-w-0 max-w-full rounded-[8px] border px-3 py-2 text-sm outline-none";
  const shortcutProject = projectId || (projects.length === 1 ? projects[0].id : "");
  const generator = contractsOnly && direction;

  return (
    <div className={embeddedProjectId ? "" : "mx-auto max-w-5xl"}>
      {!embeddedProjectId && <>
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-[28px] font-semibold md:text-[32px]" style={{ color: "var(--ink)" }}>{t(contractsOnly ? "contracts" : "documents")}</h1>
          {create}
        </div>
        <div className="mb-5 rounded-[10px] border p-4" style={selectStyle}>
          <h2 className="mb-2 text-sm font-semibold">
            {generator ? (fr ? "Générer un contrat Word et PDF" : "Generate a Word and PDF agreement")
              : (fr ? "Dossiers par projet" : "Project folders")}
          </h2>
          <div className="flex flex-wrap items-center gap-3">
            <select data-testid="filter-doc-project" value={projectId} onChange={e => setProjectId(e.target.value)}
              aria-label={t("project")} className={selectClass} style={selectStyle}>
              <option value="">{t("all_projects")}</option>
              {projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            {shortcutProject ? <Link data-testid="open-project-documents"
              className="inline-flex items-center gap-2 rounded-[8px] px-3 py-2 text-sm font-medium text-white"
              style={{ backgroundColor: "var(--org-accent)" }}
              to={`/projects/${encodeURIComponent(shortcutProject)}?tab=${generator ? "contracts" : "documents"}`}>
              {generator ? (fr ? "Ouvrir le générateur" : "Open generator") : (fr ? "Ouvrir les dossiers" : "Open folders")}
              <ArrowRight size={15} />
            </Link> : <span className="text-sm" style={{ color: "var(--ink-muted)" }}>
              {fr ? "Sélectionnez un projet pour continuer." : "Select a project to continue."}
            </span>}
          </div>
        </div>
      </>}
      {showFolders && !isLoading && !isError && <ProjectFolders projectId={embeddedProjectId} records={records} selected={folder}
        onSelect={selectFolder} direction={direction} generated={generated} />}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <select data-testid="filter-doc-category" aria-label={t("category")} value={category}
          onChange={e => setCategory(e.target.value)} className={selectClass} style={selectStyle}>
          <option value="">{t(contractsOnly ? "all_contracts" : "all_categories")}</option>
          {categories.map(c => <option key={c} value={c}>{label(c)}</option>)}
        </select>
        {embeddedProjectId && create}
      </div>
      {originals.map(id => <GeneratedDocuments key={id} projectId={embeddedProjectId} folder={id} query={generated[id]} />)}
      {isLoading ? <p style={{ color: "var(--ink-muted)" }}>{t("loading")}</p>
        : isError ? <button className="text-sm underline" onClick={() => refetch()}>{t("retry")}</button>
        : docs.length === 0 && hasOriginals ? null
        : docs.length === 0 ? <EmptyState icon={FileText} title={contractsOnly ? (fr ? "Aucun exemplaire déposé" : "No copies filed") : t("no_documents")} />
        : <div className="flex flex-col gap-3">
          {docs.map(d => <DocumentCard key={d.id} doc={d} isLatest={latestIds.has(d.id)} readonly={readonly}
            onDelete={del.mutate} moving={move.isPending} onMove={showFolders ? move.mutate : undefined} />)}
        </div>}

      {open && <DocumentDialog categories={categories} contractsOnly={contractsOnly} lockProject={!!embeddedProjectId}
        defaultFolder={activeFolder?.id || ""}
        defaultCategory={category || activeFolder?.category || (contractsOnly ? CONTRACT_CATEGORIES[0] : "plan")}
        defaultProject={effProject} onClose={() => setOpen(false)}
        onCreated={doc => {
          refresh();
          if (activeFolder && doc.folder !== activeFolder.id) selectFolder(doc.folder || "");
          if (category && doc.category !== category) setCategory("");
          if (!embeddedProjectId && projectId) setProjectId(doc.project_id || "");
          setOpen(false);
        }} />}
    </div>
  );
}
