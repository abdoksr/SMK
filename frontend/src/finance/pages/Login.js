import { useNavigate, useLocation } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { useAuth } from "@/finance/context/AuthContext";
import SignIn from "@/shared/components/SignIn";
import { api } from "@/finance/lib/api";
import { COMPANY_NAME } from "@/finance/lib/company";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const from = useLocation().state?.from;
  return (
    <div className="flex min-h-screen">
      <div className="hidden w-1/2 flex-col justify-between bg-[#451119] p-12 text-white lg:flex"
        style={{
          backgroundImage: "linear-gradient(rgba(69,17,25,0.88), rgba(44,10,15,0.94)), url(https://images.unsplash.com/photo-1724582586458-a51791349977?crop=entropy&cs=srgb&fm=jpg&q=85&w=1200)",
          backgroundSize: "cover", backgroundPosition: "center",
        }}>
        <div className="flex items-center gap-3">
          <img src="/logo-smk.png" alt={COMPANY_NAME} className="h-11 w-auto" />
          <span className="font-heading text-2xl font-semibold tracking-wide">{COMPANY_NAME}</span>
        </div>
        <div>
          <h1 className="font-heading text-4xl font-semibold leading-tight tracking-tight">
            Pilotez la santé financière de votre studio
          </h1>
          <p className="mt-4 max-w-md text-white/70">
            Trésorerie, rentabilité, fiscalité marocaine et prévisions — tout en un seul outil de pilotage professionnel.
          </p>
        </div>
        <p className="text-sm text-white/50">Architecture · Urbanisme · Architecture d'intérieur</p>
      </div>

      <div className="flex w-full items-center justify-center bg-white p-8 lg:w-1/2">
        <div className="w-full max-w-sm">
          <a href="/" data-testid="login-back-home"
            className="mb-6 inline-flex items-center gap-1.5 text-sm text-slate-500 transition-colors hover:text-[#451119]">
            <ArrowLeft className="h-4 w-4" /> Retour à l'accueil
          </a>
          <SignIn portal="finance" api={api} login={login}
            onAuthenticated={() => navigate(/^\/(security|projets|devis|factures|paiements|depenses|rapports)(\?|$)/.test(from || "") ? from : "/", { replace: true })} />
        </div>
      </div>
    </div>
  );
}
