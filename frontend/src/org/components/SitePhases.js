import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ListChecks } from "lucide-react";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { GhostBtn, Modal } from "./kit";
import { toast } from "sonner";

// The library is available before creating a visit. Reviewing its contents
// does not create a report or mark a phase as selected for any project.
export function ChecklistLibrary() {
  const { lang } = useLang();
  const tr = (a, b) => lang === "fr" ? a : b;
  const [open, setOpen] = useState(false);
  const [busy, lock] = useState(false);
  const title = tr("Checklists par phase", "Trade checklists");
  return <>
    <GhostBtn testId="open-site-library" onClick={() => setOpen(true)}><ListChecks size={16} />{title}</GhostBtn>
    {open && <Modal open title={title} testId="site-library" onClose={() => !busy && setOpen(false)}>
      <fieldset disabled={busy} className="min-w-0 text-sm" style={{ color: "var(--ink)" }}>
        <SitePhases tr={tr} lock={lock} />
      </fieldset>
    </Modal>}
  </>;
}

export default function SitePhases({ form, change, lock, tr, readOnly = false }) {
  const qc = useQueryClient();
  const { data, isError, refetch } = useQuery({
    queryKey: ["site-templates"], enabled: !readOnly && !form?.final,
    queryFn: async () => (await api.get("/site-templates")).data,
    staleTime: 0, gcTime: 0,
  });
  const [review, setReview] = useState("");
  const selected = form?.specialties || [];
  const name = (item) => tr(item.title, item.english);
  function toggle(item, active) {
    const checks = { ...form.checks };
    if (active) {
      const ids = item.points.map((p) => p[1]);
      if (form.photos?.some((photo) => ids.includes(photo.target))) {
        toast.error(tr("Retirez d’abord les photos de cette phase.", "Remove the photos attached to this phase first."));
        return;
      }
      if (!window.confirm(tr("Retirer cette phase et ses réponses du brouillon ?", "Remove this phase and its answers from the draft?"))) return;
      ids.forEach((id) => { delete checks[id]; });
    } else {
      item.points.forEach(([, id]) => { checks[id] = { result: "", note: "", assignee: "", due: "" }; });
    }
    const specialties = active ? selected.filter((s) => s.code !== item.code) : [...selected, item];
    const points = [...form.points.filter(([section]) => section !== "special"),
      ...specialties.flatMap((s) => s.points.map(([, id, fr, en]) => ["special", id, s.title + " · " + fr, s.english + " · " + en]))];
    change({ checks, specialties, points, phase: active ? form.phase : form.phase || name(item) });
  }
  async function approve(item) {
    const confirmation = tr("Je suis Khaoula et je valide cette version pour les PV du cabinet.", "I am Khaoula and approve this version for studio reports.");
    if (!window.confirm(name(item) + " · " + item.version.slice(0, 10) + "\n" + confirmation)) return;
    lock(true);
    try {
      const { data: catalog } = await api.post("/site-templates/" + item.code + "/approve", { version: item.version, confirmed: true });
      qc.setQueryData(["site-templates"], catalog);
      if (selected.some(s => s.version === item.version)) {
        change({ specialties: selected.map(s => catalog.items.find(v => v.version === s.version) || s) });
      }
      setReview("");
      toast.success(tr("Checklist validée", "Checklist approved"));
    } catch {
      toast.error(tr("Validation refusée. Vérifiez le compte et la version.", "Check reviewer and version."));
    } finally { lock(false); }
  }
  if (form?.final || readOnly) return selected.length ? <p className="text-sm">{selected.map(name).join(" · ")}</p> : null;
  if (isError) return <button type="button" onClick={() => refetch()}>{tr("Recharger les phases", "Reload phases")}</button>;
  if (!data) return <span>…</span>;
  const list = <>
    <p className="text-xs" style={{ color: "var(--ink-muted)" }}>{form
      ? tr("Cochez les lots à contrôler. Leurs points apparaissent sous « Contrôles spécialisés ».", "Choose trades to add their items under “Trade checks”.")
      : tr("Ouvrez chaque phase pour consulter ses contrôles. Seule Khaoula peut valider une checklist pour les PV du cabinet.", "Open a trade to review its items. Only Khaoula can approve a checklist for studio reports.")}</p>
    {data.items.map((item) => {
      const current = selected.find((s) => s.code === item.code);
      const old = current && current.version !== item.version;
      const expanded = review === item.code;
      const display = name(item);
      return <div key={item.code} className="mt-3 border-t pt-2" style={{ borderColor: "var(--org-border)" }}>
        {form ? <label className="flex cursor-pointer items-center gap-2 py-1 font-medium">
          <input type="checkbox" className="h-4 w-4 shrink-0" style={{ accentColor: "var(--org-accent)" }}
            checked={!!current} data-testid={"phase-" + item.code} onChange={() => toggle(current || item, !!current)} />
          {display}
        </label> : <h4 className="font-medium">{display}</h4>}
        <p className="text-xs" style={{ color: "var(--ink-muted)" }}>{old ? tr("Version modifiée. Retirez puis ajoutez la phase.", "Remove and reselect the updated version.") :
          item.approved_at ? tr("Validée par Khaoula", "Approved by Khaoula") + " · " + item.approved_at.slice(0, 10) :
          tr("Brouillon · à valider par Khaoula", "Draft · awaiting Khaoula’s approval")}</p>
        {current && !old && !current.approved_at && item.approved_at && <p className="mt-1 text-xs">{tr(
          "Enregistrez le brouillon pour prendre en compte la validation.", "Save the draft to apply the approval."
        )}</p>}
        <button type="button" className="py-2 text-xs underline" data-testid={"review-" + item.code} aria-expanded={expanded}
          aria-label={tr("Voir les contrôles · ", "Review items · ") + display} onClick={() => setReview(expanded ? "" : item.code)}>
          {expanded ? tr("Masquer les contrôles", "Hide items") : tr("Voir les contrôles", "Review items")} ({item.points.length})
        </button>
        {expanded && <div className="space-y-3 px-2 pb-2">
          <ol className="list-decimal space-y-1.5 pl-4">{item.points.map(([, id, fr, en]) => <li key={id}>{tr(fr, en)}</li>)}</ol>
          {!old && !item.approved_at && data.can_review && <button type="button" className="rounded border px-3 py-2" data-testid={"approve-" + item.code}
            onClick={() => approve(item)}>{tr("Valider cette checklist", "Approve this checklist")}</button>}
        </div>}
      </div>;
    })}
  </>;
  if (!form) return list;
  return <details className="rounded-lg border p-3 text-sm" style={{ color: "var(--ink)", borderColor: "var(--org-border)" }}>
    <summary data-testid="site-phases" className="cursor-pointer font-semibold">
      {tr("Contrôles par phase", "Trade checklists")} · {selected.length}/{data.items.length}
      <span className="my-1 block text-xs font-normal" style={{ color: "var(--ink-muted)" }}>
        {selected.length ? selected.map(name).join(" · ") : tr("Choisir les checklists de cette visite", "Choose checklists for this visit")}
      </span>
    </summary>
    {list}
  </details>;
}
