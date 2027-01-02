import { destination } from "@/org/lib/daily";
import { useAgenda } from "@/org/components/Agenda";
import { useNavigate } from "react-router-dom";
import { useState } from "react";
import { TaskEditor } from "@/org/components/TaskEditor";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api, { apiError } from "@/org/lib/api";
import { useAuth } from "@/org/context/AuthContext";
import { useLang } from "@/org/context/LangContext";
import { MonthCalendar } from "@/org/components/MonthCalendar";
import { toast } from "sonner";

export default function Planning() {
  const { t } = useLang();
  const { user } = useAuth();
  const taskKey = ["planning-tasks", user.id];
  const [edit, setEdit] = useState(null);
  const qc = useQueryClient();
  const { alerts, events, fr, canEdit, refetch, isError } = useAgenda();
  const navigate = useNavigate();
  const read = useMutation({
    mutationFn: key => api.post("/agenda/" + key + "/read"),
    onSettled: () => refetch(),
    onError: () => toast.error(fr ? "Rappel indisponible" : "Reminder unavailable"),
  });

  const { data: tasks = [], isLoading, isError: tasksFailed, refetch: retryTasks } = useQuery({
    queryKey: taskKey,
    gcTime: 0, retry: false,
    queryFn: async ({ signal }) => (await api.get("/tasks", { signal })).data,
  });

  function openEvent(event) {
    if (event.delegated) return navigate(destination(event));
    if (event.kind === "invoice") return window.location.assign(destination(event));
    if (["task", "reminder", "urgent"].includes(event.kind)) {
      const task = tasks.find(t => t.id === event.id);
      return canEdit && !tasksFailed && task ? setEdit(task) : navigate("/tasks");
    }
    navigate(destination(event));
  }

  const changeDate = useMutation({
    mutationFn: ({ id, due_date }) => api.put(`/tasks/${id}`, { due_date }),
    onMutate: async ({ id, due_date }) => {
      await qc.cancelQueries({ queryKey: taskKey });
      const prev = qc.getQueryData(taskKey);
      qc.setQueryData(taskKey, (old = []) => old.map((tk) => (tk.id === id ? { ...tk, due_date } : tk)));
      return { prev };
    },
    onError: (e, _v, ctx) => { if (ctx) qc.setQueryData(taskKey, ctx.prev); toast.error(apiError(e.response?.data?.detail)); },
    onSuccess: () => toast.success(t("saved")),
    onSettled: () => qc.invalidateQueries(),
  });

  const dated = tasksFailed ? [] : tasks.filter((tk) => tk.due_date && !["annulee"].includes(tk.status));

  return (
    <div className="mx-auto max-w-6xl">
      {canEdit && edit && <TaskEditor task={edit} close={() => setEdit(null)} />}
      <h1 className="mb-6 text-[28px] font-semibold md:text-[32px]" style={{ color: "var(--ink)" }}>{t("planning")}</h1>
      <div className="mb-4 space-y-2 text-sm" style={{ color: "var(--ink)" }}>
        <p>{fr ? "Rappels dans SMK · heure du Maroc" : "In-app reminders · Morocco time"}</p>
        {isError && <p role="alert">{fr ? "Rappels indisponibles" : "Reminders unavailable"}</p>}
        {tasksFailed && <p role="alert">
          {fr ? "Détail des tâches indisponible. " : "Task details unavailable. "}
          <button type="button" className="underline" data-testid="retry-planning-tasks" onClick={() => retryTasks()}>
            {fr ? "Recharger les tâches" : "Reload tasks"}
          </button>
        </p>}
        {alerts.map(e => <div key={e.key} className="flex justify-between gap-2 border-b py-2">
          <button className="min-w-0 break-words text-left" onClick={() => openEvent(e)}>{e.day} · {e.label}</button>
          {canEdit && <button className="shrink-0 underline" disabled={read.isPending} onClick={() => read.mutate(e.key)}>{fr ? "Marquer lu" : "Mark read"}</button>}
        </div>)}
      </div>
      {isLoading ? (
        <p style={{ color: "var(--ink-muted)" }}>{t("loading")}</p>
      ) : (
        <MonthCalendar events={tasksFailed ? events : events.filter(e => e.kind !== "task")} onEvent={openEvent} tasks={dated}
          onTaskClick={canEdit && !tasksFailed ? setEdit : undefined}
          onChangeDate={canEdit && !tasksFailed ? (id, due_date) => changeDate.mutate({ id, due_date }) : undefined} />
      )}
    </div>
  );
}
