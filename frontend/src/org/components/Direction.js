import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useLang } from "@/org/context/LangContext";
import { Totals } from "./Ledger";
import api from "@/org/lib/api";

function currentMonth() {
  const parts = new Intl.DateTimeFormat("en", { timeZone: "Africa/Casablanca", year: "numeric", month: "2-digit" }).formatToParts(new Date());
  return ["year", "month"].map(type => parts.find(p => p.type === type).value).join("-");
}

export default function Direction() {
  const [month, setMonth] = useState(currentMonth);
  const { lang, label } = useLang();
  const fr = lang === "fr";
  const { data, error, refetch } = useQuery({ queryKey: ["direction", month], retry: false, gcTime: 0,
    queryFn: async () => (await api.get("/direction", { params: { month } })).data });
  if (error?.response?.status === 403) return null;
  if (error) return <button onClick={() => refetch()}>{fr ? "Recharger le bilan" : "Reload overview"}</button>;
  const states = fr ? { signed: "Signé", legalized: "Légalisé", endorsed: "Visé" } :
    { signed: "Signed", legalized: "Legalized", endorsed: "Endorsed" };
  return <section className="mt-8 space-y-4 text-sm" style={{ color: "var(--ink)" }}>
    <h2 className="text-xl font-semibold">{fr ? "Direction · Suivi des projets" : "Management · Project overview"}</h2>
    {data?.projects.map(p => <Link key={p.id} to={"/projects/" + p.id}
      className="block space-y-1 rounded-[10px] border p-4" style={{ borderColor: "var(--org-border)" }}>
      <div className="flex flex-wrap justify-between gap-2"><strong>{p.name}</strong><span>{label(p.status)} · {p.target_date || "—"}</span></div>
      <p>{p.mission_lead || "—"} · {fr ? "Tâches terminées" : "Tasks done"} {p.done}/{p.tasks} · {fr ? "En retard" : "Overdue"} {p.late} · {fr ? "Réserves ouvertes" : "Open issues"} {p.issues}</p>
      {p.contract && <p>{fr ? "Contrat" : "Contract"} V{p.contract.version} · {p.contract.states.map(s => states[s]).join(" · ") || "—"}</p>}
      {p.tasks > 0 && <progress className="w-full" value={p.done} max={p.tasks} aria-label={fr ? "Tâches terminées" : "Tasks done"} />}
    </Link>)}
    <h2 className="text-xl font-semibold">{fr ? "Bilan du cabinet" : "Studio finances"}</h2>
    <input aria-label={fr ? "Mois" : "Month"} type="month" className="rounded border bg-transparent p-2" value={month} onChange={e => setMonth(e.target.value || currentMonth())} />
    {data?.finance && <a className="ml-3 underline" href={"/finance/rapports?month=" + month}>
      {fr ? "Bilan mensuel par catégorie · PDF" : "Monthly report by category · PDF"} ↗</a>}
    {!data ? "…" : data.finance ? <Totals data={data.finance} /> : (fr ? "Liaison Finance non configurée" : "Finance link not configured")}
  </section>;
}
