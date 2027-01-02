import { BillingScope } from "@/finance/components/BillingScope";
import { useProjectScope } from "@/finance/components/ProjectScope";
import { Link, useSearchParams } from "react-router-dom";
import { InvoiceNumber } from "@/finance/components/BillingDocuments";
import { CrudManager } from "@/finance/components/CrudManager";
import { useRefData } from "@/finance/hooks/useRefData";
import { StatusBadge } from "@/finance/components/StatusBadge";
import { formatDH, formatDate, TYPES_FACTURE } from "@/finance/lib/format";
import { AlertTriangle } from "lucide-react";

export default function Factures() {
  const scope = useProjectScope();
  const [params] = useSearchParams();
  const invoice = params.get("invoice");
  const { clientOptions, projectOptions } = useRefData();

  const columns = [
    { key: "numero", label: "N° Facture", render: (r) => <InvoiceNumber row={r} /> },
    { key: "date_emission", label: "Émission", render: (r) => formatDate(r.date_emission) },
    { key: "client_nom", label: "Client" },
    { key: "project_nom", label: "Projet", render: row => <div className="max-w-xs break-words">
      {row.project_nom}{row.objet && <span className="mt-1 block line-clamp-2 text-xs text-slate-500" title={row.objet}>{row.objet}</span>}
    </div> },
    { key: "montant_ttc", label: "TTC", align: "right", render: (r) => formatDH(r.montant_ttc) },
    { key: "montant_encaisse", label: "Encaissé", align: "right", render: (r) => formatDH(r.montant_encaisse) },
    { key: "solde_du", label: "Solde dû", align: "right", render: (r) => formatDH(r.solde_du) },
    { key: "date_echeance", label: "Échéance", render: (r) => formatDate(r.date_echeance) },
    { key: "statut", label: "Statut", render: (r) => (
      <div className="flex flex-col gap-1">
        <StatusBadge value={r.statut} />
        {r.en_retard && (
          <span data-testid="facture-retard" className="inline-flex items-center gap-1 text-xs font-semibold text-red-600">
            <AlertTriangle className="h-3 w-3" /> ⚠ RETARD {r.jours_retard}j
          </span>
        )}
      </div>
    )},
  ];

  const fields = [
    { name: "date_emission", label: "Date d'émission", type: "date", required: true, colSpan: 1 },
    { name: "date_echeance", label: "Date d'échéance", type: "date", colSpan: 1 },
    { name: "client_id", label: "Client", type: "select", options: clientOptions, required: true, colSpan: 2 },
    { name: "project_id", label: "Projet", type: "select", options: projectOptions, colSpan: 2 },
    { name: "objet", label: "Objet", type: "text", maxLength: 4000, colSpan: 2 },
    { name: "type_facture", label: "Type de facture", type: "select", options: TYPES_FACTURE, colSpan: 2 },
    { name: "montant_ht", label: "Montant HT (DH)", type: "number", min: 0, step: "0.01", colSpan: 1 },
    { name: "tva_pct", label: "TVA (%)", type: "number", min: 0, step: "0.01", colSpan: 1 },
  ];

  return <div className="space-y-6">
    <BillingScope scope={scope} />
    {invoice && <Link className="inline-block text-sm text-[#451119] underline underline-offset-4"
      to={scope.project ? "/factures?project=" + encodeURIComponent(scope.project) : "/factures"}>
      Afficher toutes les factures{scope.current ? " du projet" : ""}
    </Link>}
    <CrudManager key={invoice || "all"} title="Factures" subtitle="Statut et retards calculés automatiquement — FA-AAAA-001" endpoint="/factures"
      canDelete={() => false} canModify={row => !row.devis_id && !row.phase_id && !row.montant_encaisse}
      checkForm={form => form.date_echeance && form.date_echeance < form.date_emission ? "L’échéance précède la date d’émission." : ""}
      identifyCreate testid="factures" filterRow={row => scope.matches(row) && (!invoice || row.id === invoice)}
      disableCreate={scope.unavailable || !!invoice} columns={columns} fields={fields}
      initialValues={{ project_id: scope.current?.id, client_id: scope.current?.client_id, type_facture: "Facture unique", tva_pct: 20 }} />
  </div>;
}
