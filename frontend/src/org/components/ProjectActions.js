import { Link } from "react-router-dom";
import { FileSignature, FolderOpen, HardHat, Wallet } from "lucide-react";
import { useLang } from "@/org/context/LangContext";

export const WORKSPACES = ["contracts", "documents", "visits", "finance"];

export default function ProjectActions({ id, active, withFinance }) {
  const fr = useLang().lang === "fr";
  const items = [
    ["contracts", FileSignature, fr ? "Contrats d’architecte" : "Architect agreements", fr ? "Gabarit Word et versions" : "Word template and versions"],
    ["documents", FolderOpen, fr ? "Dossiers du projet" : "Project folders", fr ? "Administratif, plans et pièces" : "Records, plans and files"],
    ["visits", HardHat, fr ? "Visites de chantier" : "Site visits", fr ? "Contrôles, réserves et PV" : "Checklists, issues and reports"],
    ["finance", Wallet, "Finance", fr ? "Devis, factures et dépenses" : "Quotes, invoices and expenses"],
  ].filter(([key]) => key !== "finance" || withFinance);

  return <nav aria-label={fr ? "Espaces du projet" : "Project workspaces"}
    className={"mb-4 grid gap-2 " + (withFinance ? "grid-cols-2 lg:grid-cols-4" : "sm:grid-cols-3")}>
    {items.map(([key, Icon, title, subtitle]) => {
      const selected = active === key;
      return <Link key={key} to={{ pathname: "/projects/" + id, search: "?tab=" + key }}
        aria-current={selected ? "page" : undefined} data-testid={"tab-" + key}
        className="flex min-w-0 flex-col items-start gap-1 rounded-[10px] border px-3 py-3 transition-shadow hover:shadow-sm"
        style={{ borderColor: selected ? "var(--org-accent)" : "var(--org-border)", background: "var(--surface)" }}>
        <Icon size={18} strokeWidth={1.7} style={{ color: "var(--org-accent)" }} />
        <span className="text-sm font-semibold" style={{ color: selected ? "var(--org-accent)" : "var(--ink)" }}>{title}</span>
        <span className="text-xs" style={{ color: "var(--ink-muted)" }}>{subtitle}</span>
      </Link>;
    })}
  </nav>;
}
