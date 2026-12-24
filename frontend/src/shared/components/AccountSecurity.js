import { useEffect, useRef, useState } from "react";
import { KeyRound, Laptop, LockKeyhole, ShieldCheck, Smartphone } from "lucide-react";
import { FactorInput, NewPassword, SecureInput, Submit, failure, palette, passwordProblem } from "./SecurityFields";

const base = "/auth/security";
const paths = {
  setup: "/mfa/setup", confirm: "/mfa/confirm", disable: "/mfa/disable", backup: "/mfa/codes",
  recovery: "/recovery-codes", password: "/password", revoke: "/revoke",
};

function Action({ theme, onClick, kind, children }) {
  return <button type="button" data-testid={"security-" + kind} onClick={onClick}
    className="rounded-lg border px-3 py-2 text-sm font-medium hover:shadow-sm"
    style={{ color: kind === "disable" ? theme.danger : theme.text, borderColor: theme.border }}>{children}</button>;
}

export default function AccountSecurity({ api, portal, lang = "fr", email }) {
  const fr = lang === "fr";
  const tr = (a, b) => fr ? a : b;
  const theme = palette(portal);
  const [status, setStatus] = useState(null);
  const [reload, setReload] = useState(0);
  const [active, setActive] = useState("");
  const [notice, setNotice] = useState("");
  const [failed, setFailed] = useState(false);
  const surface = { color: theme.text, borderColor: theme.border, backgroundColor: theme.surface };
  const muted = { color: theme.muted };
  useEffect(() => {
    const ctrl = new AbortController();
    setFailed(false);
    setStatus(null);
    api.get(base, { signal: ctrl.signal, timeout: 20000 }).then(({ data }) => {
      if (ctrl.signal.aborted) return;
      if (typeof data?.mfa_enabled !== "boolean") setFailed(true);
      else setStatus(data);
    }).catch(() => { if (!ctrl.signal.aborted) setFailed(true); });
    return () => ctrl.abort();
  }, [api, reload]);

  const names = {
    setup: tr("Activer la double authentification", "Enable two-factor authentication"),
    confirm: tr("Confirmer l’activation", "Confirm setup"),
    disable: tr("Désactiver la double authentification", "Disable two-factor authentication"),
    backup: tr("Renouveler les codes de secours", "Replace backup codes"),
    recovery: tr("Générer des codes de récupération", "Generate recovery codes"),
    password: tr("Changer le mot de passe", "Change password"),
    revoke: tr("Fermer les autres sessions", "Sign out other sessions"),
  };

  function finish(message) {
    setNotice(message || "");
    setActive("");
    setReload(n => n + 1);
  }

  function button(kind) {
    return <Action kind={kind} theme={theme} onClick={() => { setNotice(""); setActive(kind); }}>{names[kind]}</Action>;
  }

  const cards = status ? [
    {
      Icon: Smartphone,
      title: tr("Double authentification", "Two-factor authentication"),
      text: status.mfa_enabled
        ? tr("Activée. Codes de secours 2FA restants", "Enabled. Remaining 2FA backup codes") + " · " + status.backup_codes_remaining
        : !status.mfa_available ? tr("L’activation nécessite la configuration du serveur.", "The server needs to be configured first.")
          : tr("Ajoutez un code de votre application d’authentification à chaque connexion.", "Require a code from your authenticator app at sign-in."),
      actions: status.mfa_enabled ? <>{button("backup")}{button("disable")}</> : status.mfa_available && button("setup"),
    },
    {
      Icon: KeyRound,
      title: tr("Récupération du mot de passe", "Password recovery"),
      text: tr("En cas d’oubli, utilisez un code conservé hors ligne. Codes restants", "If you forget your password, use a code kept offline. Remaining codes") +
        " · " + status.recovery_codes_remaining,
      actions: button("recovery"),
    },
    {
      Icon: LockKeyhole, title: tr("Mot de passe", "Password"),
      text: tr("Utilisez un mot de passe propre à cet espace.", "Use a unique password for this workspace."), actions: button("password"),
    },
    {
      Icon: Laptop, title: tr("Sessions ouvertes", "Active sessions"),
      text: tr("Restez connecté uniquement dans cet onglet pour cet espace.", "Stay signed in to this workspace only in this tab."),
      actions: button("revoke"),
    },
  ] : [];

  return <div className="mx-auto max-w-3xl space-y-5" style={{ color: theme.text }} data-testid="security-page">
    <header>
      <h1 className="text-3xl font-semibold tracking-tight">{tr("Sécurité du compte", "Account security")}</h1>
      <p className="mt-1 break-all text-sm" style={muted}>{portal === "org" ? tr("Organisation", "Organization") : "Finance"} · {email}</p>
      <p className="mt-1 text-sm" style={muted}>
        {tr("Ces réglages concernent uniquement ce compte dans cet espace.", "These settings apply only to this account in this workspace.")}
      </p>
    </header>
    {notice && <p role="status" data-testid="security-notice" className="text-sm font-medium">{notice}</p>}
    {failed ? <p role="alert" className="space-x-2">
      <span>{tr("Paramètres indisponibles.", "Settings unavailable.")}</span>
      <Action theme={theme} kind="retry" onClick={() => finish()}>{tr("Réessayer", "Retry")}</Action>
    </p> : !status ? <p role="status">{tr("Chargement…", "Loading…")}</p>
      : active ? <SecurityAction key={active} {...{ api, tr, theme, surface, muted, fr, names, finish, status }}
        kind={active} workspace={portal === "org" ? "SMK Organisation" : "SMK Finance"} />
        : <div className="space-y-3" data-testid="security-settings">
          {cards.map(({ Icon, title, text, actions }) => <section key={title} className="flex min-w-0 gap-4 rounded-[10px] border p-4 shadow-sm sm:p-5" style={surface}>
            <Icon size={20} className="mt-0.5 shrink-0" style={{ color: theme.accent }} />
            <div className="min-w-0">
              <h2 className="font-semibold">{title}</h2>
              <p className="mt-1 text-sm" style={muted}>{text}</p>
              {actions && <div className="mt-3 flex flex-wrap gap-2">{actions}</div>}
            </div>
          </section>)}
        </div>}
  </div>;
}

