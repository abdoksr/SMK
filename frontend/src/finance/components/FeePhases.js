import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useAuth } from "@/finance/context/AuthContext";
import { api, formatApiErrorDetail } from "@/finance/lib/api";
import { formatDate, formatDH, TYPES_FACTURE } from "@/finance/lib/format";
import { Button } from "@/shared/components/ui/button";
import { Input } from "@/shared/components/ui/input";

function PhaseForm({ entry, project, finish }) {
  const { row, issue } = entry;
  const client = useQueryClient();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    const data = Object.fromEntries(new FormData(event.currentTarget));
    const url = "/honoraires/" + project.id + "/" + row.id;
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      if (issue) {
        const result = await api.post(url + "/facturer", {
          ...data, revision: row.revision, confirmed: data.confirmed === "on",
        });
        toast.success("Facture " + result.data.numero + " créée.");
      } else {
        await api.put(url, { ...data, client_id: project.client_id, revision: row.revision });
        toast.success("Phase enregistrée.");
      }
      await client.invalidateQueries();
      finish();
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail));
      if (err.response?.status === 409) client.invalidateQueries({ queryKey: ["/honoraires", project.id] });
    } finally {
      setBusy(false);
      pending.current = false;
    }
  }

  return <form onSubmit={submit} className="mt-4 border-t pt-4" data-testid="phase-form">
    <fieldset disabled={busy} className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
      {issue ? <>
        <p className="break-words sm:col-span-2">{row.objet} · {formatDH(row.montant_ht)} HT · TVA {row.tva_pct} % · {project.client_nom}</p>
        <label className="grid gap-1 sm:col-span-2">Type de facture
          <select name="type_facture" required defaultValue="" className="h-10 rounded-md border bg-white px-3">
            <option disabled value="">Choisir le type</option>
            {TYPES_FACTURE.map(t => <option key={t}>{t}</option>)}
          </select>
        </label>
        <label>Date d’émission<Input type="date" name="date_emission" required /></label>
        <label>Échéance (facultatif)<Input type="date" name="date_echeance" /></label>
        <label className="flex items-start gap-2 sm:col-span-2">
          <input type="checkbox" className="mt-1" name="confirmed" required />
          Je confirme la validation de cette phase par Khaoula et j’ai vérifié qu’elle n’a pas déjà été facturée, y compris via un devis.
        </label>
      </> : <>
        <label>Phase / objet de la facture<Input name="objet" maxLength={300} defaultValue={row.objet} required /></label>
        <label>Date prévue<Input type="date" name="date" required defaultValue={row.date} /></label>
        <label>Montant HT (DH)<Input type="number" name="montant_ht" min="0.01" step="0.01" required defaultValue={row.montant_ht} /></label>
        <label>TVA (%)<Input type="number" name="tva_pct" min="0" step="0.01" required defaultValue={row.tva_pct} /></label>
      </>}
      {error && <p role="alert" className="text-red-700 sm:col-span-2">{error}</p>}
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <Button type="submit" className="bg-[#451119]">{busy ? "Enregistrement…" : issue ? "Émettre la facture" : "Enregistrer la phase"}</Button>
        <Button type="button" variant="outline" onClick={finish}>Annuler</Button>
      </div>
    </fieldset>
  </form>;
}

export function FeePhases({ project }) {
  const { user } = useAuth();
  const [entry, setEntry] = useState(null);
  const { data = [], isError, refetch, isPending } = useQuery({
    queryKey: ["/honoraires", project?.id],
    queryFn: async ({ signal }) => (await api.get("/honoraires/" + project.id, { signal })).data,
    enabled: !!project?.client_id,
  });
  const edit = user?.role === "admin" && !entry && !isPending && !isError;
  const total = rows => formatDH(rows.reduce((sum, row) => sum + Math.round(row.montant_ht * 100), 0) / 100);
  return <details className="min-w-0 rounded-lg border bg-white p-4 shadow-sm" data-testid="fee-phases">
    <summary className="cursor-pointer font-medium text-[#451119]">Honoraires par phase</summary>
    {!project?.client_id ? <p className="mt-2 text-sm">Sélectionnez un projet rattaché à un client pour préparer son échéancier.</p> :
      <div className="mt-3 space-y-3 text-sm">
        <p className="text-slate-600">Saisissez les montants convenus. Aucune émission automatique. La conversion d’un devis reste une facturation intégrale distincte.</p>
        {isPending ? <p>Chargement…</p> : isError ? <button className="underline" onClick={() => refetch()}>Recharger l’échéancier</button> :
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Prévu HT {total(data)} · Reste à facturer HT {total(data.filter(p => !p.facture_id))}</span>
            {edit && <Button variant="outline" onClick={() => setEntry({ row: { id: crypto.randomUUID(), revision: 0 } })}>Ajouter une phase</Button>}
          </div>}
        {data.map(row => <div key={row.id} className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
          <p className="min-w-0 break-words">{formatDate(row.date)} · {row.objet} · {formatDH(row.montant_ht)} HT · TVA {row.tva_pct} %</p>
          {row.facture_id ? <Link className="text-[#451119] underline" to={"/factures?project=" + project.id + "&invoice=" + row.facture_id}>{row.facture_numero}</Link> :
            edit && <div className="flex gap-3"><button onClick={() => setEntry({ row })} className="underline">Modifier</button>
              <button onClick={() => setEntry({ row, issue: true })} className="font-medium text-[#451119] underline">Facturer la phase</button></div>}
        </div>)}
        {entry && <PhaseForm entry={entry} project={project} finish={() => setEntry(null)} />}
      </div>}
  </details>;
}
