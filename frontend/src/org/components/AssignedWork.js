import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useAuth } from "@/org/context/AuthContext";
import { useLang } from "@/org/context/LangContext";
import { TASK_STATUSES } from "@/org/lib/i18n";
import { PriorityBadge } from "./PriorityBadge";
import { StatusBadge } from "./StatusBadge";
import api from "@/org/lib/api";

const cardStyle = { backgroundColor: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" };

function ReceivedTask({ task }) {
  const { user } = useAuth();
  const { label, lang, t } = useLang();
  const fr = lang === "fr";
  const qc = useQueryClient();
  const canEdit = task.can_update_status && user.role === "collaborator";
  const update = useMutation({
    mutationFn: status => api.put(`/assigned-tasks/${encodeURIComponent(task.id)}/status`, { status }),
    onSuccess: () => toast.success(t("saved")),
    onError: () => toast.error(fr ? "Statut non modifié. Vérifiez l’affectation." : "Status unchanged. Check the assignment."),
    onSettled: () => qc.invalidateQueries(),
  });
  return (
    <article data-testid={"received-task-" + task.id} className="space-y-2 rounded-[10px] border p-3.5 shadow-sm" style={cardStyle}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="break-words font-medium">{task.title}</h3>
        <PriorityBadge priority={task.priority} />
      </div>
      {task.description && <p className="whitespace-pre-wrap break-words">{task.description}</p>}
      <div className="flex flex-wrap items-center gap-3">
        {task.start_date && <span>{t("start_date")} · {task.start_date}</span>}
        <span>{task.due_date ? t("due_date") + " · " + task.due_date : t("no_due")}</span>
        {canEdit ? (
          <label className="flex items-center gap-2">
            {t("filter_status")}
            <select data-testid={"received-status-" + task.id} value={task.status} disabled={update.isPending}
              onChange={event => update.mutate(event.target.value)} className="rounded-[8px] border px-3 py-2" style={cardStyle}>
              {TASK_STATUSES.map(status => <option key={status} value={status}>{label(status)}</option>)}
            </select>
          </label>
        ) : <><StatusBadge status={task.status} /><span>{fr ? "Lecture seule" : "Read only"}</span></>}
      </div>
    </article>
  );
}

function useReceived(path, user) {
  return useQuery({
    queryKey: [path, user.id], gcTime: 0, retry: false, refetchInterval: 30000,
    queryFn: async ({ signal }) => (await api.get("/" + path, { signal })).data,
    enabled: ["viewer", "collaborator"].includes(user.role),
  });
}

export default function AssignedWork({ selected, clear }) {
  const { user } = useAuth();
  const { lang, t } = useLang();
  const fr = lang === "fr";
  const tasks = useReceived("assigned-tasks", user);
  const missions = useReceived("assigned-missions", user);
  if (!["viewer", "collaborator"].includes(user.role)) return null;
  const matches = row => !selected || row.id === selected;
  // Do not display stale data after a failed refresh or a change of account.
  const work = tasks.isError ? [] : (tasks.data || []).filter(matches);
  const leads = missions.isError ? [] : (missions.data || []).filter(matches);
  const pending = tasks.isPending || missions.isPending;
  const failure = tasks.isError || missions.isError;
  return (
    <section data-testid="work-received" className="mb-6 space-y-2.5 text-sm" style={{ color: "var(--ink)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{fr ? "Tâches et missions reçues" : "Assigned to me"}</h2>
        {selected && <button type="button" className="underline" onClick={clear}>
          {fr ? "Toutes mes affectations" : "All assignments"}
        </button>}
      </div>
      {failure && <div role="alert">
        {fr ? "Certaines affectations sont indisponibles." : "Some assignments are unavailable."}{" "}
        <button className="underline" onClick={() => { tasks.refetch(); missions.refetch(); }}>
          {fr ? "Réessayer" : "Retry"}
        </button>
      </div>}
      {pending && <p role="status">{t("loading")}</p>}
      {!pending && !failure && !work.length && !leads.length &&
        <p>{selected ? (fr ? "Cette affectation n’est plus disponible." : "Assignment no longer available.")
          : (fr ? "Aucune affectation reçue." : "No assignments received.")}</p>}
      {leads.map(m => <article key={m.id} className="rounded-[10px] border p-3.5 shadow-sm" style={cardStyle}
        data-testid={"received-mission-" + m.id}>
        <h3 className="break-words font-medium">{fr ? "Chargé de mission" : "Project lead"} · {m.name}</h3>
        <p>{fr ? "Livraison" : "Delivery"} · {m.target_date || t("no_due")}</p>
      </article>)}
      {work.map(task => <ReceivedTask key={task.id} task={task} />)}
    </section>
  );
}
