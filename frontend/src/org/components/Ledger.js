import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useLang } from "@/org/context/LangContext";
import api, { apiError } from "@/org/lib/api";

export function Totals({ data }) {
  const fr = useLang().lang === "fr";
  const money = value => Number(value).toLocaleString(fr ? "fr-MA" : "en", { style: "currency", currency: "MAD" });
  const labels = fr ? { billed: "Facturé TTC", received: "Encaissé", paid: "Dépenses payées", unpaid: "Dépenses impayées",
    net: "Encaissements − dépenses payées", outstanding: "Reste à encaisser · toutes dates", credit: "Trop-perçus · toutes dates" } :
    { billed: "Billed incl. tax", received: "Received", paid: "Paid expenses", unpaid: "Unpaid expenses",
      net: "Receipts − paid expenses", outstanding: "Outstanding · all dates", credit: "Overpayments · all dates" };
  const types = { ...labels, invoice: labels.billed, receipt: labels.received };
  return <>
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {Object.entries(labels).map(([k, name]) => <div key={k} className="rounded-[10px] border p-4" style={{ borderColor: "var(--org-border)" }}>
        <div className="text-xs" style={{ color: "var(--ink-muted)" }}>{name}</div>
        <strong className="text-lg">{money(data[k])}</strong>
      </div>)}
    </div>
    <p className="text-xs">{fr ? "Dépenses payées classées à la date de règlement, ou à la date de dépense si le règlement historique n’est pas daté." :
      "Paid expenses use the payment date, falling back to the expense date for older records."}</p>
    {!!Object.keys(data.categories).length && <details open><summary className="cursor-pointer">{fr ? "Dépenses payées par catégorie" : "Paid expenses by category"}</summary>
      {Object.entries(data.categories).map(([k,v]) => <p key={k}>{k} · {money(v)}</p>)}</details>}
    {data.lines.map(([day, type, ref, value, invoice], i) => <div className="flex flex-wrap justify-between gap-2 border-t py-2" key={i}>
      <span>{day} · {types[type]} · {ref}</span><strong>{money(value)}</strong>
      {type === "invoice" && <a className="underline" href={"/finance/paiements?invoice=" + encodeURIComponent(invoice)}>{fr ? "Saisir un paiement" : "Record payment"}</a>}
    </div>)}
  </>;
}

export default function Ledger({ id }) {
  const fr = useLang().lang === "fr";
  const [month, setMonth] = useState("");
  const { data, error } = useQuery({ queryKey: ["ledger", id, month], gcTime: 0, retry: false,
    queryFn: async () => (await api.get("/projects/" + id + "/ledger", { params: { month } })).data });
  return <section className="space-y-4 text-sm" style={{ color: "var(--ink)" }}>
    <div className="flex flex-wrap items-center gap-4">
      <input aria-label={fr ? "Mois" : "Month"} type="month" className="rounded border bg-transparent p-2" value={month} onChange={e => setMonth(e.target.value)} />
      <button onClick={() => setMonth("")}>{fr ? "Toutes les dates" : "All dates"}</button>
    </div>
    {data && <nav aria-label="Finance" className="flex flex-wrap gap-2">
      {[["devis", fr ? "Devis" : "Quotes"], ["factures", fr ? "Factures" : "Invoices"],
        ["paiements", fr ? "Paiements" : "Payments"], ["depenses", fr ? "Dépenses" : "Expenses"],
        ["rapports", fr ? "Bilan mensuel" : "Monthly report"]].map(([path, name]) =>
        <a key={path} className="rounded-lg border px-3 py-2 hover:underline" style={{ borderColor: "var(--org-border)" }}
          href={"/finance/" + path + "?project=" + encodeURIComponent(data.project_id) +
          (month && path === "rapports" ? "&month=" + month : "")}>{name} ↗</a>)}
    </nav>}
    <div className="text-xs" style={{ color: "var(--ink-muted)" }}>
      {fr ? "La saisie et les rapports PDF s’ouvrent dans l’espace Finance avec sa connexion dédiée." :
        "Use the separate Finance login to record transactions and export reports."}
    </div>
    {error ? apiError(error.response?.data?.detail) : data ? <Totals data={data} /> : "…"}
  </section>;
}
