import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FileDown } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/finance/context/AuthContext";
import { api, formatApiErrorDetail } from "@/finance/lib/api";
import { formatDate, formatDH } from "@/finance/lib/format";
import { Button } from "@/shared/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/shared/components/ui/dialog";
import { Input } from "@/shared/components/ui/input";

function invoiceLink(id, project) {
  const query = new URLSearchParams();
  if (project) query.set("project", project);
  query.set("invoice", id);
  return "/factures?" + query;
}

// A Moroccan calendar day can differ from the device's local day and from UTC.
function studioToday() {
  const parts = new Intl.DateTimeFormat("en", {
    timeZone: "Africa/Casablanca", day: "2-digit", month: "2-digit", year: "numeric",
  }).formatToParts(new Date());
  return ["year", "month", "day"].map(type => parts.find(part => part.type === type).value).join("-");
}

export function DownloadPdf({ kind, row }) {
  const [busy, setBusy] = useState(false);
  async function download() {
    if (busy) return;
    setBusy(true);
    try {
      const { data } = await api.get(`/${kind}/${encodeURIComponent(row.id)}/pdf`, { responseType: "blob" });
      if (!data.size || data.type.split(";")[0] !== "application/pdf") throw new Error();
      const url = URL.createObjectURL(data);
      try {
        const a = document.createElement("a");
        a.href = url;
        a.download = String(row.numero || kind).replace(/[^A-Za-z0-9_-]/g, "_") + ".pdf";
        a.click();
      } finally {
        setTimeout(() => URL.revokeObjectURL(url), 30000);
      }
    } catch (error) {
      let detail;
      try {
        const content = error.response?.data;
        detail = (content instanceof Blob ? JSON.parse(await content.text()) : content)?.detail;
      } catch {
        // Some network and proxy errors have no structured response.
      }
      toast.error(detail ? formatApiErrorDetail(detail) : "Le PDF est indisponible. Veuillez réessayer.");
    } finally {
      setBusy(false);
    }
  }
  return <button type="button" data-testid={kind + "-pdf-btn"} disabled={busy} onClick={download}
    aria-label={`Télécharger ${row.numero} en PDF`}
    className="inline-flex items-center gap-1 rounded py-2 pr-2 text-xs font-medium text-[#451119] hover:underline disabled:opacity-60">
    <FileDown className="h-4 w-4" /> {busy ? "Préparation…" : "PDF"}
  </button>;
}

