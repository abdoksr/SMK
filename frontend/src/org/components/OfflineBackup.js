import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FactorInput, SecureInput, Submit, failure, palette } from "@/shared/components/SecurityFields";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";

const accent = { color: "var(--org-accent)" };
const muted = { color: "var(--ink-muted)" };
const theme = palette("org");

export default function OfflineBackup() {
  const fr = useLang().lang === "fr";
  const [open, toggle] = useState(false);
  return <div className="min-w-0">
    <button type="button" className="py-1 font-medium underline underline-offset-2" style={accent}
      data-testid="offline-open" aria-expanded={open} onClick={() => toggle(!open)}>
      {open ? (fr ? "Fermer les copies chiffrées" : "Close encrypted copies") :
        (fr ? "Conserver une copie hors site" : "Keep an off-site copy")}
    </button>
    {open && <ArchiveList fr={fr} />}
  </div>;
}

function ArchiveList({ fr }) {
  const tr = (a, b) => fr ? a : b;
  const [selection, select] = useState("");
  const { data, error, refetch } = useQuery({
    queryKey: ["verified-archives"], retry: false, gcTime: 0, refetchOnWindowFocus: false,
    queryFn: async ({ signal }) => (await api.get("/studio/archives", { signal, timeout: 20000 })).data,
  });
  if (error) return <button type="button" className="underline" onClick={() => refetch()}>
    {tr("Recharger la liste", "Reload list")}</button>;
  if (!data) return <p role="status">{tr("Chargement…", "Loading…")}</p>;
  const { items, offsite } = data;
  const item = items.find(row => row.day === selection) || items[0];
  return <div className="mt-2 min-w-0 space-y-3 rounded-lg border p-3" data-testid="offline-list" style={{ borderColor: theme.border }}>
    <p>{tr("Copie Drive", "Drive copy")} · {offsite.enabled ? tr("Option active", "Option enabled") :
      tr("Désactivée", "Disabled")}</p>
    <p className="text-xs" style={muted}>{offsite.last ? tr("Dernière copie vérifiée", "Last verified copy") + " · " +
      new Date(offsite.last).toLocaleString(fr ? "fr-MA" : "en-GB", { timeZone: "Africa/Casablanca" }) :
      tr("Aucune copie Drive vérifiée.", "No verified Drive copy.")}</p>
    {!item ? <p>{tr("Aucune archive vérifiée disponible.", "No verified archive available.")}</p> : <>
      <label className="block">{tr("Sauvegarde vérifiée", "Verified backup")}
        <select className="mt-1 block w-full min-w-0 rounded-lg border p-2" data-testid="offline-choice"
          style={{ backgroundColor: theme.surface, borderColor: theme.border }} value={item.day}
          onChange={event => select(event.target.value)}>
          {items.map(row => <option key={row.day} value={row.day}>
            {row.day} · {Math.ceil(row.bytes / 1024)} {tr("Kio", "KiB")}
          </option>)}
        </select>
      </label>
      <p style={muted} className="text-xs">{tr(
        "Le fichier chiffré couvre les deux espaces. Conservez-le sur un support privé distinct du serveur. La clé de restauration doit être conservée séparément.",
        "The encrypted file covers both workspaces. Keep it on private storage separate from the server. Store the recovery key separately.")}</p>
      {sessionStorage.getItem("smk_finance_token") ?
        <ExportForm key={item.day} item={item} fr={fr} /> :
        <p>{tr("Connectez-vous à Finance comme administrateur dans cet onglet, puis revenez ici.", "Sign in to Finance as administrator in this tab and return here.")}{" "}
          <a href="/finance" className="underline" style={accent}>Finance</a></p>}
    </>}
  </div>;
}

function ExportForm({ item, fr }) {
  const tr = (a, b) => fr ? a : b;
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [confirmed, confirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const [done, downloaded] = useState(false);
  const active = useRef(null);
  useEffect(() => () => active.current?.abort(), []);

  async function submit(event) {
    event.preventDefault();
    if (!confirmed || !password || active.current) return;
    const ctrl = new AbortController();
    active.current = ctrl;
    setBusy(true);
    fail("");
    downloaded(false);
    const payload = { confirmed, current_password: password, otp: otp.trim() || null,
      finance_token: sessionStorage.getItem("smk_finance_token") || "" };
    setPassword("");
    setOtp("");
    confirm(false);
    try {
      const { data } = await api.post("/studio/archives/" + item.day, payload,
        { responseType: "blob", signal: ctrl.signal, timeout: 120000 });
      if (ctrl.signal.aborted) return;
      if (data.size !== item.bytes || data.type !== "application/octet-stream") throw new Error();
      const href = URL.createObjectURL(data);
      const a = document.createElement("a");
      a.href = href;
      a.download = "SMK-" + item.day + ".smkbackup";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(href), 30000);
      downloaded(true);
    } catch (err) {
      if (!ctrl.signal.aborted) fail(failure(err, fr, tr(
        "Vérifiez la session administrateur Finance, le mot de passe Organisation et le nouveau code 2FA.",
        "Check your Finance administrator session, Organisation password and fresh two-factor code.")));
    } finally {
      active.current = null;
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }
  return <form onSubmit={submit}>
    <fieldset disabled={busy} className="min-w-0 space-y-3">
      <SecureInput theme={theme} label={tr("Mot de passe Organisation", "Organisation password")}
        testId="offline-password" value={password} onChange={setPassword} autoComplete="current-password" />
      <FactorInput theme={theme} fr={fr} optional value={otp} onChange={setOtp} testId="offline-otp" />
      <label className="flex items-start gap-2">
        <input className="mt-1" type="checkbox" required checked={confirmed} data-testid="offline-confirm"
          onChange={event => confirm(event.target.checked)} />
        {tr("Je confirme le téléchargement de la copie des deux espaces.", "I confirm downloading the copy of both workspaces.")}
      </label>
      <Submit theme={theme} busy={busy} testId="offline-export">
        {tr("Télécharger la copie chiffrée", "Download encrypted copy")}
      </Submit>
    </fieldset>
    {error && <p role="alert" style={{ color: theme.danger }}>{error} <a className="underline" href="/finance">Finance</a></p>}
    {done && <p role="status">{tr("Téléchargement lancé. Vérifiez votre support.", "Download started. Check your storage.")}</p>}
  </form>;
}
