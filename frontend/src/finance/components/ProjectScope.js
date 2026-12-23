import { useSearchParams, Link, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/finance/context/AuthContext";
import { api } from "@/finance/lib/api";

const destinations = [
  ["/devis", "Devis"], ["/factures", "Factures"], ["/paiements", "Paiements"],
  ["/depenses", "Dépenses"], ["/rapports", "Bilan"],
];

export function useProjectScope() {
  const [params, setParams] = useSearchParams();
  const project = params.get("project") || "";
  const { data: projects = [], isError, isPending, refetch } = useQuery({
    queryKey: ["/projects"], queryFn: async () => (await api.get("/projects")).data,
  });
  const current = projects.find(p => p.id === project);
  const needsProject = project && project !== "unassigned";
  const select = id => {
    const next = new URLSearchParams(params);
    if (id) next.set("project", id);
    else next.delete("project");
    next.delete("invoice");
    setParams(next);
  };
  return {
    project, current, projects, select, isError, isPending, refetch,
    unavailable: !!needsProject && !current,
    matches: row => !project || (project === "unassigned" ? !row.project_id : row.project_id === project),
  };
}

export function ProjectScope({ scope }) {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const { project, projects, select, isError, isPending, refetch, unavailable } = scope;
  return (
    <div className="flex flex-wrap items-end gap-x-5 gap-y-2">
      <label className="flex w-full flex-col gap-1 text-xs font-medium text-slate-600 sm:w-64">
        Projet
        <select className="h-10 rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
          data-testid="finance-project-filter" value={project} onChange={e => select(e.target.value)}>
          <option value="">Tout le cabinet</option>
          <option value="unassigned">Sans projet</option>
          {unavailable && <option value={project}>{isPending ? "Chargement…" : "Projet indisponible"}</option>}
          {projects.map(p => <option key={p.id} value={p.id}>{p.nom}{p.client_nom && p.client_nom !== "—" ? " · " + p.client_nom : ""}</option>)}
        </select>
      </label>
      {isError && <button onClick={() => refetch()} className="text-sm text-red-700 underline">Recharger les projets</button>}
      {unavailable && !isPending && !isError && <span role="alert" className="text-sm text-red-700">Vérifiez le projet sélectionné.</span>}
      {scope.current?.org_project_key && !scope.current.client_id && user?.role === "admin" &&
        <div className="w-full text-sm text-amber-800">
          {pathname === "/projets" ? "Utilisez le crayon du projet pour choisir ou créer le client de facturation." :
            <Link className="underline underline-offset-4" data-testid="billing-client"
              to={"/projets?project=" + encodeURIComponent(project)}>Rattacher le client de facturation à ce projet</Link>}
        </div>}
      {project && !unavailable && <nav aria-label="Suivi financier du projet" className="flex flex-wrap gap-x-4 gap-y-1 py-2 text-sm text-[#451119]">
        {destinations.filter(([path]) => path !== pathname).map(([path, label]) =>
          <Link key={path} className="underline underline-offset-4" to={path + "?project=" + encodeURIComponent(project)}>{label}</Link>)}
      </nav>}
    </div>
  );
}
