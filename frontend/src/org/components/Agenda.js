import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bell } from "lucide-react";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { useAuth } from "@/org/context/AuthContext";

export function useAgenda() {
  const { user } = useAuth();
  const fr = useLang().lang === "fr";
  const labels = fr ? { task: "Tâche", reminder: "Rappel", contact: "Relance", visit: "Visite", meeting: "Réunion",
    delivery: "Livraison", issue: "Réserve", next: "Visite prévue" } :
    { task: "Task", reminder: "Reminder", contact: "Follow-up", visit: "Visit", meeting: "Meeting",
      delivery: "Delivery", issue: "Issue", next: "Planned visit" };
  const query = useQuery({ queryKey: ["agenda", user.id], refetchInterval: 30000, gcTime: 0,
    queryFn: async () => (await api.get("/agenda")).data });
  const events = (query.data || []).map(e => ({ ...e, label: [e.time, labels[e.kind], e.title].filter(Boolean).join(" · ") }));
  return { ...query, events, alerts: events.filter(e => e.pending), fr };
}

export function Alerts() {
  const { alerts, fr, isError } = useAgenda();
  return <Link to="/planning" aria-label={fr ? "Rappels" : "Reminders"}
    className="inline-flex items-center gap-1 rounded-lg border px-2 py-1.5 text-xs"
    style={{ color: "var(--ink)", borderColor: "var(--org-border)" }}>
    <Bell size={15} />{isError ? "!" : alerts.length}
  </Link>;
}
