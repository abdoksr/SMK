import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ChevronDown } from "lucide-react";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { GhostBtn } from "./kit";
import StudioReadiness from "./StudioReadiness";
import OfflineBackup from "./OfflineBackup";

const labels = {
  task: ["Tâches", "Tasks"], urgent: ["Tâches urgentes", "Urgent tasks"],
  delivery: ["Livraisons", "Deliveries"], issue: ["Réserves", "Open issues"],
  invoice: ["Factures non soldées", "Outstanding invoices"], meeting: ["Réunions", "Meetings"],
  visit: ["Visites de chantier", "Site visits"], next: ["Prochaines visites", "Next visits"],
  contact: ["Relances", "Follow-ups"], assignment: ["Affectations", "Assignments"],
  mission: ["Missions", "Missions"], assigned_due: ["Tâches reçues", "Assigned tasks"],
  reminder: ["Rappels", "Reminders"],
};

export default function StudioStatus({ projectId }) {
  const { lang } = useLang();
  const fr = lang === "fr";
  const tr = (a, b) => fr ? a : b;
  const navigate = useNavigate();
  const [open, toggle] = useState(false);
  const { data, isFetching, error, refetch } = useQuery({
    queryKey: ["studio-status"], queryFn: async () => (await api.get("/studio/status")).data,
    enabled: open, retry: false, gcTime: 0, refetchInterval: open ? 60000 : false,
  });
  const date = iso => new Date(iso).toLocaleString(fr ? "fr-MA" : "en-GB", {
    timeZone: "Africa/Casablanca", dateStyle: "medium", timeStyle: "short",
  });
  const { mail, backup } = data || {};
  const rows = Object.entries(mail?.counts || {});
  const muted = { color: "var(--ink-muted)" };
  return <section className="mb-6 rounded-[10px] border text-sm" style={{
    borderColor: "var(--org-border)", color: "var(--ink)", backgroundColor: "var(--surface)",
  }}>
    <button type="button" className="flex w-full items-center justify-between gap-2 p-4 text-left font-medium"
      aria-expanded={open} aria-controls="studio-status" data-testid="studio-status-open" onClick={() => toggle(!open)}>
      {tr("Suivi du studio · Rappels et sauvegardes", "Studio overview · Reminders and backups")}
      <ChevronDown size={16} className={open ? "rotate-180" : ""} />
    </button>
    <div hidden={!open} id="studio-status" className="px-4 pb-4">
      {error && <p role="alert">{tr("État indisponible. Actualisez pour réessayer.", "Status unavailable. Refresh to retry.")}</p>}
      {data && !error && <div data-testid="studio-status" className="grid gap-5 md:grid-cols-2">
        <div className="space-y-2">
          <h3 className="font-semibold">{tr("Rappels en attente", "Pending reminders")}</h3>
          <p className="text-xs" style={muted}>{tr("Aperçu uniquement. Aucun e-mail envoyé.", "Preview only. No email sent.")}</p>
          {rows.length ? <dl className="space-y-1">{rows.map(([key, count]) =>
            <div key={key} className="flex justify-between gap-2">
              <dt>{labels[key]?.[fr ? 0 : 1] || key}</dt><dd className="tabular-nums">{count}</dd>
            </div>)}</dl> : <p>{tr("Aucun rappel en attente.", "No pending reminders.")}</p>}
          {mail.failed && <p role="alert">{tr("Le dernier contrôle automatique a échoué.", "Last automatic check failed.")}</p>}
          {mail.last && <p className="text-xs" style={muted}>{tr("Dernier contrôle", "Last check")} · {date(mail.last)}</p>}
          <GhostBtn onClick={() => navigate("/planning")}>{tr("Ouvrir le planning", "Open calendar")}</GhostBtn>
        </div>
        <div className="space-y-2">
          <h3 className="font-semibold">{tr("Sauvegarde et restauration", "Backup and restore")}</h3>
          {backup.last && <p>{tr("Restauration vérifiée", "Restore verified")} · {date(backup.last)}</p>}
          {backup.status === "failed" && <p role="alert" style={{ color: "var(--danger)" }}>
            {backup.full ? tr("Coffre plein. Export à prévoir.", "Vault full. Export required.") :
              tr("Échec de la sauvegarde ou de la restauration.", "Backup or restore failed.")}</p>}
          {data.automatic && backup.status !== "verified" && backup.status !== "failed" &&
            <p>{tr("Vérification du jour en attente", "Daily verification pending")}</p>}
          <p className="text-xs" style={muted}>{data.automatic ?
            tr("Chaque jour au réveil du serveur. Copie chiffrée sur le même cluster. Horaires du Maroc.",
              "Daily when the server wakes. Encrypted copy on the same cluster. Morocco time.") :
            tr("Cycle de préproduction inactif.", "Staging schedule inactive.")}</p>
          {open && <OfflineBackup />}
          <h3 className="pt-1 font-semibold">{tr("Réglages du studio", "Studio settings")}</h3>
          <p>Word · {data.template ? tr("Gabarit enregistré", "Saved template") : tr("Gabarit à fournir", "Template needed")}</p>
          <p>Google Drive · {data.drive === "linked" ? tr("Compte associé", "Account linked") :
            data.drive === "connect" ? tr("À connecter", "Connect account") : tr("À configurer", "Setup needed")}</p>
          <p>{tr("Envoi par e-mail", "Email delivery")} · {mail.configured ? tr("Paramètres présents", "Settings present") :
            tr("À configurer", "Setup needed")}</p>
        </div>
      </div>}
      {open && data && !error && <StudioReadiness projectId={projectId} />}
      <div className="mt-3"><GhostBtn onClick={() => refetch()} disabled={isFetching}>
        {isFetching ? tr("Chargement…", "Loading…") : tr("Actualiser", "Refresh")}
      </GhostBtn></div>
    </div>
  </section>;
}