// Short-lived form state only. Setup keys and one-time codes never enter a query
// cache, router state, logs, external QR service or browser storage.
function SecurityAction({ api, kind, tr, theme, surface, muted, names, finish, fr, status, workspace }) {
  const [current, setCurrent] = useState("");
  const [otp, setOtp] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [setup, setSetup] = useState(null);
  const [codes, setCodes] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const running = useRef(null);
  const action = setup ? "confirm" : kind;
  const recovery = kind === "recovery";
  const advice = {
    setup: tr("Préparez une application d’authentification compatible TOTP.", "Have a TOTP authenticator app ready."),
    disable: tr("Cette action supprimera le second facteur et ses codes de secours.", "This removes the second factor and its backup codes."),
    backup: tr("Les anciens codes de secours 2FA seront invalidés.", "Previous 2FA backup codes will stop working."),
    recovery: tr("Les anciens codes de récupération du mot de passe seront invalidés. La double authentification reste indépendante.",
      "Previous password recovery codes will stop working. Two-factor authentication is separate."),
    password: tr("Le changement invalide tous les codes de récupération du mot de passe. Créez-en de nouveaux ensuite.",
      "Changing your password invalidates all password recovery codes. Generate new ones afterwards."),
    revoke: tr("Les autres appareils devront se reconnecter.", "Other devices will need to sign in again."),
  };
  const messages = {
    disable: tr("Double authentification désactivée.", "Two-factor authentication disabled."),
    password: tr("Mot de passe modifié. Pensez à générer de nouveaux codes de récupération.",
      "Password changed. Remember to generate new password recovery codes."),
    revoke: tr("Autres sessions fermées.", "Other sessions signed out."),
  };
  function clearFields() {
    setCurrent(""); setOtp(""); setNext(""); setRepeat(""); setSetup(null);
  }
  useEffect(() => {
    function clearPage() {
      running.current?.abort();
      setBusy(false);
      clearFields();
      setCodes(null);
    }
    window.addEventListener("pagehide", clearPage);
    return () => {
      window.removeEventListener("pagehide", clearPage);
      running.current?.abort();
    };
  }, []);
  useEffect(() => {
    if (!setup) return;
    const timeout = setTimeout(() => {
      if (running.current) return;
      clearFields();
      setError(fr ? "Clé expirée. Recommencez l’activation." : "Key expired. Start setup again.");
    }, setup.expires * 1000);
    return () => clearTimeout(timeout);
  }, [setup, fr]);

  async function submit(event) {
    event.preventDefault();
    if (running.current) return;
    const issue = kind === "password" && passwordProblem(next, repeat, fr);
    if (issue) return setError(issue);
    if (!current || ((setup || status.mfa_enabled) && !otp.trim())) {
      return setError(tr("Renseignez les champs obligatoires.", "Fill in the required fields."));
    }
    if (setup && !/^[0-9]{6}$/.test(otp.trim())) {
      return setError(tr("Saisissez les six chiffres de l’application.", "Enter the six digits from the app."));
    }
    if (kind === "password" && next === current) {
      return setError(tr("Choisissez un mot de passe différent.", "Choose a different password."));
    }
    const ctrl = new AbortController();
    running.current = ctrl;
    setBusy(true);
    setError("");
    const payload = { current_password: current };
    if (otp.trim()) payload.otp = otp.trim();
    if (kind === "password") payload.new_password = next;
    try {
      const { data } = await api.post(base + paths[action], payload, { timeout: 30000, signal: ctrl.signal });
      if (ctrl.signal.aborted) return;
      if (action === "setup") {
        if (!data?.secret || !Number.isFinite(data.expires_in)) throw new Error("Setup");
        setSetup({ secret: data.secret, expires: data.expires_in });
        return;
      }
      clearFields();
      if (["recovery", "backup", "confirm"].includes(action)) {
        const result = recovery ? data.recovery_codes : data.backup_codes;
        if (!Array.isArray(result) || !result.length) throw new Error("Codes");
        setCodes(result);
      } else finish(messages[action]);
    } catch (err) {
      if (ctrl.signal.aborted) return;
      setOtp("");
      setError(failure(err, fr, tr("Vérifiez le mot de passe et, si nécessaire, utilisez un nouveau code.",
        "Check your password and, if required, use a fresh code.")));
    } finally {
      running.current = null;
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }

  if (codes) return <section style={surface} className="space-y-4 rounded-[10px] border p-5 shadow-sm" data-testid="security-codes">
    <ShieldCheck size={24} style={{ color: theme.accent }} />
    <h2 className="text-xl font-semibold">
      {recovery ? tr("Codes de récupération du mot de passe", "Password recovery codes")
        : tr("Codes de secours 2FA", "2FA backup codes")}
    </h2>
    <p className="text-sm">{recovery
      ? tr("En cas de mot de passe oublié, un code permet de le réinitialiser. Si la double authentification est activée, il faudra également fournir le second facteur.",
        "Use one of these codes to reset a forgotten password. If two-factor authentication is enabled, you also need the second factor.")
      : tr("Double authentification active. Si votre téléphone est indisponible, un de ces codes remplace le code de l’application.",
        "Two-factor authentication is on. If your phone is unavailable, use one of these codes instead of an app code.")}</p>
    <p className="text-sm" style={muted}>{tr("Codes à usage unique, affichés une seule fois. Notez-les et conservez-les hors ligne en lieu sûr.",
      "These single-use codes are shown only once. Write them down and store them securely offline.")}</p>
    <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">{codes.map((code, index) =>
      <li key={index}><code className="block break-all rounded-md border p-2 text-center text-sm" style={{ borderColor: theme.border }}
        data-testid={recovery ? "security-recovery-code" : "security-backup-code"}>{code}</code></li>)}</ul>
    <Action kind="codes-done" theme={theme} onClick={() => finish()}>{tr("J’ai conservé mes codes", "I saved my codes")}</Action>
  </section>;

  return <section className="rounded-[10px] border p-5 shadow-sm" style={surface}>
    <h2 className="text-lg font-semibold">{names[action]}</h2>
    {setup ? <div className="mt-3 space-y-3 text-sm">
      <p>{tr("Dans votre application d’authentification, ajoutez une clé manuellement. Choisissez un code basé sur le temps (TOTP), 6 chiffres, 30 secondes.",
        "In your authenticator app, enter a setup key manually. Choose a time-based code (TOTP), 6 digits, 30 seconds.")}</p>
      <p>{workspace} · {tr("Clé privée", "Private key")}</p>
      <code className="block select-all break-all rounded-lg border p-3" style={{ borderColor: theme.border }} data-testid="security-secret">{setup.secret}</code>
      <p style={muted}>{tr("Gardez cette clé confidentielle. Durée de validité", "Keep this key private. Setup window")} · {Math.ceil(setup.expires / 60)} min</p>
    </div> : <p className="mt-2 text-sm" style={muted}>{advice[kind]}</p>}
    <form onSubmit={submit} className="mt-5" onChange={() => setError("")}>
      <fieldset className="min-w-0 space-y-4" disabled={busy}>
        {!setup && <SecureInput label={tr("Mot de passe actuel", "Current password")} theme={theme}
          value={current} onChange={setCurrent} autoComplete="current-password" testId="security-current" autoFocus />}
        {kind === "password" && <NewPassword {...{ theme, fr, next, repeat, setNext, setRepeat }} />}
        {(setup || status.mfa_enabled) && <FactorInput fr={fr} theme={theme} testId="security-otp"
          setup={!!setup} value={otp} onChange={setOtp} autoFocus={!!setup} />}
        <p className="text-xs" style={muted}>
          {tr("Une fois confirmée, cette action ferme les autres sessions de cet espace.",
            "Once confirmed, this action signs out other sessions in this workspace.")}
        </p>
        {error && <p className="text-sm" role="alert" style={{ color: theme.danger }}>{error}</p>}
        <div className="flex flex-wrap gap-2">
          <Submit testId="security-submit" busy={busy} theme={theme}>{names[action]}</Submit>
          <Action kind="cancel" theme={theme} onClick={() => finish()}>{tr("Annuler", "Cancel")}</Action>
        </div>
      </fieldset>
    </form>
  </section>;
}
