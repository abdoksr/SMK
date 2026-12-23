import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Building2 } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/finance/context/AuthContext";
import { api, formatApiErrorDetail } from "@/finance/lib/api";
import { COMPANY_NAME } from "@/finance/lib/company";
import { Button } from "@/shared/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/shared/components/ui/dialog";
import { Input } from "@/shared/components/ui/input";
import { Textarea } from "@/shared/components/ui/textarea";
import { ProjectScope } from "./ProjectScope";

const endpoint = "/studio-emetteur";

function IssuerDialog({ close }) {
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: [endpoint],
    queryFn: async ({ signal }) => (await api.get(endpoint, { signal })).data,
    gcTime: 0, staleTime: Infinity, retry: false,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);

  async function save(event) {
    event.preventDefault();
    if (sending.current) return;
    const form = new FormData(event.currentTarget);
    sending.current = true;
    setBusy(true);
    setError("");
    try {
      await api.put(endpoint, {
        adresse: form.get("adresse").trim(),
        ice: form.get("ice").trim(),
      });
      toast.success("Coordonnées du studio enregistrées.");
      close();
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail));
      setBusy(false);
      sending.current = false;
    }
  }

  return <Dialog open onOpenChange={open => { if (!open && !sending.current) close(); }}>
    <DialogContent className="max-h-[90vh] w-[calc(100%-2rem)] max-w-lg overflow-y-auto rounded-lg bg-white">
      <DialogHeader>
        <DialogTitle className="pr-4 text-[#451119]">Coordonnées du studio</DialogTitle>
        <DialogDescription>{COMPANY_NAME} · Émetteur des devis et factures</DialogDescription>
      </DialogHeader>
      {isPending ? <p role="status" className="text-sm">Chargement…</p> :
        isError ? <p role="alert" className="text-sm text-red-700">
          Chargement impossible. <button type="button" className="underline" onClick={() => refetch()}>Réessayer</button>
        </p> :
        <form className="grid min-w-0 gap-4" onSubmit={save}>
          <label className="text-sm font-medium text-slate-600">Adresse du studio
            <Textarea name="adresse" data-testid="studio-issuer-address" className="mt-1" rows={3}
              maxLength={400} defaultValue={data.adresse || ""} disabled={busy} />
          </label>
          <label className="text-sm font-medium text-slate-600">ICE du studio
            <Input name="ice" data-testid="studio-issuer-ice" className="mt-1" type="text"
              maxLength={40} defaultValue={data.ice || ""} disabled={busy} />
          </label>
          <p className="text-sm text-slate-600">
            Le PDF signale les coordonnées manquantes. Les pièces créées avec des coordonnées complètes les conservent. Les autres utilisent les coordonnées actuelles à chaque export.
          </p>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <DialogFooter className="gap-2">
            <Button type="button" disabled={busy} variant="outline" onClick={close}>Annuler</Button>
            <Button type="submit" data-testid="studio-issuer-save" disabled={busy}
              className="bg-[#A57945] hover:bg-[#451119]">{busy ? "Enregistrement…" : "Enregistrer"}</Button>
          </DialogFooter>
        </form>}
    </DialogContent>
  </Dialog>;
}

export function BillingScope({ scope }) {
  const [editing, setEditing] = useState(false);
  const { user } = useAuth();
  const admin = user?.role === "admin";
  return <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
    <div className="min-w-0 flex-1 basis-72"><ProjectScope scope={scope} /></div>
    {admin && <Button data-testid="studio-issuer-open" variant="ghost" size="sm" type="button"
      className="text-[#451119] hover:bg-[#A57945]/10" onClick={() => setEditing(true)}>
      <Building2 className="mr-1 h-4 w-4" /> Coordonnées du studio
    </Button>}
    {admin && editing && <IssuerDialog close={() => setEditing(false)} />}
  </div>;
}
