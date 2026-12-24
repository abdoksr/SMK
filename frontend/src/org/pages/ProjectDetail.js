import ProjectActions, { WORKSPACES } from "@/org/components/ProjectActions";
import { categoryLabel } from "@/org/lib/projectCategories";
import { useAuth } from "@/org/context/AuthContext";
import DesignStudy from "@/org/components/DesignStudy";
import Ledger from "@/org/components/Ledger";
import Contracts from "@/org/components/Contracts";
import { TaskEditor } from "@/org/components/TaskEditor";
import { ProjectEditor, Delivery } from "@/org/components/ProjectEditor";
import { useState } from "react";
import { useParams, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { StatusBadge } from "@/org/components/StatusBadge";
import { PriorityBadge } from "@/org/components/PriorityBadge";
import { StepTimeline } from "@/org/components/StepTimeline";
import { QuickCreateInput } from "@/org/components/QuickCreateInput";
import { TaskCard } from "@/org/components/TaskCard";
import { EmptyState } from "@/org/components/EmptyState";
import DriveFolder from "@/org/components/DriveFolder";
import ProjectFiles from "@/org/components/ProjectFiles";
import Documents from "@/org/pages/Documents";
import Meetings from "@/org/pages/Meetings";
import Decisions from "@/org/pages/Decisions";
import Notes from "@/org/pages/Notes";
import { PROJECT_STATUSES } from "@/org/lib/i18n";
import { toast } from "sonner";
import { ArrowLeft, Plus, ListChecks, Archive, MapPin, User } from "lucide-react";

const ACTIVE_TABS = ["overview", "steps", "tasks", "meetings", "decisions", "notes"];

export default function ProjectDetail() {
  const { id } = useParams();
  const { t, label, lang } = useLang();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const requested = params.get("tab");
  const director = useAuth().user?.role === "direction";
  const visibleTabs = director ? [...ACTIVE_TABS.slice(0, 3), "design", ...ACTIVE_TABS.slice(3)] : ACTIVE_TABS;
  const tab = [...visibleTabs, ...WORKSPACES].includes(requested) ? requested : "overview";
  const setTab = key => setParams(key === "overview" ? {} : { tab: key });
  const [editTask, setEditTask] = useState(null);
  const [editing, setEditing] = useState(false);
  const [newStep, setNewStep] = useState(false);

  const { data: project, isLoading, isError } = useQuery({
    queryKey: ["project", id],
    queryFn: async () => (await api.get(`/projects/${id}`)).data,
  });
  const { data: steps = [] } = useQuery({
    queryKey: ["steps", id],
    queryFn: async () => (await api.get(`/projects/${id}/steps`)).data,
  });
  const { data: tasks = [] } = useQuery({
    queryKey: ["project-tasks", id],
    queryFn: async () => (await api.get("/tasks", { params: { project_id: id } })).data,
  });

  const refetchSteps = () => qc.invalidateQueries({ queryKey: ["steps", id] });
  const refetchProject = () => qc.invalidateQueries({ queryKey: ["project", id] });

  const fr = lang === "fr";
  const pendingMessage = fr ? "Projet enregistré, synchronisation Finance en attente" : "Project saved, Finance sync pending";
  const retryFinance = useMutation({
    mutationFn: () => api.post(`/projects/${id}/sync-finance`),
    onSuccess: () => { refetchProject(); toast.success(t("saved")); },
    onError: () => toast.error(pendingMessage),
  });

  const updateStatus = useMutation({
    mutationFn: (status) => api.put(`/projects/${id}`, { status }),
    onSuccess: () => { refetchProject(); toast.success(t("saved")); },
  });

  const addStep = async (name) => {
    await api.post(`/projects/${id}/steps`, { name });
    refetchSteps(); refetchProject();
  };
  const reorderSteps = async (reordered) => {
    qc.setQueryData(["steps", id], reordered);
    const results = await Promise.allSettled(reordered.map((s, i) => api.put(`/steps/${s.id}`, { order: i })));
    if (results.some(r => r.status === "rejected")) toast.error(fr ? "Ordre incomplet. Vérifiez les étapes." : "Order partially saved. Check steps.");
    refetchSteps();
  };
  const changeStepStatus = async (sid, status) => {
    await api.put(`/steps/${sid}`, { status });
    refetchSteps(); refetchProject();
  };
  const deleteStep = async (sid) => {
    await api.delete(`/steps/${sid}`);
    refetchSteps(); refetchProject();
  };
  const addTask = async (title) => {
    await api.post("/tasks", { title, project_id: id });
    qc.invalidateQueries();
    toast.success(t("created"));
  };
  const archive = async () => {
    const { data } = await api.delete(`/projects/${id}`);
    if (data.finance_pending) toast.warning(pendingMessage);
    toast.success(t("saved"));
    navigate("/projects");
  };

  if (isError) return <button className="underline" onClick={() => navigate("/projects")}>
    {fr ? "Projet indisponible · Retour aux projets" : "Project unavailable · Back to projects"}
  </button>;
  if (isLoading || !project) return <p style={{ color: "var(--ink-muted)" }}>{t("loading")}</p>;

  return (
    <div className="mx-auto max-w-5xl">
      <button data-testid="back-btn" onClick={() => navigate("/projects")}
        className="mb-4 inline-flex items-center gap-1.5 text-sm" style={{ color: "var(--ink-muted)" }}>
        <ArrowLeft size={16} /> {t("projects")}
      </button>

      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold md:text-[32px]" style={{ color: "var(--ink)" }}>{project.name}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-3 text-sm" style={{ color: "var(--ink-muted)" }}>
            {project.client_name && <span className="inline-flex items-center gap-1"><User size={14} strokeWidth={1.5} />{project.client_name}</span>}
            {project.city && <span className="inline-flex items-center gap-1"><MapPin size={14} strokeWidth={1.5} />{project.city}</span>}
            <span>{label(project.type)}</span>
            {project.drive_category && <span>{categoryLabel(project, lang)}</span>}
          </div>
          <Delivery project={project} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button data-testid="edit-project" onClick={() => setEditing(true)}
            className="rounded-[8px] border px-3 py-1.5 text-sm" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
            {fr ? "Modifier" : "Edit"}
          </button>
          <PriorityBadge priority={project.priority} />
          <select data-testid="project-status-select" value={project.status} onChange={(e) => updateStatus.mutate(e.target.value)}
            className="rounded-[8px] border px-3 py-1.5 text-sm outline-none"
            style={{ backgroundColor: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" }}>
            {PROJECT_STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </select>
          <button data-testid="archive-project-btn" onClick={archive} aria-label="archive"
            className="rounded-[8px] border p-2 transition-colors hover:bg-[var(--bg)]" style={{ borderColor: "var(--org-border)" }}>
            <Archive size={16} strokeWidth={1.5} style={{ color: "var(--danger)" }} />
          </button>
        </div>
      </div>

      {editing && <ProjectEditor key={id} project={project} close={() => setEditing(false)} />}
      <ProjectActions id={id} active={tab} withFinance={project.finance_enabled} />
      {tab === "overview" && (
      <div className="mb-6 rounded-[10px] border p-5 shadow-sm" style={{ backgroundColor: "var(--surface)", borderColor: "var(--org-border)" }}>
        <div className="mb-1.5 flex items-center justify-between text-sm" style={{ color: "var(--ink-muted)" }}>
          <span>{t("progress")}</span><span className="tabular-nums font-medium" style={{ color: "var(--ink)" }}>{project.progress || 0}%</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--org-border)" }}>
          <div className="h-full rounded-full transition-all" style={{ width: `${project.progress || 0}%`, backgroundColor: "var(--org-accent)" }} />
        </div>
      </div>

      )}
      {/* tabs */}
      <div className="mb-6 flex flex-wrap gap-1 border-b" style={{ borderColor: "var(--org-border)" }}>
        {visibleTabs.map((tb) => (
          <button key={tb} data-testid={`tab-${tb}`} onClick={() => setTab(tb)}
            aria-pressed={tab === tb} className="relative px-2.5 py-2 text-sm font-medium transition-colors"
            style={{ color: tab === tb ? "var(--org-accent)" : "var(--ink-muted)", borderBottom: tab === tb ? "2px solid var(--org-accent)" : "2px solid transparent" }}>
            {tb === "design" ? (fr ? "Assistant plans" : "Plan assistant") : t(tb)}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <DriveFolder key={id} id={id} />
          <ProjectFiles key={"files-" + id} id={id} />
          <div className="sm:col-span-2 text-sm" data-testid="finance-sync">
            {!project.finance_enabled
              ? (fr ? "Liaison Finance non configurée pour ce compte" : "Finance link not configured for this account")
              : !project.finance_revision
                ? (fr ? "Projet existant non lié à Finance" : "Existing project not linked to Finance")
                : project.finance_pending
                  ? <>{pendingMessage} <button className="underline" disabled={retryFinance.isPending}
                      onClick={() => retryFinance.mutate()}>{fr ? "Réessayer" : "Retry"}</button></>
                  : (fr ? "Projet synchronisé avec Finance · Client de facturation à gérer dans Finance → Projets"
                        : "Project synced · Manage the billing client in Finance → Projects")}
          </div>
          <Info label={t("reference")} value={project.reference} />
          <Info label={t("filter_type")} value={label(project.type)} />
          <Info label={t("client")} value={project.client_name} />
          <Info label={fr ? "Adresse du client" : "Client address"} value={project.client_address} />
          <Info label={fr ? "Adresse du terrain" : "Site address"} value={project.address} />
          <Info label={fr ? "Titre foncier" : "Land title"} value={project.land_title} />
          <Info label={fr ? "Terrain" : "Land area"} value={project.land_area && project.land_area + " m²"} />
          <Info label={fr ? "Honoraires convenus" : "Agreed fees"} value={project.fees_mad && project.fees_mad + " MAD"} />
          <Info label={fr ? "Date de début" : "Start date"} value={project.start_date?.split("-").reverse().join("/")} />
          <Info label={t("city")} value={project.city} />
          <Info label={t("surface")} value={project.surface} />
          <Info label={t("next_step")} value={project.next_step_text} />
          {project.program && <div className="sm:col-span-2"><Info label={t("program")} value={project.program} /></div>}
          {project.description && <div className="sm:col-span-2"><Info label={t("description")} value={project.description} /></div>}
        </div>
      )}

      {tab === "steps" && (
        <div>
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-medium uppercase tracking-wide" style={{ color: "var(--ink-muted)" }}>{t("steps")} ({steps.length})</h3>
            <button data-testid="add-step-btn" onClick={() => setNewStep((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-[8px] border px-3 py-1.5 text-sm font-medium" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
              <Plus size={15} /> {t("add_step")}
            </button>
          </div>
          {newStep && (
            <div className="mb-4">
              <QuickCreateInput testId="step-quick-create" placeholder={t("step_name")} onCreate={async (v) => { await addStep(v); }} />
            </div>
          )}
          {steps.length === 0 ? (
            <EmptyState icon={ListChecks} title={t("steps")} description={t("no_projects_desc")} />
          ) : (
            <StepTimeline steps={steps} onReorder={reorderSteps} onStatusChange={changeStepStatus} onDelete={deleteStep} />
          )}
        </div>
      )}

      {tab === "tasks" && (
        <div>
          {editTask && <TaskEditor task={editTask} close={() => setEditTask(null)} />}
          <div className="mb-4">
            <button data-testid="project-new-task" className="mb-3 rounded-[8px] px-4 py-2 text-sm font-medium text-white"
              style={{ backgroundColor: "var(--org-accent)" }} onClick={() => setEditTask({ project_id: id })}>
              + {fr ? "Nouvelle tâche" : "New task"}
            </button>
            <QuickCreateInput testId="project-task-quick-create" placeholder={t("quick_add_task")} onCreate={addTask} />
          </div>
          {tasks.length === 0 ? (
            <EmptyState icon={ListChecks} title={t("no_tasks")} description={t("no_tasks_desc")} />
          ) : (
            <div className="flex flex-col gap-2.5">
              {tasks.map((tk) => <TaskCard key={tk.id} task={tk} onClick={() => setEditTask(tk)} />)}
            </div>
          )}
        </div>
      )}

      {tab === "design" && director && <DesignStudy key={id} id={id} tasks={tasks} />}
      {tab === "finance" && <Ledger key={id} id={id} />}
      {tab === "contracts" && <><Contracts key={id} id={id} project={project} onEdit={() => setEditing(true)} /><Documents contractsOnly embeddedProjectId={id} /></>}
      {tab === "visits" && <Meetings visitsOnly embeddedProjectId={id} />}
      {tab === "documents" && <Documents key={id} embeddedProjectId={id} />}
      {tab === "meetings" && <Meetings embeddedProjectId={id} />}
      {tab === "decisions" && <Decisions embeddedProjectId={id} />}
      {tab === "notes" && <Notes embeddedProjectId={id} />}
    </div>
  );
}

function Info({ label, value }) {
  return (
    <div className="rounded-[10px] border p-4" style={{ backgroundColor: "var(--surface)", borderColor: "var(--org-border)" }}>
      <p className="text-xs font-medium uppercase tracking-wide" style={{ color: "var(--ink-muted)" }}>{label}</p>
      <p className="mt-1 text-sm" style={{ color: "var(--ink)" }}>{value || "—"}</p>
    </div>
  );
}
