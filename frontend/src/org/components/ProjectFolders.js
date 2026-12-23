import { Folder, ChevronRight, ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import DriveUpload from "./DriveUpload";
import { FOLDERS } from "@/org/lib/documentFolders";
import { useLang } from "@/org/context/LangContext";

export function ProjectFolders({ projectId, records, selected, onSelect, direction, generated }) {
  const { t, lang } = useLang();
  const fr = lang === "fr";
  const title = fr ? "Dossiers du projet" : "Project folders";
  const active = FOLDERS.find(f => f.id === selected);
  const counts = new Map();
  for (const doc of records) counts.set(doc.folder, (counts.get(doc.folder) || 0) + 1);
  function count(id) {
    const query = generated[id];
    if (query?.isLoading) return "…";
    if (query?.isError) return "—";
    return (counts.get(id) || 0) + (query?.data?.length || 0);
  }

  return (
    <section className="mb-5" aria-label={title} style={{ color: "var(--ink)" }}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3 text-sm">
        {active ? <div className="inline-flex flex-wrap items-center gap-1.5">
          <button className="underline" data-testid="folder-root" onClick={() => onSelect("")}>{title}</button>
          <ChevronRight size={15} /><h3 className="font-semibold">{active[lang]}</h3>
        </div> : <h3 className="font-semibold">{title}</h3>}
        <nav className="flex flex-wrap gap-x-4 gap-y-2">
          {direction && projectId && <DriveUpload key={projectId} projectId={projectId}
            defaultFolder={selected} onUploaded={onSelect} />}
          {direction && selected === "contracts" && <Shortcut tab="contracts">{fr ? "Ouvrir le générateur" : "Open generator"}</Shortcut>}
          {selected === "site" && <Shortcut tab="visits">{fr ? "Visites et PV" : t("visits")}</Shortcut>}
        </nav>
      </div>
      {!active && <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {FOLDERS.filter(f => f.id !== "other" || counts.has(f.id)).map(f =>
          <button key={f.id} onClick={() => onSelect(f.id)} data-testid={`folder-${f.id}`}
            className="flex items-start gap-3 rounded-[10px] border p-4 text-left transition-shadow hover:shadow-md"
            style={{ background: "var(--surface)", borderColor: "var(--org-border)" }}>
            <Folder size={20} strokeWidth={1.6} className="mt-0.5 shrink-0" style={{ color: "var(--org-accent)" }} />
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-medium">{f[lang]}</span>
              <span className="mt-1 block text-xs" style={{ color: "var(--ink-muted)" }}>{f.hint[lang]}{f.id === "aps" && " · Archicad PLN"}</span>
            </span>
            <span className="tabular-nums text-xs" style={{ color: "var(--ink-muted)" }}
              data-testid={`count-${f.id}`} title={t("documents")}>{count(f.id)}</span>
          </button>)}
      </div>}
    </section>
  );
}

function Shortcut({ tab, children }) {
  return <Link to={`?tab=${tab}`} className="inline-flex items-center gap-1 text-xs font-medium underline">
    {children}<ArrowUpRight size={13} />
  </Link>;
}
