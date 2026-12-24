import { useAuth } from "@/org/context/AuthContext";
import { useLang } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import SignIn from "@/shared/components/SignIn";
import { ArrowLeft } from "lucide-react";

export default function Login() {
  const { login } = useAuth();
  const { t, lang, toggleLang } = useLang();
  return (
    <div className="flex min-h-screen" style={{ backgroundColor: "var(--bg)" }}>
      <div className="hidden w-1/2 bg-cover bg-center lg:block"
        style={{ backgroundImage: "url('https://images.unsplash.com/photo-1549140600-78c9b8275e9d?crop=entropy&cs=srgb&fm=jpg&q=85&w=1200')" }}>
        <div className="flex h-full w-full flex-col justify-end p-12" style={{ background: "linear-gradient(to top, rgba(22,22,26,0.75), rgba(22,22,26,0.1))" }}>
          <h2 className="text-3xl font-semibold text-white">{t("app_name")}</h2>
          <p className="mt-2 max-w-sm text-sm text-white/80">{t("tagline")}</p>
        </div>
      </div>

      <div className="flex w-full items-center justify-center px-6 lg:w-1/2">
        <div className="w-full max-w-sm">
          <a href="/" data-testid="login-back-home"
            className="mb-6 inline-flex items-center gap-1.5 text-sm transition-colors"
            style={{ color: "var(--ink-muted)" }}>
            <ArrowLeft className="h-4 w-4" /> {lang === "fr" ? "Retour à l'accueil" : "Back to home"}
          </a>
          <div className="mb-8 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-[8px] text-sm font-bold text-white" style={{ backgroundColor: "var(--org-accent)" }}>SMK</div>
              <span className="text-lg font-semibold" style={{ color: "var(--ink)" }}>{t("app_name")}</span>
            </div>
            <button data-testid="login-lang-toggle" onClick={toggleLang}
              className="rounded-[8px] border px-2.5 py-1 text-xs font-medium" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
              {lang.toUpperCase()}
            </button>
          </div>

          <SignIn portal="org" api={api} login={login} lang={lang} />
        </div>
      </div>
    </div>
  );
}
