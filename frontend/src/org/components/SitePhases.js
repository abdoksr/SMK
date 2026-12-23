import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import api from "@/org/lib/api";
import { toast } from "sonner";

export default function SitePhases({ form, change, lock, tr }) {
  const { data, isError, refetch } = useQuery({
    queryKey: ["site-templates"], enabled: !form.final,
    queryFn: async () => (await api.get("/site-templates")).data,
    staleTime: 0, gcTime: 0,
  });
  const [review, setReview] = useState("");
  const selected = form.specialties || [];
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
    change({ checks, specialties, points, phase: form.phase || name(item) });
  }
  async function approve(item) {
    if (!window.confirm(tr("Je suis Khaoula et je valide cette version pour les PV du cabinet.", "I am Khaoula and approve this version for studio reports."))) return;
    lock(true);
    try {
      const { data: catalog } = await api.post("/site-templates/" + item.code + "/approve", { version: item.version, confirmed: true });
      await refetch();
      change({ specialties: selected.map((s) => catalog.items.find((v) => v.version === s.version) || s) });
      setReview("");
      toast.success(tr("Checklist validée", "Checklist approved"));
    } catch {
      toast.error(tr("Validation refusée. Vérifiez le compte et la version.", "Check reviewer and version."));
    } finally { lock(false); }
  }
  if (form.final) return selected.length ? <p className="text-sm">{selected.map(name).join(" · ")}</p> : null;
  if (isError) return <button onClick={() => refetch()}>{tr("Recharger les phases", "Reload phases")}</button>;
  if (!data) return <span>…</span>;
  return <details className="rounded-lg border p-3 text-sm" style={{ color: "var(--ink)", borderColor: "var(--org-border)" }}>
    <summary data-testid="site-phases" className="cursor-pointer font-semibold">{tr("Contrôles par phase", "Trade checklists")} · {selected.length}</summary>
    {data.items.map((item) => {
      const current = selected.find((s) => s.code === item.code);
      const old = current && current.version !== item.version;
      return <div key={item.code} className="mt-3 border-t pt-2" style={{ borderColor: "var(--org-border)" }}>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={!!current} data-testid={"phase-" + item.code} onChange={() => toggle(current || item, !!current)} />
          {name(item)}
        </label>
        <p className="text-xs" style={{ color: "var(--ink-muted)" }}>{old ? tr("Version modifiée. Retirez puis ajoutez la phase.", "Remove and reselect the updated version.") :
          item.approved_at ? tr("Validée par Khaoula", "Approved by Khaoula") + " · " + item.approved_at.slice(0, 10) :
          tr("Brouillon · à valider par Khaoula", "Draft · awaiting Khaoula’s approval")}</p>
        <button className="text-xs underline" data-testid={"review-" + item.code}
          onClick={() => setReview(review === item.code ? "" : item.code)}>{tr("Voir les contrôles", "Review items")}</button>
        {review === item.code && <div className="space-y-2 p-2">
          <ol className="list-decimal pl-4">{item.points.map(([, id, fr, en]) => <li key={id}>{tr(fr, en)}</li>)}</ol>
          {!old && !item.approved_at && data.can_review && <button className="rounded border px-3 py-2" data-testid={"approve-" + item.code}
            onClick={() => approve(item)}>{tr("Valider cette checklist", "Approve this checklist")}</button>}
        </div>}
      </div>;
    })}
  </details>;
}