function ConvertDialog({ quote, close }) {
  const [issue, setIssue] = useState(studioToday);
  const [due, setDue] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const sending = useRef(false);
  const navigate = useNavigate();
  const qc = useQueryClient();

  async function convert(event) {
    event.preventDefault();
    if (sending.current) return;
    if (!issue || (due && due < issue)) {
      setError("Vérifiez la date d’émission et l’échéance.");
      return;
    }
    sending.current = true;
    setPending(true);
    setError("");
    try {
      const { data } = await api.post(`/devis/${encodeURIComponent(quote.id)}/convertir`, {
        date_emission: issue, date_echeance: due, revision: quote.revision || 0,
      });
      qc.setQueryData(["/devis"], rows => rows?.map(row => row.id === quote.id ?
        { ...row, facture_id: data.id, facture_numero: data.numero } : row));
      qc.invalidateQueries();
      toast.success(`Facture ${data.numero} liée au devis ${quote.numero}.`);
      navigate(invoiceLink(data.id, data.project_id || quote.project_id));
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail));
      if (err.response?.status === 409) qc.invalidateQueries({ queryKey: ["/devis"] });
      sending.current = false;
      setPending(false);
    }
  }

  return <Dialog open onOpenChange={open => { if (!open && !sending.current) close(); }}>
    <DialogContent className="max-h-[90vh] w-[calc(100%-2rem)] max-w-lg overflow-y-auto rounded-lg bg-white">
      <DialogHeader>
        <DialogTitle className="pr-5 text-[#451119]">Convertir le devis en facture</DialogTitle>
        <DialogDescription>{quote.numero} · {formatDate(quote.date)} · {quote.statut}</DialogDescription>
      </DialogHeader>
      <div className="min-w-0 space-y-1 break-words rounded-lg border border-[#A57945]/30 bg-[#FAF7F1] p-4 text-sm">
        <p className="font-semibold text-[#451119]">{quote.client_nom}</p>
        {quote.project_id && <p>{quote.project_nom}</p>}
        {quote.objet && <p>{quote.objet}</p>}
        <p className="pt-2 text-slate-600">{formatDH(quote.montant_ht)} HT · TVA {quote.tva_pct} %</p>
        <p className="text-lg font-semibold tabular-nums text-[#451119]">{formatDH(quote.montant_ttc)} TTC</p>
      </div>
      <form className="grid min-w-0 gap-4" onSubmit={convert}>
        <div className="grid gap-3 text-sm font-medium sm:grid-cols-2">
          <label className="min-w-0">Date d’émission
            <Input type="date" data-testid="conversion-emission" className="mt-1 min-w-0" required disabled={pending}
              value={issue} onChange={e => setIssue(e.target.value)} />
          </label>
          <label className="min-w-0">Échéance (facultative)
            <Input type="date" data-testid="conversion-echeance" className="mt-1 min-w-0" min={issue} disabled={pending}
              value={due} onChange={e => setDue(e.target.value)} />
          </label>
        </div>
        <p className="text-sm text-slate-600">La facture reprendra le montant total. Le devis et la facture seront verrouillés. Aucun paiement ne sera enregistré.</p>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <DialogFooter className="gap-2">
          <Button type="button" disabled={pending} variant="outline" onClick={close}>Annuler</Button>
          <Button type="submit" data-testid="conversion-confirm" disabled={pending || !issue}
            className="bg-[#A57945] hover:bg-[#451119]">{pending ? "Création…" : "Créer la facture"}</Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>;
}

// Keep the version reviewed by the user until they cancel and reopen the dialog.
// The server will reject the conversion if the quote changed in another tab.
export function QuoteNumber({ row }) {
  const { user } = useAuth();
  const [selected, setSelected] = useState(null);
  return <div className="min-w-max">
    <span className="font-medium text-[#451119]">{row.numero}</span>
    <div className="flex items-center gap-1">
      <DownloadPdf kind="devis" row={row} />
      {row.facture_id ? <Link data-testid="devis-invoice-link" className="inline-flex items-center gap-1 py-2 text-xs font-medium text-[#805322] underline underline-offset-2"
        to={invoiceLink(row.facture_id, row.project_id)}>{row.facture_numero || "Voir la facture"} <ArrowRight size={14} /></Link> :
        user?.role === "admin" && <button type="button" data-testid="devis-convert-btn"
          className="inline-flex items-center gap-1 rounded py-2 text-xs font-medium text-[#805322] hover:underline"
          onClick={() => setSelected(row)}>Créer la facture <ArrowRight size={14} /></button>}
    </div>
    {selected && <ConvertDialog quote={selected} close={() => setSelected(null)} />}
  </div>;
}

export function InvoiceNumber({ row }) {
  const { user } = useAuth();
  const params = new URLSearchParams({ invoice: row.id });
  if (row.project_id) params.set("project", row.project_id);
  return <div className="min-w-max">
    <span className="font-medium text-[#451119]">{row.numero}</span>
    {row.devis_numero && <span className="block text-xs text-slate-500">Devis {row.devis_numero}</span>}
    <div className="flex items-center gap-1">
      <DownloadPdf kind="factures" row={row} />
      {user?.role === "admin" && row.solde_du > 0 && <Link to={"/paiements?" + params}
        data-testid="invoice-payment-link" className="py-2 text-xs font-medium text-[#805322] hover:underline">Saisir un paiement</Link>}
    </div>
  </div>;
}
