import { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarCheck } from "lucide-react";
import { useAgenda } from "./Agenda";

import { dailyList, destination } from "@/org/lib/daily";

export default function Today() {
  const { events, fr, isError, isPending, refetch } = useAgenda();
  const [all, setAll] = useState(false);
  const now = new Date();
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone:"Africa/Casablanca" }).format(now);
  const rows = dailyList(events, today);
  const date = new Intl.DateTimeFormat(fr ? "fr-FR" : "en-GB", {
    timeZone: "Africa/Casablanca", weekday:"long", day:"numeric", month:"long",
  }).format(now);
  const link = "font-medium text-sm underline underline-offset-4";
  return <section data-testid="my-day" className="mb-6 rounded-[10px] border px-4 py-3 text-sm sm:px-5"
    style={{ backgroundColor: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" }}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="flex items-center gap-2 text-lg font-semibold">
        <CalendarCheck size={18} style={{ color: "var(--org-accent)" }}/>{fr ? "Ma journée" : "My day"}
      </h2>
      <Link to="/planning" className={link} style={{ color: "var(--org-accent)" }}>{fr ? "Planning" : "Calendar"}</Link>
    </div>
    <p className="mb-1 text-xs" style={{color:"var(--ink-muted)"}}>{date} · {fr ? "Heure du Maroc" : "Morocco time"}</p>
    {isError ? <button className={link} onClick={() => refetch()}>{fr ? "Recharger mes échéances" : "Reload deadlines"}</button>
      : isPending ? <p role="status">…</p> : !rows.length ?
        <p className="py-2">{fr ? "Aucune échéance aujourd’hui ni en retard." : "No deadlines due or overdue."}</p> :
        <ul className="divide-y" style={{borderColor:"var(--org-border)"}}>
          {rows.slice(0, all ? rows.length : 5).map(e => {
            const late = e.day < today && !["assignment","mission","reminder"].includes(e.kind);
            const content = <>
              <span className="min-w-0 break-words">
                {e.urgent && <strong>Urgent · </strong>}{e.label}
                {e.balance && <strong> · {Number(e.balance).toLocaleString(fr ? "fr-FR":"en-GB",{minimumFractionDigits:2})} DH ↗</strong>}
              </span>
              {e.day !== today && <span className="shrink-0 text-xs" style={{color: late ? "var(--danger, #b45309)" : "var(--ink-muted)"}}>
                {late && (fr ? "En retard · " : "Overdue · ")}{e.day.split("-").reverse().join("/")}
              </span>}
            </>;
            const cls = "flex flex-wrap items-center justify-between gap-1 py-2 hover:underline";
            return <li key={e.key}>{e.kind === "invoice" ? <a className={cls} href={destination(e)}>{content}</a> :
              <Link className={cls} to={destination(e)}>{content}</Link>}</li>;
          })}
        </ul>}
    {rows.length > 5 && <button onClick={()=>setAll(!all)} className={link} aria-expanded={all}>
      {all ? (fr ? "Réduire" : "Show less") : (fr ? "Tout voir" : "View all") + " (" + rows.length + ")"}
    </button>}
  </section>;
}
