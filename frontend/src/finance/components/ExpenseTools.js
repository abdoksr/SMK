import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Paperclip } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiErrorDetail } from "@/finance/lib/api";
import { formatDate, formatDH, MODES_PAIEMENT } from "@/finance/lib/format";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogFooter } from "@/shared/components/ui/dialog";
import { Button } from "@/shared/components/ui/button";
import { Card } from "@/shared/components/ui/card";
import { Input } from "@/shared/components/ui/input";

const brand = "bg-[#A57945] hover:bg-[#451119]";
const action = "inline-flex items-center gap-1 text-xs font-medium text-[#451119] underline-offset-4 hover:underline disabled:opacity-60";
const field = "mt-1 h-10 w-full rounded-md border border-slate-200 bg-white px-3 text-sm";
const endpoint = "/depense-series";

export function ExpenseReceipt({ row }) {
  const qc = useQueryClient();
  const picker = useRef(null);
  const sending = useRef(false);
  const [busy, setBusy] = useState(false);
  const receipt = row.justificatif;
  const path = "/depenses/" + encodeURIComponent(row.id) + "/justificatif";

  async function choose(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || sending.current) return;
    if (file.size > 4000000 || !file.size || !/\.(pdf|png|jpe?g)$/i.test(file.name)) {
      return toast.error("Joignez un fichier PDF, JPEG ou PNG de 4 Mo maximum.");
    }
    sending.current = true;
    setBusy(true);
    try {
      const { data } = await api.post(path, file, {
        headers: { "Content-Type": "application/octet-stream", "X-File-Name": encodeURIComponent(file.name) },
      });
      qc.setQueryData(["/depenses"], rows => rows?.map(item =>
        item.id === row.id ? { ...item, justificatif: data } : item));
      toast.success("Justificatif conservé avec la dépense.");
    } catch (error) {
      toast.error(formatApiErrorDetail(error.response?.data?.detail));
      qc.invalidateQueries({ queryKey: ["/depenses"] });
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  async function download() {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    try {
      const { data } = await api.get(path, { responseType: "blob" });
      if (data.type.split(";")[0] !== "application/octet-stream" || data.size !== receipt.size) {
        throw new Error("Fichier incomplet");
      }
      const link = document.createElement("a");
      link.href = URL.createObjectURL(data);
      link.download = receipt.name;
      try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 30000); }
    } catch {
      toast.error("Impossible de télécharger le justificatif. Vérifiez son intégrité et vos droits.");
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  if (receipt) return <button type="button" data-testid="depenses-justificatif-download"
    onClick={download} disabled={busy} title={receipt.name} className={action}>
    <Paperclip size={14} /> <span className="max-w-32 truncate">{busy ? "Chargement…" : receipt.name}</span>
  </button>;
  return <>
    <button type="button" className={action} disabled={busy} onClick={() => picker.current?.click()}
      data-testid="depenses-justificatif-choose">
      <Paperclip size={14} /> {busy ? "Envoi…" : "Joindre"}
    </button>
    <input type="file" ref={picker} className="hidden" accept=".pdf,.png,.jpeg,.jpg" onChange={choose}
      aria-label="Joindre un justificatif" data-testid="depenses-justificatif-input" />
  </>;
}

// Anchor every month to the original day. Jan 31 → Feb 28 → Mar 31.
export function monthlyDates(first, count) {
  const [y, m, d] = first.split("-").map(Number);
  const size = Number(count);
  if (!y || !m || !d || !Number.isInteger(size) || size < 1 || size > 24) return [];
  return Array.from({ length: size }, (_, i) => {
    const end = new Date(Date.UTC(y, m + i, 0));
    end.setUTCDate(Math.min(d, end.getUTCDate()));
    return end.toISOString().slice(0, 10);
  });
}

function dialogAction(values, op) {
  const { first, count, requestId, amount, tax, status, day, paidAt, mode } = values;
  const { kind, row, date } = op;
  if (kind === "plan") {
    return [endpoint, { request_id: requestId, depense_id: row.id, echeances: monthlyDates(first, count) }];
  }
  const path = endpoint + "/" + encodeURIComponent(row.id);
  if (kind === "skip") return [path + "/ignorer", { echeance: date }];
  return [path + "/confirmer", { echeance: date, depense: {
    date: day, montant_ht: Number(amount), tva_pct: Number(tax), statut_paiement: status,
    date_reglement: status === "Payée" ? paidAt : null, mode_paiement: mode,
    project_id: row.project_id, categorie: row.categorie, fournisseur: row.fournisseur,
    description: row.description,
  } }];
}

const texts = {
  plan: ["Prévoir des dépenses", "Enregistrer les échéances", "Échéances enregistrées."],
  confirm: ["Confirmer la dépense", "Enregistrer la dépense", "Dépense enregistrée."],
  skip: ["Écarter cette échéance", "Écarter l’échéance", "Échéance écartée."],
};

function ExpenseDialog({ op, close }) {
  const { kind, row, date } = op;
  const [title, button, done] = texts[kind];
  const qc = useQueryClient();
  const sending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [values, setValues] = useState(() => ({
    first: "", count: 1, requestId: kind === "plan" ? crypto.randomUUID() : null,
    day: date, status: "Impayée", paidAt: "", amount: row.montant_ht, tax: row.tva_pct, mode: row.mode_paiement || "",
  }));
  const days = monthlyDates(values.first, values.count);
  const change = key => ({
    value: values[key] ?? "",
    onChange: event => { setValues({ ...values, [key]: event.target.value }); setError(""); },
  });

  async function submit(event) {
    event.preventDefault();
    if (sending.current) return;
    if (kind === "plan" && (!days.length || days[0] <= row.date)) {
      setError("Choisissez une première échéance après la dépense modèle.");
      return;
    }
    sending.current = true;
    setBusy(true);
    try {
      const [url, payload] = dialogAction(values, op);
      await api.post(url, payload);
      qc.invalidateQueries();
      toast.success(done);
      close();
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail));
      if (err.response?.status === 409) qc.invalidateQueries();
      sending.current = false;
      setBusy(false);
    }
  }

  return <Dialog open onOpenChange={next => { if (!next && !sending.current) close(); }}>
    <DialogContent className="max-h-[90vh] w-[calc(100%-2rem)] max-w-lg overflow-y-auto rounded-lg bg-white">
      <DialogHeader>
        <DialogTitle className="pr-5 text-[#451119]">{title}</DialogTitle>
        <DialogDescription>{[row.categorie, row.fournisseur, row.project_nom, formatDate(date || row.date)]
          .filter(Boolean).join(" · ")}</DialogDescription>
      </DialogHeader>
      <form className="space-y-4 text-sm text-slate-600" onSubmit={submit}>
        {row.description && <p className="break-words">{row.description}</p>}
        {kind === "plan" && <>
          <p>Modèle de {formatDH(row.montant_ht)} HT. Chaque échéance demandera une confirmation avant toute écriture.</p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label>Première échéance
              <Input type="date" required data-testid="depenses-serie-debut" {...change("first")} />
            </label>
            <label>Nombre de mois
              <Input type="number" min="1" max="24" required data-testid="depenses-serie-mois" {...change("count")} />
            </label>
          </div>
          {days.length > 0 && <div data-testid="depenses-serie-preview" className="text-xs">
            {days.map(formatDate).join(" · ")}
          </div>}
        </>}
        {kind === "skip" && <p>Cette date sera retirée du planning. Les dépenses déjà saisies resteront inchangées.</p>}
        {kind === "confirm" && <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label>Date de la dépense
            <Input type="date" required data-testid="depenses-confirm-date" {...change("day")} />
          </label>
          <label>Statut
            <select className={field} data-testid="depenses-confirm-statut" {...change("status")}>
              <option>Impayée</option><option>Payée</option>
            </select>
          </label>
          <label>Montant HT (DH)
            <Input type="number" min="0" step="0.01" required data-testid="depenses-confirm-ht" {...change("amount")} />
          </label>
          <label>TVA (%)
            <Input type="number" min="0" step="0.01" required {...change("tax")} />
          </label>
          <label>Mode de paiement
            <select className={field} required {...change("mode")}>
              <option value="">Choisir</option>
              {[...new Set([...MODES_PAIEMENT, row.mode_paiement].filter(Boolean))].map(m => <option key={m}>{m}</option>)}
            </select>
          </label>
          {values.status === "Payée" && <label>Date de règlement
            <Input type="date" data-testid="depenses-confirm-reglement" required {...change("paidAt")} />
          </label>}
        </div>}
        {error && <p role="alert" className="text-red-700">{error}</p>}
        <DialogFooter className="gap-2">
          <Button type="button" variant="outline" disabled={busy} onClick={close}>Annuler</Button>
          <Button type="submit" disabled={busy} data-testid="depenses-serie-submit" className={brand}>
            {busy ? "Enregistrement…" : button}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>;
}

