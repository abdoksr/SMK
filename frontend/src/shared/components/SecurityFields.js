import { Loader2 } from "lucide-react";

export function palette(portal) {
  return portal === "finance" ? {
    text: "#451119", muted: "#475569", border: "#E2E8F0", surface: "white", accent: "#A57945", danger: "#B91C1C",
  } : {
    text: "var(--ink)", muted: "var(--ink-muted)", border: "var(--org-border)", surface: "var(--surface)",
    accent: "var(--org-accent)", danger: "var(--danger)",
  };
}

export function SecureInput({ label, testId, theme, type = "password", value, onChange,
  autoComplete = "off", required = true, ...props }) {
  return <label className="block min-w-0">
    <span className="mb-1.5 block text-sm font-medium" style={{ color: theme.muted }}>{label}</span>
    <input data-testid={testId} type={type} required={required} autoComplete={autoComplete}
      value={value} onChange={event => onChange(event.target.value)}
      autoCapitalize="none" spellCheck={false} autoCorrect="off"
      className="w-full min-w-0 rounded-[8px] border px-3.5 py-2.5 text-sm transition-colors"
      style={{ backgroundColor: theme.surface, borderColor: theme.border, color: theme.text }} {...props} />
  </label>;
}

export function FactorInput({ theme, fr, optional = false, setup = false, ...props }) {
  const label = setup ? (fr ? "Code à 6 chiffres" : "6-digit code")
    : optional ? (fr ? "Code 2FA si activée" : "2FA code if enabled")
      : (fr ? "Code de vérification" : "Verification code");
  return <div>
    <SecureInput autoComplete="one-time-code" theme={theme} label={label} required={!optional}
      inputMode={setup ? "numeric" : "text"} maxLength={setup ? 6 : 128}
      pattern={setup ? "[0-9]{6}" : undefined} {...props} />
    {!setup && <p className="mt-1.5 text-xs" style={{ color: theme.muted }}>
      {fr ? "Utilisez un nouveau code de l’application d’authentification ou un code de secours 2FA à usage unique."
        : "Use a fresh code from your authenticator app or a single-use 2FA backup code."}
    </p>}
  </div>;
}

export function passwordProblem(next, repeat, fr) {
  if (next !== repeat) return fr ? "Les deux mots de passe ne correspondent pas." : "Passwords do not match.";
  const bytes = new Blob([next]).size;
  if (!next.trim() || bytes < 12 || bytes > 72) return fr ? "Le mot de passe doit contenir entre 12 et 72 octets UTF-8."
    : "Use a password between 12 and 72 UTF-8 bytes.";
  return "";
}

export function NewPassword({ theme, fr, next, repeat, setNext, setRepeat }) {
  return <>
    <div>
      <SecureInput theme={theme} label={fr ? "Nouveau mot de passe" : "New password"}
        autoComplete="new-password" testId="security-new" value={next} onChange={setNext} />
      <p className="mt-1.5 text-xs" style={{ color: theme.muted }}>
        {fr ? "12 à 72 octets. Un caractère accentué peut compter pour plusieurs octets."
          : "12–72 bytes. Accented characters can take several bytes."}
      </p>
    </div>
    <SecureInput theme={theme} label={fr ? "Confirmer le mot de passe" : "Confirm password"}
      autoComplete="new-password" testId="security-repeat" value={repeat} onChange={setRepeat} />
  </>;
}

// Never display server payloads or validation errors that may include submitted values.
export function failure(error, fr, fallback) {
  const status = error?.response?.status;
  if (!status) return fr ? "Connexion interrompue. Vérifiez votre connexion avant de réessayer."
    : "Connection interrupted. Check your connection before retrying.";
  if (status === 429) return fr ? "Trop de tentatives. Réessayez dans quelques minutes."
    : "Too many attempts. Try again in a few minutes.";
  if (status >= 500) return fr ? "Service temporairement indisponible." : "Service temporarily unavailable.";
  return fallback;
}

export function Submit({ busy, theme, children, testId, full = false }) {
  return <button type="submit" data-testid={testId} disabled={busy}
    className={"inline-flex items-center justify-center gap-2 rounded-[8px] px-4 py-2.5 text-sm font-medium text-white disabled:opacity-60 " + (full ? "w-full" : "")}
    style={{ backgroundColor: theme.accent }}>
    {busy && <Loader2 className="h-4 w-4 animate-spin" />}{children}
  </button>;
}
