import { useState } from "react";
import { useProjectScope, ProjectScope } from "@/finance/components/ProjectScope";
import { useAuth } from "@/finance/context/AuthContext";
import { ExpenseCalendar, ExpenseReceipt, PlanExpense } from "@/finance/components/ExpenseTools";
import { CrudManager } from "@/finance/components/CrudManager";
import { useRefData } from "@/finance/hooks/useRefData";
import { StatusBadge } from "@/finance/components/StatusBadge";
import { formatDH, formatDate, CATEGORIES_DEPENSES, MODES_PAIEMENT, STATUTS_PAIEMENT_DEP } from "@/finance/lib/format";

export default function Depenses() {
  const scope = useProjectScope();
  const admin = useAuth().user?.role === "admin";
  const [category, setCategory] = useState("");
  const { projectOptions } = useRefData();

  const columns = [
    { key: "date", label: "Date", render: (r) => <div className="whitespace-nowrap">
      {formatDate(r.date)}
      {r.statut_paiement === "Payée" && <div data-testid="expense-settlement" className="text-xs text-slate-500">
        {r.date_reglement ? "Réglée le " + formatDate(r.date_reglement) : "Règlement à préciser"}
      </div>}
    </div> },
    { key: "categorie", label: "Catégorie" },
    { key: "fournisseur", label: "Fournisseur" },
    { key: "description", label: "Description" },
    { key: "project_nom", label: "Projet" },
    { key: "montant_ht", label: "HT", align: "right", render: (r) => formatDH(r.montant_ht) },
    { key: "montant_ttc", label: "TTC", align: "right", render: (r) => formatDH(r.montant_ttc) },
    { key: "statut_paiement", label: "Statut", render: (r) => <StatusBadge value={r.statut_paiement} /> },
  ];

  if (admin) columns.push(
    { key: "justificatif", label: "Justificatif", render: row => <ExpenseReceipt row={row} /> },
    { key: "serie", label: "Récurrence", render: row => <PlanExpense row={row} /> },
  );

  const fields = [
    { name: "date", label: "Date de la dépense", type: "date", required: true, colSpan: 1 },
    { name: "categorie", label: "Catégorie", type: "select", options: CATEGORIES_DEPENSES, colSpan: 1 },
    { name: "fournisseur", label: "Fournisseur / Bénéficiaire", type: "text", colSpan: 2 },
    { name: "description", label: "Description", type: "text", colSpan: 2 },
    { name: "project_id", label: "Projet lié (optionnel)", type: "select", options: projectOptions, colSpan: 2 },
    { name: "montant_ht", label: "Montant HT (DH)", type: "number", min: 0, step: "0.01", colSpan: 1 },
    { name: "tva_pct", label: "TVA (%)", type: "number", min: 0, step: "0.01", colSpan: 1 },
    { name: "mode_paiement", label: "Mode de paiement", type: "select", options: MODES_PAIEMENT, colSpan: 1 },
    { name: "statut_paiement", label: "Statut de paiement", type: "select", options: STATUTS_PAIEMENT_DEP, colSpan: 1 },
    { name: "date_reglement", label: "Date de règlement", type: "date", colSpan: 1,
      visible: form => form.statut_paiement === "Payée" },
  ];

  return <div className="space-y-6">
    <div className="flex flex-wrap items-end gap-4">
      <ProjectScope scope={scope} />
      <label className="flex w-full flex-col gap-1 text-xs font-medium text-slate-600 sm:w-56">
        Catégorie de dépense
        <select data-testid="expense-category-filter" value={category} onChange={e => setCategory(e.target.value)}
          className="h-10 rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900">
          <option value="">Toutes les catégories</option>
          {CATEGORIES_DEPENSES.map(name => <option key={name}>{name}</option>)}
        </select>
      </label>
    </div>
    {admin && <ExpenseCalendar scope={scope} category={category} />}
    <CrudManager title="Dépenses" subtitle={admin ?
      "Joignez un justificatif définitif par dépense (PDF, JPEG ou PNG, 4 Mo). Une dépense avec justificatif ne peut plus être supprimée." :
      "Charges et décaissements du cabinet"} endpoint="/depenses"
    canDelete={row => !row.justificatif}
    formNote={(form, previous) => form.statut_paiement === "Payée" ?
      previous?.date_reglement ? "Vérifiez la date du règlement effectif." :
        "Si le règlement a eu lieu le jour de la dépense, vous pouvez laisser la date de règlement vide." :
      "Les dépenses impayées restent hors des décaissements."}
    checkForm={(form, previous) => form.statut_paiement === "Payée" && previous?.date_reglement &&
      !form.date_reglement ? "Conservez ou corrigez la date de règlement." : ""}
    testid="depenses" filterRow={row => scope.matches(row) && (!category || row.categorie === category)} disableCreate={scope.unavailable} columns={columns} fields={fields}
    initialValues={{ project_id: scope.current?.id, categorie: category || "Fournisseurs", tva_pct: 20, mode_paiement: "Virement", statut_paiement: "Payée" }} />
  </div>;
}
