import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Check, Circle, Download } from "lucide-react";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { GhostBtn } from "./kit";

const muted = { color: "var(--ink-muted)" };
const accent = { color: "var(--org-accent)" };
const border = { borderColor: "var(--org-border)" };
const link = "inline-block py-1 text-sm font-medium underline underline-offset-2";

function Checks({ items }) {
  const fr = useLang().lang === "fr";
  return <ul className="space-y-1">
    {items.map(([present, text]) =>
      <li key={text} className="flex items-start gap-2">
        {present ? <Check size={15} style={accent} className="mt-0.5 shrink-0" /> :
          <Circle size={12} style={muted} className="ml-0.5 mt-1 shrink-0" />}
        <span><span className="sr-only">{present ? (fr ? "Détecté. " : "Detected. ") :
          (fr ? "À vérifier. " : "Check needed. ")}</span>{text}</span>
      </li>)}
  </ul>;
}

function Tags({ tr }) {
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState(false);
  async function download() {
    if (busy) return;
    setBusy(true);
    fail(false);
    try {
      const { data } = await api.get("/studio/word-tags.docx", { responseType: "blob", timeout: 20000 });
      if (!data?.size) throw new Error();
      const url = URL.createObjectURL(data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "SMK-AIDE-BALISES.docx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch {
      fail(true);
    } finally {
      setBusy(false);
    }
  }
  return <>
    <button type="button" data-testid="studio-word-tags" style={accent} onClick={download} disabled={busy}
      className="inline-flex items-center gap-1 py-1 font-medium underline underline-offset-2 disabled:opacity-50">
      <Download size={14} />{tr("Fiche des balises Word", "Word tag guide (French)")}
    </button>
    {error && <p role="alert">{tr("Téléchargement impossible. Réessayez.", "Unable to download. Please retry.")}</p>}
  </>;
}

function Section({ number, title, children }) {
  return <section className="min-w-0 space-y-2 break-words rounded-[10px] border p-3" style={border}>
    <h4 className="font-semibold"><span className="mr-2" style={accent}>{number}</span>{title}</h4>
    {children}
  </section>;
}

export default function StudioReadiness({ projectId }) {
  const [open, toggle] = useState(false);
  const { lang } = useLang();
  const tr = (fr, en) => lang === "fr" ? fr : en;
  const { data, error, refetch, isFetching } = useQuery({
    queryKey: ["studio-readiness"], enabled: open, retry: false, gcTime: 0,
    queryFn: async ({ signal }) => (await api.get("/studio/readiness", { signal, timeout: 20000 })).data,
  });
  const project = projectId ? "/projects/" + encodeURIComponent(projectId) : "/projects";
  const tab = name => project + (projectId ? "?tab=" + name : "");
  const { word, drive, site, finance, mail, security } = data || {};
  return <div className="mt-4 border-t pt-3" style={border}>
    <button type="button" className={link} style={accent} aria-expanded={open} aria-controls="studio-readiness"
      onClick={() => toggle(!open)} data-testid="studio-readiness-open">
      {open ? tr("Masquer les vérifications", "Hide checks") : tr("Préparer le studio et prévisualiser les rappels", "Prepare the studio and preview reminders")}
    </button>
    {open && <div id="studio-readiness" className="mt-3 space-y-3">
      {error && <p role="alert">{tr("Contrôles indisponibles. Réessayez.", "Checks unavailable. Try again.")}</p>}
      {data && !error && <>
        <p className="text-xs" style={muted}>
          {tr("Utilisez un projet fictif. Les coches indiquent les éléments détectés, sans appel à Google ni envoi de message.",
            "Use a fictional project. Check marks indicate detected settings. No Google requests or messages are sent.")}
        </p>
        <div className="grid gap-3 lg:grid-cols-2" data-testid="studio-readiness">
          <Section number="01" title={tr("Contrat d’architecte", "Architect agreement")}>
            <Checks items={[[word.saved, tr("Gabarit du studio enregistré", "Studio template saved")]]} />
            <p style={muted}>{tr("Recopiez les balises utiles dans une copie du modèle du studio. Comparez le Word et le PDF avant confirmation. La fiche d’aide ne peut pas servir de contrat.",
              "Copy relevant tags into a copy of the studio template. Check Word and PDF before confirming. The guide cannot serve as an agreement.")}</p>
            <div className="flex flex-wrap gap-x-4"><Tags tr={tr} />
              <Link data-testid="studio-contract-link" to={tab("contracts")} className={link} style={accent}>
                {tr("Tester le gabarit", "Test template")}</Link>
            </div>
          </Section>
          <Section number="02" title="Google Workspace">
            <Checks items={[
              [drive.checks.origins, tr("Application et adresse de retour OAuth", "App and OAuth callback URLs")],
              [drive.checks.oauth, tr("Identifiants OAuth présents", "OAuth credentials present")],
              [drive.checks.account, tr("Adresse du studio renseignée", "Studio email supplied")],
              [drive.checks.key, tr("Clé de chiffrement dédiée", "Separate encryption key")],
              [drive.linked, tr("Autorisation enregistrée", "Authorization recorded")],
            ]} />
            <p style={muted}>{tr("Vérifiez le classement dans la fiche du projet. La connexion réelle et les droits sur les dossiers sont à tester avec le compte professionnel.",
              "Check filing on the project page. Sign-in and folder permissions still require a live test with the studio account.")}</p>
            <Link className={link} style={accent} to={project}>{tr("Voir le classement prévu", "Preview filing")}</Link>
          </Section>
          <Section number="03" title={tr("Rappels par e-mail", "Email reminders")}>
            <Checks items={[
              [mail.checks.provider, tr("Paramètres de transport", "Transport settings") + " · " + mail.transport.toUpperCase()],
              [mail.checks.origin, tr("Adresse HTTPS du planning", "HTTPS calendar address")],
              [mail.checks.sender, tr("Expéditeur renseigné", "Sender supplied")],
              [mail.checks.recipient, tr("Compte courant autorisé à recevoir les rappels", "Current account on recipient list")],
              [mail.checks.hour, mail.hour ? tr("Heure des rappels au Maroc", "Reminder time in Morocco") + " · " + mail.hour.slice(0, 5) :
                tr("Horaire à corriger", "Check reminder time")],
            ]} />
            <details className="rounded-lg border p-2" style={border}>
              <summary data-testid="studio-digest-open" className="cursor-pointer font-medium">
                {tr("Aperçu à cette heure · aucun envoi", "Message preview now · no delivery")}</summary>
              <div className="mt-2 space-y-2 text-xs" data-testid="studio-digest">
                {mail.body ? <>
                  <p className="font-semibold">{mail.subject}</p>
                  <p className="whitespace-pre-wrap">{mail.body}</p>
                </> : <p>{mail.hour ? tr("Aucun rappel à inclure à cette heure.", "No reminders due at this time.") :
                  tr("Vérifiez l’heure configurée sur le serveur.", "Check the server schedule.")}</p>}
                <p style={muted}>{tr("Les affectations et les rappels à heure fixe sont pris en compte dès leur échéance. Les autres attendent l’heure configurée.",
                  "Assignments and timed reminders are included when due. Others wait until the scheduled hour.")}</p>
              </div>
            </details>
          </Section>
          <Section number="04" title={tr("Chantier", "Site visits")}>
            <p data-testid="studio-checklists">{site.approved} / {site.total} {tr("listes validées", "checklists approved")}</p>
            <p style={muted}>{tr("Les listes en attente restent à valider par Khaoula avant tout PV officiel. Sur un projet fictif, essayez une visite avec une réserve et une photo, puis relisez le PDF brouillon.",
              "Khaoula must approve pending checklists before official use. On a fictional project, test a visit with an issue and a photo, then review the draft PDF.")}</p>
            {!site.reviewer && <p>{tr("Ce compte ne peut pas approuver les listes.", "This account cannot approve checklists.")}</p>}
            <Link to={projectId ? tab("visits") : "/visits"} className={link} style={accent}>
              {tr("Ouvrir les visites", "Open visits")}</Link>
          </Section>
          <Section number="05" title="Finance">
            {finance.linked ? <Checks items={[
              [finance.name, tr("Nom du studio renseigné", "Studio name supplied")],
              [finance.address, tr("Adresse renseignée", "Address supplied")],
              [finance.ice, tr("ICE renseigné", "ICE supplied")],
            ]} /> : <p>{tr("Espace Finance non lié à ce compte.", "Finance not linked to this account.")}</p>}
            <p style={muted}>{tr("Rapprochez un devis, sa facture et un paiement fictifs avec le bilan mensuel. Faites vérifier les coordonnées, les PDF et les paramètres fiscaux par le comptable.",
              "Reconcile a sample quote, invoice and payment with the monthly report. Have your accountant check the studio details, PDFs and tax settings.")}</p>
            <a className={link} style={accent} href="/finance/devis">{tr("Coordonnées et devis", "Studio details and quotes")}</a>
          </Section>
          <Section number="06" title={tr("Accès au studio", "Studio access")}>
            <Checks items={[
              [security.available, tr("Double authentification disponible", "Two-factor authentication available")],
              [security.mfa, tr("Activée dans Organisation", "Enabled in Organisation")],
              [security.recovery, tr("Codes de récupération disponibles dans Organisation", "Recovery codes available in Organisation")],
            ]} />
            <p style={muted}>{tr("Préparez les codes hors ligne, puis activez la double authentification séparément dans chaque espace.",
              "Keep recovery codes offline and enable two-factor authentication in each workspace separately.")}</p>
            <div className="flex flex-wrap gap-x-4">
              <Link to="/security" className={link} style={accent}>Organisation</Link>
              <a className={link} style={accent} href="/finance/security">Finance</a>
            </div>
          </Section>
        </div>
      </>}
      <GhostBtn onClick={() => refetch()}>{isFetching ? tr("Vérification…", "Checking…") :
        tr("Revérifier les réglages", "Recheck settings")}</GhostBtn>
    </div>}
  </div>;
}
