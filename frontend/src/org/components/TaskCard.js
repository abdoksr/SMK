import { StatusBadge } from "@/org/components/StatusBadge";
import { PriorityBadge } from "@/org/components/PriorityBadge";
import { useLang } from "@/org/context/LangContext";
import { format, parseISO } from "date-fns";
import { CalendarDays, Folder, User } from "lucide-react";

export function TaskCard({ task, projectName, onClick, compact = false, showStatus = true }) {
  const { lang } = useLang();
  const due = task.due_date ? parseISO(task.due_date) : null;
  const overdue = task.overdue;

  return (
    <div
      data-testid={`task-card-${task.id}`}
      onClick={onClick}
      role={onClick && !compact ? "button" : undefined}
      tabIndex={onClick && !compact ? 0 : undefined}
      onKeyDown={(e) => { if (!compact && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); onClick?.(); } }}
      className="cursor-pointer rounded-[10px] border p-3.5 shadow-sm transition-shadow hover:shadow-md"
      style={{ backgroundColor: "var(--surface)", borderColor: "var(--org-border)" }}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-medium leading-snug" style={{ color: "var(--ink)" }}>
          {task.title}
        </p>
        <PriorityBadge priority={task.priority} />
      </div>
      <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px]" style={{ color: "var(--ink-muted)" }}>
        {showStatus && !compact && <StatusBadge status={task.status} />}
        <span className="inline-flex items-center gap-1"><User size={12} />
          {task.assigned_user_id ? (task.responsible_name
            ? (lang === "fr" ? "Compte · " : "Account · ") + task.responsible_name
            : (lang === "fr" ? "Compte indisponible" : "Account unavailable"))
            : task.responsible_name || (lang === "fr" ? "Sans responsable" : "Unassigned")}
        </span>
        {projectName && (
          <span className="inline-flex items-center gap-1"><Folder size={12} strokeWidth={1.5} />{projectName}</span>
        )}
        {due && (
          <span className="inline-flex items-center gap-1" style={{ color: overdue ? "var(--danger)" : "var(--ink-muted)" }}>
            <CalendarDays size={12} strokeWidth={1.5} />{format(due, "dd/MM/yyyy")}{overdue && (lang === "fr" ? " · En retard" : " · Overdue")}
          </span>
        )}
      </div>
    </div>
  );
}
