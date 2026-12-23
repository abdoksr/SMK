import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";

export default function SiteReserves({ projectId, openVisit }) {
  const { lang } = useLang();
  const tr = (fr, en) => lang === "fr" ? fr : en;
  const [filter, select] = useState("open");
  const { data = [], isError, isLoading, refetch } = useQuery({
    queryKey: ["site-reserves", projectId], enabled: !!projectId,
    queryFn: async () => (await api.get("/projects/" + encodeURIComponent(projectId) + "/site-reserves")).data,
    retry: false, gcTime: 0,
  });
  if (!projectId) return <p className="mb-4 text-sm" style={{ color: "var(--ink-muted)" }}>
    {tr("Sélectionnez un projet pour consulter ses réserves et les reprises.", "Choose a project to review its issues and follow-ups.")}
  </p>;
  const open = data.filter(item => !item.closed);
  const closed = data.filter(item => item.closed);
  const list = filter === "open" ? open : closed;
  const labels = {
    opened: tr("Ouverture", "Opened"), reviewed: tr("Reprise à suivre", "Further work needed"),
    closed: tr("Levée", "Closed"), evidence: tr("Complément après levée", "Additional evidence after closure"),
  };
  return <section className="mb-4 rounded-[10px] border p-4 text-sm" style={{
    background: "var(--surface)", color: "var(--ink)", borderColor: "var(--org-border)",
  }} data-testid="site-reserves">
    <h2 className="font-semibold">{tr("Suivi des réserves", "Issue register")}</h2>
    <p className="my-1 text-xs" style={{ color: "var(--ink-muted)" }}>
      {tr("Seuls les PV validés comptent. Pour consigner une reprise ou une levée, ouvrez la visite suivante.", "Only final minutes count. Record follow-ups and closures in the next visit.")}
    </p>
    {isError ? <button type="button" onClick={() => refetch()} className="underline">{tr("Registre indisponible · Réessayer", "Register unavailable · Retry")}</button> :
      isLoading ? <p>…</p> : <>
        <div className="my-2 flex flex-wrap gap-2">
          {[["open", tr("Ouvertes", "Open"), open.length], ["closed", tr("Levées", "Closed"), closed.length]].map(([key, label, count]) =>
            <button type="button" key={key} data-testid={"site-reserves-" + key} aria-pressed={filter === key}
              onClick={() => select(key)} className="rounded-lg border px-3 py-2 text-xs font-medium"
              style={filter === key ? { background: "var(--org-accent)", color: "white" } : { borderColor: "var(--org-border)" }}>
              {label} · {count}
            </button>)}
        </div>
        {!list.length && <p className="text-xs">{tr("Aucune réserve dans cette sélection.", "No matching issues.")}</p>}
        {list.map(item => <details key={item.id} className="break-words border-t py-2" style={{ borderColor: "var(--org-border)" }}>
          <summary className="cursor-pointer font-medium">
            {tr(item.label, item.english)} · {item.date}
            <span className="mt-1 block text-xs font-normal">
              {item.assignee} · {tr("Échéance", "Due")} {item.due} · {labels[item.events[item.events.length - 1].status]}
            </span>
          </summary>
          <ol className="mt-2 space-y-3 border-l pl-3" style={{ borderColor: "var(--org-border)" }}>
            {item.events.map(event => <li key={event.visit_id}>
              <p className="text-xs font-semibold">{event.date} · {labels[event.status]} · {event.author}</p>
              <p className="whitespace-pre-wrap">{event.note}</p>
              <button className="py-1 text-left text-xs font-medium underline" type="button" onClick={() => openVisit(event.visit_id)}
                data-testid={"site-source-" + event.visit_id + "-" + item.id} style={{ color: "var(--org-accent)" }}>
                {tr("Consulter", "View")} PV-{event.visit_id.slice(0, 8).toUpperCase()} / V{event.revision} · {event.title}
                {event.photo_count > 0 && " · " + event.photo_count + (event.photo_count > 1 ? " photos" : " photo")}
              </button>
            </li>)}
          </ol>
        </details>)}
      </>}
  </section>;
}
