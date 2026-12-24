import { useEffect, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import DrivePlan from "./DrivePlan";
import { useLang } from "@/org/context/LangContext";
import api from "@/org/lib/api";

export default function DriveFolder({ id }) {
  const { lang } = useLang();
  const tr = (fr, en) => lang === "fr" ? fr : en;
  const [params, setParams] = useSearchParams();
  const [result, setResult] = useState(params.get("drive"));
  const path = `/projects/${id}/drive`;
  const { data, refetch, isError } = useQuery({
    queryKey: ["drive", id],
    queryFn: async () => (await api.get(path)).data,
    retry: 1,
  });
  const state = data?.state;
  useEffect(() => {
    if (params.has("drive")) {
      const next = new URLSearchParams(params);
      next.delete("drive");
      setParams(next, { replace: true });
    }
  }, [params, setParams]);
  useEffect(() => {
    if (state !== "running" || isError) return;
    const timer = setInterval(() => refetch(), 3000);
    return () => clearInterval(timer);
  }, [state, refetch, isError]);

  const action = useMutation({
    mutationFn: async (connect) => (await api.post(connect ? path + "/connect" : path)).data,
    onSuccess: (response) => {
      if (response.url && new URL(response.url).origin === "https://accounts.google.com") {
        window.location.assign(response.url);
      } else {
        setResult(null);
        refetch();
      }
    },
  });
  const connect = state === "connect" || (state === "reconnect" && result !== "connected");
  const style = "font-medium underline underline-offset-2 disabled:opacity-50";
  return (
    <>
    <div className="sm:col-span-2 flex flex-wrap items-center gap-2 text-sm" data-testid="drive-folder" aria-live="polite">
      <strong>Google Drive</strong>
      {isError ? <button className={style} onClick={() => refetch()}>{tr("Actualiser", "Refresh")}</button>
        : !state || state === "running" ? <span>{!state ? "…" : tr("Création des dossiers…", "Creating folders…")}</span>
        : state === "disabled" ? <span>{tr("Non configuré pour ce compte", "Not configured for this account")}</span>
        : state === "ready" ? <a className={style} href={data.url} target="_blank" rel="noopener noreferrer">{tr("Ouvrir le dossier du projet", "Open project folder")}</a>
        : <button className={style} disabled={action.isPending} onClick={() => action.mutate(connect)}>
          {connect ? tr("Connecter Google Drive", "Connect Google Drive")
            : state === "idle" ? tr("Créer les dossiers du projet", "Create project folders")
            : tr("Réessayer", "Retry")}
        </button>}
      {state === "retry" && <span>{tr("Création interrompue. Vérifiez l’accès et le partage.", "Creation interrupted. Check access and sharing.")}</span>}
      {result === "account" && <span>{tr("Utilisez le compte Google du cabinet.", "Use the studio Google account.")}</span>}
      {(result === "error" || action.isError) && <span>{tr("Connexion impossible. Réessayez.", "Connection failed. Try again.")}</span>}
    </div>
    <DrivePlan id={id} />
    </>
  );
}
