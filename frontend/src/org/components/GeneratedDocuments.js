import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { toast } from "sonner";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { GhostBtn } from "./kit";
import SiteVisit from "./SiteVisit";

// Reuse the existing meeting and contract queries. PDFs and Word files are fetched
// only on demand from their protected source, never duplicated as uploaded files.
export function useGeneratedDocuments(projectId, direction) {
  const visits = useQuery({
    enabled: !!projectId, queryKey: ["meetings", projectId], retry: false,
    queryFn: async () => (await api.get("/meetings", { params: { project_id: projectId } })).data,
    select: rows => rows.filter(row => row.project_id === projectId && row.type === "visite_chantier" && row.site?.revision),
  });
  const contracts = useQuery({
    enabled: !!projectId && direction, queryKey: ["contracts", projectId], retry: false, gcTime: 0,
    queryFn: async () => (await api.get("/projects/" + projectId + "/contracts")).data,
    select: data => data.versions,
  });
  return { site: visits, contracts: direction ? contracts : undefined };
}

function FileLink({ path, filename, revision, children }) {
  const [busy, setBusy] = useState(false);
  const { lang } = useLang();
  async function download() {
    setBusy(true);
    try {
      const options = { responseType: "blob" };
      if (revision != null) options.params = { revision };
      const result = await api.get(path, options);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(result.data);
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    } catch (error) {
      if (revision != null && error.response?.status === 409) {
        toast.error(lang === "fr" ? "Visite modifiée. Rouvrez la visite et enregistrez le brouillon actualisé." :
          "Visit changed. Reopen the visit and save the updated draft.");
      } else {
        toast.error(lang === "fr" ? "Téléchargement impossible. Réessayez." : "Download failed. Please retry.");
      }
    } finally {
      setBusy(false);
    }
  }
  return <button type="button" disabled={busy} onClick={download} aria-label={filename}
    className="inline-flex items-center gap-1 px-1 py-2 text-sm disabled:opacity-60" style={{ color: "var(--org-accent)" }}>
    <Download size={16} />{children}
  </button>;
}

export function GeneratedDocuments({ projectId, folder, query }) {
  const { t, lang, label } = useLang();
  const fr = lang === "fr";
  const [opened, setOpened] = useState(null);
  if (query.isLoading) return <p role="status">{t("loading")}</p>;
  if (query.isError) return <button onClick={() => query.refetch()} className="mb-3 underline">
    {folder === "site" ? (fr ? "Recharger les PV" : "Reload site reports") : (fr ? "Recharger les contrats" : "Reload agreements")}
  </button>;
  if (!query.data?.length) return null;

  const style = { color: "var(--ink)", background: "var(--surface)", borderColor: "var(--org-border)" };
  const row = "flex flex-wrap items-center justify-between gap-2 rounded-[10px] border p-4 text-sm";
  const states = { signed: fr ? "Signé" : "Signed", legalized: fr ? "Légalisé" : "Legalized", endorsed: fr ? "Visé par l’Ordre" : "Endorsed by the Order" };
  return <div className="mb-3 space-y-3">
    {folder === "contracts" ? query.data.map(v =>
      <div className={row} key={v.version} data-testid={`file-contract-${v.version}`} style={style}>
        <div>
          <h4 className="font-semibold">{fr ? "Contrat généré" : "Generated agreement"} · V{v.version}</h4>
          <p className="mt-1 text-xs" style={{ color: "var(--ink-muted)" }}>
            {[v.created?.slice(0, 10), ...(v.events || []).map(e => states[e.state])].filter(Boolean).join(" · ")}
          </p>
        </div>
        <div className="flex gap-2">
          {["docx", "pdf"].map(fmt => <FileLink key={fmt} path={`/projects/${projectId}/contracts/${v.version}/${fmt}`}
            filename={`SMK-${projectId.slice(0, 8)}-V${v.version}.${fmt}`}>{fmt === "docx" ? "Word" : "PDF"}</FileLink>)}
        </div>
      </div>) : query.data.map(visit =>
      <div key={visit.id} className={row} style={style} data-testid={`file-visit-${visit.id}`}>
        <div className="min-w-0">
          <h4 className="break-words font-semibold">{visit.title}</h4>
          <p className="mt-1 text-xs" style={{ color: "var(--ink-muted)" }}>
            {visit.date} · {visit.site.final ? (fr ? "PV validé" : "Final minutes") : label("brouillon")} · V{visit.site.revision}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <GhostBtn testId={`read-visit-${visit.id}`} onClick={() => setOpened(visit.id)}>{fr ? "Consulter" : "View"}</GhostBtn>
          <FileLink path={`/meetings/${visit.id}/site/pdf`} revision={visit.site.revision}
            filename={`SMK-PV-${visit.id.slice(0, 8)}-v${visit.site.revision}.pdf`}>PDF · FR</FileLink>
        </div>
      </div>)}
    {opened && <SiteVisit id={opened} readOnly close={() => setOpened(null)} />}
  </div>;
}
