import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiErrorDetail } from "@/finance/lib/api";
import { ProjectScope, useProjectScope } from "@/finance/components/ProjectScope";
import { Table, TableBody, TableHead, TableHeader, TableRow, TableCell, TableFooter } from "@/shared/components/ui/table";
import { formatDH } from "@/finance/lib/format";
import { Card } from "@/shared/components/ui/card";
import { Button } from "@/shared/components/ui/button";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/shared/components/ui/select";

const MONTHS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"];

export default function Rapports() {
  const scope = useProjectScope();
  const month = new URLSearchParams(window.location.search).get("month") || "";
  const init = /^([1-9]\d{3})-(0[1-9]|1[0-2])$/.exec(month);
  const now = new Date();
  const [periode, setPeriode] = useState("mensuel");
  const [mois, setMois] = useState(init ? Number(init[2]) : now.getMonth() + 1);
  const [annee, setAnnee] = useState(init ? Number(init[1]) : now.getFullYear());
  const [downloading, setDownloading] = useState(false);

  const params = { periode, mois, annee, project_id: scope.project || undefined };
  const { data, error, refetch } = useQuery({
    queryKey: ["/rapports", params],
    queryFn: async () => (await api.get("/rapports", { params })).data,
    retry: false,
  });

  const exportPdf = async () => {
    setDownloading(true);
    try {
      const res = await api.get("/rapports/pdf", { params, responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `rapport_${periode}_${annee}_${mois}${scope.project ? "_" + scope.project : ""}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => window.URL.revokeObjectURL(url), 30000);
      toast.success("Rapport PDF téléchargé");
    } catch (e) {
      toast.error("Erreur lors de la génération du PDF");
    } finally {
      setDownloading(false);
    }
  };

  const years = [...new Set([now.getFullYear(), now.getFullYear() - 1, now.getFullYear() - 2, annee])];
  const ready = data && Array.isArray(data.depenses_par_categorie) && (data.project_id || "") === scope.project;
  const cards = ready ? [
    { label: "Encaissements", value: formatDH(data.encaisse), accent: "#10B981" },
    { label: "Décaissements TTC", value: formatDH(data.depenses_payees), accent: "#F97316" },
    { label: "Encaissements − décaissements", value: formatDH(data.solde_periode), accent: "#451119" },
    { label: "Facturé TTC · " + data.nb_factures + " facture(s)", value: formatDH(data.facture_ttc), accent: "#A57945" },
    { label: "Reste à encaisser · toutes dates", value: formatDH(data.a_encaisser), accent: "#A57945" },
    { label: "Facturé HT − dépenses HT", value: formatDH(data.benefice), accent: "#451119" },
  ] : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight text-[#451119]">Bilan et rapports</h1>
      </div>

      <ProjectScope scope={scope} />
      <Card className="flex flex-wrap items-end gap-4 border-slate-200 p-5 shadow-sm">
        <div className="w-44">
          <label className="text-xs font-medium text-slate-600">Période</label>
          <Select value={periode} onValueChange={setPeriode}>
            <SelectTrigger data-testid="rapport-periode" className="mt-1 bg-white"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="mensuel">Mensuel</SelectItem>
              <SelectItem value="trimestriel">Trimestriel</SelectItem>
              <SelectItem value="annuel">Annuel</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {periode !== "annuel" && (
          <div className="w-44">
            <label className="text-xs font-medium text-slate-600">Mois</label>
            <Select value={String(mois)} onValueChange={(v) => setMois(Number(v))}>
              <SelectTrigger data-testid="rapport-mois" className="mt-1 bg-white"><SelectValue /></SelectTrigger>
              <SelectContent>{MONTHS.map((m, i) => <SelectItem key={i} value={String(i + 1)}>{m}</SelectItem>)}</SelectContent>
            </Select>
          </div>
        )}
        <div className="w-32">
          <label className="text-xs font-medium text-slate-600">Année</label>
          <Select value={String(annee)} onValueChange={(v) => setAnnee(Number(v))}>
            <SelectTrigger data-testid="rapport-annee" className="mt-1 bg-white"><SelectValue /></SelectTrigger>
            <SelectContent>{years.map((y) => <SelectItem key={y} value={String(y)}>{y}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <Button data-testid="export-pdf-btn" onClick={exportPdf} disabled={downloading || !ready || !!error} className="ml-auto bg-[#A57945] hover:bg-[#451119]">
          <FileDown className="mr-2 h-4 w-4" /> {downloading ? "Génération..." : "Exporter en PDF"}
        </Button>
      </Card>

      {error ? <div role="alert" className="text-sm text-red-700">
        {formatApiErrorDetail(error.response?.data?.detail)}
        <button className="ml-2 underline" onClick={() => refetch()}>Réessayer</button>
      </div> : !data ? <p role="status">Chargement du bilan…</p> : !ready ?
        <p role="alert">Le service Finance doit être mis à jour pour afficher le bilan demandé.</p> : <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map((c) => (
          <Card key={c.label} className="border-l-4 p-5 shadow-sm" style={{ borderLeftColor: c.accent }}>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{c.label}</p>
            <p className="mt-2 text-2xl font-light text-[#451119]">{c.value}</p>
          </Card>
        ))}
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-600">
        <span>Facturé HT · {formatDH(data.chiffre_affaires)}</span>
        <span>Dépenses HT · {formatDH(data.depenses_ht)}</span>
      </div>
      <ExpensesByCategory data={data} />
      </>}
    </div>
  );
}

function ExpensesByCategory({ data }) {
  const rows = data.depenses_par_categorie;
  const totals = {
    categorie: "Total", nombre: rows.reduce((n, row) => n + row.nombre, 0),
    payees: data.depenses_payees, impayees: data.depenses_impayees, ttc: data.depenses,
  };
  const rowCells = row => <>
    <TableCell className="min-w-36">{row.categorie}</TableCell>
    <TableCell className="text-right">{row.nombre}</TableCell>
    {["payees", "impayees", "ttc"].map(key =>
      <TableCell key={key} className="whitespace-nowrap text-right tabular-nums">{formatDH(row[key])}</TableCell>
    )}
  </>;
  return (
    <Card className="overflow-hidden border-slate-200 shadow-sm" data-testid="rapport-categories">
      <div className="px-5 py-4">
        <h2 className="text-lg font-medium text-[#451119]">Dépenses par catégorie</h2>
        <p className="text-sm text-slate-500">Les flux suivent les dates d’encaissement et de règlement. Le nombre, les engagements et leur part encore impayée suivent la date de la dépense. Un décaissement peut concerner une charge d’un autre mois.</p>
        {data.reglements_sans_date > 0 && <p data-testid="reglements-sans-date" className="mt-1 text-sm text-amber-800">
          {data.reglements_sans_date} règlement(s) sans date distincte. La date de la dépense a été utilisée.
        </p>}
      </div>
      <Table>
        <TableHeader>
          <TableRow className="bg-slate-50">
            <TableHead>Catégorie</TableHead>
            {["Nombre", "Décaissé TTC", "Impayé TTC", "Engagé TTC"].map(label =>
              <TableHead key={label} className="text-right">{label}</TableHead>
            )}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.length === 0 && <TableRow><TableCell colSpan={5} className="py-5 text-center text-slate-500">Aucune dépense sur cette période.</TableCell></TableRow>}
          {rows.map(row => <TableRow data-testid="rapport-category" key={row.categorie}>{rowCells(row)}</TableRow>)}
        </TableBody>
        <TableFooter><TableRow>{rowCells(totals)}</TableRow></TableFooter>
      </Table>
      {!data.project_id && <p className="px-5 py-3 text-sm text-slate-600">Dont dépenses sans projet · {formatDH(data.depenses_sans_projet)}</p>}
    </Card>
  );
}
