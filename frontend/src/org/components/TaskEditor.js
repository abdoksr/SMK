import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/org/context/AuthContext";
import { useLang } from "@/org/context/LangContext";
import { Field, TextArea, Modal, PrimaryBtn, GhostBtn, SelectField } from "@/org/components/kit";
import { TASK_STATUSES, PRIORITIES } from "@/org/lib/i18n";
import { accountId, accountValue, assignment, useTeamMembers } from "./TeamMembers";
import api from "@/org/lib/api";
import { toast } from "sonner";

export function usePeople() {
  const { user } = useAuth();
  const fr = useLang().lang === "fr";
  const team = useTeamMembers();
  const query = useQuery({
    queryKey: ["contacts", "", ""],
    queryFn: async () => (await api.get("/contacts")).data,
  });
  const people = [
    { value: user.id, label: user.name || user.email },
    ...team.options.map(person => ({ ...person, value: accountValue(person.value) })),
    ...(query.data || []).map((p) => ({
      value: p.id, label: ["Contact", p.name, p.organization, p.role].filter(Boolean).join(" · "),
    })).sort((a, b) => a.label.localeCompare(b.label)),
  ];
  return { people, failed: query.isError, team, none: fr ? "Sans responsable" : "Unassigned" };
}

export function TaskEditor({ task, close }) {
  const { t, label, lang } = useLang();
  const fr = lang === "fr";
  const { user } = useAuth();
  const qc = useQueryClient();
  const { people, failed, none, team } = usePeople();
  const { data: projects = [] } = useQuery({
    queryKey: ["projects-min"],
    queryFn: async () => (await api.get("/projects")).data,
  });
  const [initial] = useState(() => ({
    title: task.title || "", description: task.description || "",
    project_id: task.project_id || "", priority: task.priority || "normale",
    responsible_id: task.assigned_user_id ? accountValue(task.assigned_user_id)
      : task.responsible_id === undefined && !task.id ? user.id : task.responsible_id || "",
    status: task.status || "a_faire", due_date: task.due_date?.slice(0, 10) || "",
    reminder_at: task.reminder_at?.slice(0, 16) || "",
    start_date: task.start_date?.slice(0, 10) || "",
  }));
  const [form, setForm] = useState(initial);
  const teamId = accountId(form.responsible_id);
  const missing = form.responsible_id && !people.some(p => p.value === form.responsible_id);
  const changed = key => !task.id || form[key] !== initial[key];
  const bind = (key) => ({ value: form[key], testId: "task-" + key,
    onChange: (value) => setForm((prev) => ({ ...prev, [key]: value })) });
  const options = (keys) => keys.map((k) => ({ value: k, label: label(k) }));
  const invalid = form.start_date && form.due_date && form.start_date > form.due_date;
  const save = useMutation({
    mutationFn: () => {
      // Never resubmit an unchanged status or assignment from an older edit dialog.
      const values = { ...form, reminder_at: form.reminder_at || null, title: form.title.trim(),
        project_id: form.project_id || null, start_date: form.start_date || null, due_date: form.due_date || null };
      const data = Object.fromEntries(Object.entries(values).filter(([key]) => key !== "responsible_id" && changed(key)));
      if (changed("responsible_id")) Object.assign(data, assignment(form.responsible_id));
      return task.id ? api.put(`/tasks/${task.id}`, data) : api.post("/tasks", data);
    },
    onSuccess: () => { qc.invalidateQueries(); toast.success(t("saved")); close(); },
    onError: () => toast.error(fr ? "Enregistrement impossible. Vérifiez le projet et le responsable." : "Could not save. Check project and assignee."),
  });
  const cancel = () => { if (!save.isPending) close(); };
  return (
    <Modal open title={task.id ? (fr ? "Modifier la tâche" : "Edit task") : (fr ? "Nouvelle tâche" : "New task")}
      onClose={cancel} testId="task-editor" footer={<>
        <GhostBtn onClick={cancel}>{t("cancel")}</GhostBtn>
        <PrimaryBtn testId="save-task" onClick={() => save.mutate()}
          disabled={!form.title.trim() || !!invalid || save.isPending || (missing && changed("responsible_id"))
            || !Object.keys(form).some(changed)}>{t("save")}</PrimaryBtn>
      </>}>
      <Field {...bind("title")} label={fr ? "Tâche" : "Task"} autoFocus />
      <SelectField {...bind("project_id")} label={t("filter_project")}
        options={[{ value: "", label: t("unassigned") }, ...projects.map((p) => ({ value: p.id, label: p.name }))]} />
      <SelectField {...bind("responsible_id")} label={fr ? "Responsable" : "Assignee"}
        options={[{ value: "", label: none }, ...people, ...(missing ? [{ value: form.responsible_id,
          label: task.responsible_name || (fr ? "Responsable indisponible" : "Assignee unavailable") }] : [])]} />
      {team.failed && <p role="alert" className="text-xs">{fr ? "Comptes indisponibles." : "Accounts unavailable."}</p>}
      <p className="text-xs" style={{ color: "var(--ink-muted)" }}>
        {teamId ? (fr ? "Le compte reçoit une alerte et voit le titre, la description, la priorité, les dates et le statut. Le projet reste privé."
          : "The account is notified and sees the title, description, priority, dates and status. The project stays private.")
          : failed ? (fr ? "Contacts indisponibles." : "Contacts unavailable.")
          : (fr ? "Un contact ne reçoit ni accès ni invitation." : "Contacts receive no access or invitation.")}
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <SelectField {...bind("priority")} label={t("filter_priority")} options={options(PRIORITIES)} />
        <SelectField {...bind("status")} label={t("filter_status")} options={options(TASK_STATUSES)} />
        <Field {...bind("start_date")} type="date" label={t("start_date")} />
        <Field {...bind("reminder_at")} type="datetime-local" label={fr ? "Rappel · heure du Maroc" : "Reminder · Morocco time"} />
        <Field {...bind("due_date")} type="date" label={t("due_date")} />
      </div>
      {invalid && <p role="alert" className="text-sm" style={{ color: "var(--danger)" }}>
        {fr ? "L’échéance précède la date de début." : "Due date precedes the start date."}
      </p>}
      <TextArea {...bind("description")} label={t("description")} />
    </Modal>
  );
}