export function PlanExpense({ row }) {
  const [open, setOpen] = useState(false);
  return <>
    <button type="button" className={action} data-testid="depenses-serie-create" onClick={() => setOpen(true)}>
      <CalendarPlus size={14} /> Prévoir
    </button>
    {open && <ExpenseDialog op={{ kind: "plan", row }} close={() => setOpen(false)} />}
  </>;
}

export function ExpenseCalendar({ scope, category }) {
  const [op, setOp] = useState(null);
  const { data, isError, refetch } = useQuery({
    queryKey: [endpoint], queryFn: async () => (await api.get(endpoint)).data,
  });
  if (isError) return <p role="alert" className="text-sm text-red-700">Échéances indisponibles.{" "}
    <button className="underline" onClick={() => refetch()}>Réessayer</button></p>;
  const pending = (data || []).filter(row => scope.matches(row) && (!category || row.categorie === category))
    .flatMap(row => row.echeances.map(date => ({
      date, row: { ...row, project_nom: row.project_id ?
        scope.projects.find(p => p.id === row.project_id)?.nom || "Projet indisponible" : "Sans projet" },
    }))).sort((a, b) => a.date.localeCompare(b.date));
  if (!pending.length) return null;
  return <Card className="overflow-hidden border-slate-200 bg-white p-4 shadow-sm">
    <details open>
      <summary className="cursor-pointer text-sm font-medium text-[#451119]">
        Dépenses à confirmer ({pending.length}) · hors bilan
      </summary>
      <div className="mt-3 max-h-56 overflow-y-auto">
        {pending.map(({ row, date }) => <div key={row.id + date} data-testid="depenses-echeance"
          className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 py-2 text-sm">
          <span>{formatDate(date)} · {[row.categorie, row.fournisseur, row.project_nom].filter(Boolean).join(" · ")}</span>
          <div className="flex flex-wrap items-center gap-3">
            <span className="tabular-nums">{formatDH(row.montant_ht)} HT</span>
            <button type="button" className={action} data-testid="depenses-serie-confirm"
              onClick={() => setOp({ kind: "confirm", row, date })}>Confirmer</button>
            <button type="button" className={action}
              onClick={() => setOp({ kind: "skip", row, date })}>Écarter</button>
          </div>
        </div>)}
      </div>
    </details>
    {op && <ExpenseDialog op={op} close={() => setOp(null)} />}
  </Card>;
}
