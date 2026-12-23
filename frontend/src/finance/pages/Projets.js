import { useProjectScope, ProjectScope } from "@/finance/components/ProjectScope";
import { Link } from "react-router-dom";
import { CrudManager } from "@/finance/components/CrudManager";
import { useRefData } from "@/finance/hooks/useRefData";
import { StatusBadge } from "@/finance/components/StatusBadge";
import { formatDH, TYPES_PROJET, STATUTS_PROJET } from "@/finance/lib/format";
import { AlertTriangle } from "lucide-react";

export default function Projets() {
  const scope = useProjectScope();
  const { clientOptions } = useRefData();

  const columns = [
    { key: "nom", label: "Projet", render: (r) => <span className="font-medium text-[#451119]">{r.nom}
      {r.org_project_key && <span className="block text-xs text-slate-500">Organisation</span>}
      <Link className="block text-sm underline underline-offset-2" to={"/rapports?project=" + encodeURIComponent(r.id)}>Bilan du projet</Link>
    </span> },
    { key: "client_nom", label: "Client", render: (r) => r.org_project_key && !r.client_id
      ? <span className="text-amber-800">{r.org_client_name || "Client"} · À rattacher</span>
      : r.client_nom },
    { key: "type_projet", label: "Type" },
    { key: "statut", label: "Statut", render: (r) => <StatusBadge value={r.statut} /> },
    { key: "budget_previsionnel", label: "Budget", align: "right", render: (r) => formatDH(r.budget_previsionnel) },
    { key: "ca_facture", label: "CA facturé", align: "right", render: (r) => formatDH(r.ca_facture) },
    { key: "cout_ht", label: "Coût réel", align: "right", render: (r) => formatDH(r.cout_ht) },
    { key: "marge", label: "Marge", align: "right", render: (r) => {
      const low = r.marge < 0 || r.marge_pct < 15;
      return (
        <span className={`inline-flex items-center gap-1 font-medium ${r.marge < 0 ? "text-red-600" : low ? "text-orange-600" : "text-emerald-600"}`}>
          {low && <AlertTriangle className="h-3.5 w-3.5" />}
          {formatDH(r.marge)} ({r.marge_pct}%)
        </span>
      );
    }},
  ];

  const fields = [
    { name: "nom", label: "Nom du projet", type: "text", required: true, colSpan: 2 },
    { name: "client_id", label: "Client", type: "select", options: clientOptions, required: true, colSpan: 2 },
    { name: "type_projet", label: "Type de projet", type: "select", options: TYPES_PROJET, colSpan: 1 },
    { name: "statut", label: "Statut", type: "select", options: STATUTS_PROJET, colSpan: 1 },
    { name: "date_debut", label: "Date de début", type: "date", colSpan: 1 },
    { name: "date_fin_prevue", label: "Date de fin prévue", type: "date", colSpan: 1 },
    { name: "budget_previsionnel", label: "Budget prévisionnel (DH)", type: "number", step: "0.01", colSpan: 2 },
  ];

  return <div className="space-y-6">
    {scope.project && <ProjectScope scope={scope} />}
    <CrudManager filterRow={scope.project ? row => row.id === scope.project : undefined} title="Projets" subtitle="Pour un projet partagé, créez-le dans Organisation puis sélectionnez ici le client de facturation et le budget."
    canDelete={(row) => !row.org_project_key}
    editFields={(row, all) => {
      if (!row.org_project_key) return all;
      const name = row.org_client_name?.trim();
      const options = [...clientOptions];
      if (!row.client_id && name && !options.some((c) => c.label.trim().toLowerCase() === name.toLowerCase())) {
        options.push({ value: "new_from_org", label: `Créer la fiche « ${name} »` });
      }
      return all.filter((f) => ["client_id", "budget_previsionnel"].includes(f.name))
        .map((f) => f.name === "client_id" ? { ...f, options } : f);
    }} endpoint="/projects"
    testid="projets" columns={columns} fields={fields}
    initialValues={{ type_projet: "Architecture", statut: "En cours" }} />
  </div>;
}
