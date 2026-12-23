export function destination(event) {
  const id = encodeURIComponent(event.id);
  if (event.delegated) return "/tasks?assigned=" + id;
  if (event.kind === "delivery") return "/projects/" + id;
  if (event.kind === "invoice") return "/finance/factures?invoice=" + id;
  if (event.kind === "contact") return "/contacts";
  if (event.kind === "meeting") return "/meetings";
  if (["next", "issue", "visit"].includes(event.kind)) {
    return event.project_id ? "/projects/" + encodeURIComponent(event.project_id) + "?tab=visits" : "/visits";
  }
  return event.project_id ? "/projects/" + encodeURIComponent(event.project_id) + "?tab=tasks" : "/tasks";
}

export function dailyList(events, today) {
  // Acknowledging an alert never settles an invoice or completes a task.
  const dated = events.filter(e => e.day === today || e.active || e.urgent);
  const assigned = new Set(dated.filter(e => ["assigned_due", "delivery"].includes(e.kind)).map(e => e.id));
  return dated.filter(e => !["assignment", "mission"].includes(e.kind) || (e.pending && !assigned.has(e.id)))
    .sort((a,b) => Number(!!b.urgent) - Number(!!a.urgent) || a.day.localeCompare(b.day) ||
      (a.time || "24:00").localeCompare(b.time || "24:00"));
}
