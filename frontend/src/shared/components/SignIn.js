import { useRef, useState } from "react";
import { failure, FactorInput, NewPassword, palette, passwordProblem, SecureInput, Submit } from "./SecurityFields";

export default function SignIn({ api, login, portal, lang = "fr", onAuthenticated }) {
  const fr = lang === "fr";
  const tr = (a, b) => fr ? a : b;
  const theme = palette(portal);
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [recovery, setRecovery] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const sending = useRef(false);
  const reset = mode === "reset";
  const verify = mode === "verify";

  function changeMode(target) {
    setOtp("");
    setRecovery("");
    setNext("");
    setRepeat("");
    setPassword("");
    setError("");
    setSuccess(false);
    setMode(target);
  }

  async function submit(event) {
    event.preventDefault();
    if (sending.current) return;
    const issue = reset && passwordProblem(next, repeat, fr);
    if (issue) return setError(issue);
    if (!email.trim() || (reset ? !recovery.trim() : !password || (verify && !otp.trim()))) {
      return setError(tr("Renseignez les champs obligatoires.", "Fill in the required fields."));
    }
    setBusy(true);
    sending.current = true;
    setError("");
    setSuccess(false);
    try {
      if (reset) {
        await api.post("/auth/reset-password", {
          email: email.trim(), recovery_code: recovery.trim(), new_password: next,
          ...(otp.trim() ? { otp: otp.trim() } : {}),
        }, { timeout: 30000 });
        changeMode("login");
        setSuccess(true);
      } else {
        const result = await login(email.trim(), password, verify ? otp.trim() : undefined);
        if (result?.mfa_required) {
          setMode("verify");
          if (verify) setError(tr("Saisissez un nouveau code.", "Enter a fresh code."));
          setOtp("");
          return;
        }
        changeMode("login");
        onAuthenticated?.();
      }
    } catch (err) {
      setOtp("");
      setError(failure(err, fr, reset
        ? tr("Réinitialisation impossible. Vérifiez l’adresse, le code de récupération et, si activée, la double authentification.",
          "Reset failed. Check your email, recovery code and, if enabled, second factor.")
        : verify ? tr("Vérifiez le code ou recommencez la connexion.", "Check the code or start signing in again.")
          : tr("Vérifiez votre adresse et votre mot de passe.", "Check your email and password.")));
    } finally {
      setBusy(false);
      sending.current = false;
    }
  }

  const org = portal === "org";
  const title = reset ? tr("Mot de passe oublié", "Forgot password")
    : verify ? tr("Vérification en deux étapes", "Two-step verification")
      : org ? tr("Bon retour", "Welcome back") : "Connexion";
  return <>
    <h1 className={org ? "text-[28px] font-semibold leading-tight" : "font-heading text-2xl font-semibold"} style={{ color: theme.text }}>{title}</h1>
    <p className="mt-1 break-words text-sm" style={{ color: theme.muted }}>
      {reset ? tr("Utilisez un code de récupération du mot de passe généré auparavant dans cet espace. Sans code, contactez la direction du studio.",
        "Use a password recovery code previously generated in this workspace. Without a code, contact your studio administrator.")
        : verify ? email : org ? tr("Accédez à votre espace de travail.", "Access your workspace.") : "Accédez à votre tableau de bord"}
    </p>
    {success && <p role="status" data-testid="reset-success" className="mt-4 text-sm" style={{ color: theme.text }}>
      {tr("Mot de passe modifié. Reconnectez-vous et créez de nouveaux codes de récupération.",
        "Password updated. Sign in and generate new recovery codes.")}
    </p>}
    <form className="mt-6" onSubmit={submit} onChange={() => setError("")}>
      <fieldset disabled={busy} className="min-w-0 space-y-4">
        {!verify && <SecureInput label="Email" type="email" testId="login-email" theme={theme} value={email}
          onChange={setEmail} autoComplete="username" placeholder="admin@smk.ma" />}
        {reset ? <>
          <SecureInput label={tr("Code de récupération du mot de passe", "Password recovery code")} testId="reset-code"
            theme={theme} value={recovery} onChange={setRecovery} />
          <NewPassword {...{ theme, fr, next, repeat, setNext, setRepeat }} />
        </> : !verify && <SecureInput label={tr("Mot de passe", "Password")} testId="login-password"
          value={password} onChange={setPassword} theme={theme} autoComplete="current-password" placeholder="••••••••" />}
        {(reset || verify) && <FactorInput fr={fr} theme={theme} testId="login-otp" value={otp} onChange={setOtp} optional={reset} autoFocus={verify} />}
        {error && <p data-testid="login-error" role="alert" className="text-sm" style={{ color: theme.danger }}>{error}</p>}
        <Submit testId={reset ? "reset-submit" : "login-submit"} busy={busy} theme={theme} full>
          {reset ? tr("Réinitialiser le mot de passe", "Reset password") : verify ? tr("Vérifier", "Verify") : tr("Se connecter", "Sign in")}
        </Submit>
        <button type="button" className="text-sm underline underline-offset-4" style={{ color: theme.muted }}
          data-testid={mode === "login" ? "login-forgot" : "login-cancel"} onClick={() => changeMode(mode === "login" ? "reset" : "login")}>
          {mode === "login" ? tr("Mot de passe oublié ?", "Forgot password?") : tr("Retour à la connexion", "Back to sign in")}
        </button>
      </fieldset>
    </form>
  </>;
}
