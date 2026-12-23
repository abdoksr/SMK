import { useAgenda } from "@/org/components/Agenda";
import { useNavigate } from "react-router-dom";
import { useState } from "react";
import { TaskEditor } from "@/org/components/TaskEditor";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { MonthCalendar } from "@/org/components/MonthCalendar";
import { toast } from "sonner";

export default function Planning() {
  const { t } = useLang();
  const [edit, setEdit] = useState(null);
  const qc = useQueryClient();
  const { alerts, events, fr, refetch, isError } = useAgenda();
  const navigate = useNavigate();
  const read = useMutation({
    mutationFn: key => api.post("/agenda/" + key + "/read"),
    onSettled: () => refetch(),
    onError: () => toast.error(fr ? "Rappel indisponible" : "Reminder unavailable"),
  });

  const { data: tasks = [], isLoading } = useQuery({
    queryKey: ["planning-tasks"],
    queryFn: async () => (await api.get("/tasks")).data,
  });

  function openEvent(event) {
    if (["task", "reminder"].includes(event.kind)) {
      const task = tasks.find(t => t.id === event.id);
      return task ? setEdit(task) : navigate("/tasks");
    }
    if (event.kind === "delivery") return navigate("/projects/" + event.id);
    if (event.kind === "contact") return navigate("/contacts");
    navigate(event.kind === "meeting" ? "/meetings" : "/visits");
  }

  const changeDate = useMutation({
    mutationFn: ({ id, due_date }) => api.put(`/tasks/${id}`, { due_date }),
    onMutate: async ({ id, due_date }) => {
      await qc.cancelQueries({ queryKey: ["planning-tasks"] });
      const prev = qc.getQueryData(["planning-tasks"]);
      qc.setQueryData(["planning-tasks"], (old = []) => old.map((tk) => (tk.id === id ? { ...tk, due_date } : tk)));
      return { prev };
    },
    onError: (e, _v, ctx) => { if (ctx) qc.setQueryData(["planning-tasks"], ctx.prev); toast.error(apiError(e.response?.data?.detail)); },
    onSuccess: () => toast.success(t("saved")),
    onSettled: () => qc.invalidateQueries(),
  });

  const dated = tasks.filter((tk) => tk.due_date && !["annulee"].includes(tk.status));

  return (
    <div className="mx-auto max-w-6xl">
      {edit && <TaskEditor task={edit} close={() => setEdit(null)} />}
      <h1 className="mb-6 text-[28px] font-semibold md:text-[32px]" style={{ color: "var(--ink)" }}>{t("planning")}</h1>
      <div className="mb-4 space-y-2 text-sm" style={{ color: "var(--ink)" }}>
        <p>{fr ? "Rappels dans SMK · heure du Maroc" : "In-app reminders · Morocco time"}</p>
        {isError && <p role="alert">{fr ? "Rappels indisponibles" : "Reminders unavailable"}</p>}
        {alerts.map(e => <div key={e.key} className="flex justify-between gap-2 border-b py-2">
          <button className="text-left" onClick={() => openEvent(e)}>{e.day} · {e.label}</button>
          <button className="shrink-0 underline" disabled={read.isPending} onClick={() => read.mutate(e.key)}>{fr ? "Marquer lu" : "Mark read"}</button>
        </div>)}
      </div>
      {isLoading ? (
        <p style={{ color: "var(--ink-muted)" }}>{t("loading")}</p>
      ) : (
        <MonthCalendar events={events.filter(e => e.kind !== "task")} onEvent={openEvent} onTaskClick={setEdit} tasks={dated} onChangeDate={(id, due_date) => changeDate.mutate({ id, due_date })} />
      )}
    </div>
  );
}
