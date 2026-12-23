import { projectCategories } from "@/org/lib/projectCategories";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useLang } from "@/org/context/LangContext";
import { Modal, Field, SelectField, GhostBtn, PrimaryBtn } from "@/org/components/kit";
import { useTeamMembers } from "./TeamMembers";
import api from "@/org/lib/api";

const fields = [
  ["name", "Nom du projet", "Project name"],
  ["reference", "Référence", "Reference"],
  ["mission_lead", "Chargé de mission", "Project lead"],
  ["next_step_text", "Prochaine étape", "Next step"],
  ["start_date", "Date de début", "Start date", "date"],
  ["target_date", "Livraison prévue", "Delivery date", "date"],
  ["client_name", "Nom du client", "Client name"],
  ["client_address", "Adresse du client", "Client address"],
  ["address", "Adresse du terrain", "Site address"],
  ["city", "Ville", "City"],
  ["land_title", "Titre foncier", "Land title"],
  ["land_area", "Terrain (m²)", "Land area (m²)"],
  ["surface", "Superficies du projet", "Project areas", "text", "RDC 120 m², R+1 95 m²"],
  ["fees_mad", "Honoraires convenus (MAD)", "Agreed fees (MAD)"],
];

export function ProjectEditor({ project, close }) {
  const { t, lang } = useLang();
  const fr = lang === "fr";
  const qc = useQueryClient();
  const team = useTeamMembers();
  const [changes, setChanges] = useState({});
  const current = { ...project, ...changes };
  const unavailable = current.mission_user_id && !team.options.some(o => o.value === current.mission_user_id);
  function setLead(value) {
    setChanges(old => {
      const next = { ...old, mission_user_id: value || null };
      delete next.mission_lead;
      if (!value && project.mission_user_id) next.mission_lead = "";
      return next;
    });
  }
  const save = useMutation({
    mutationFn: () => api.put(`/projects/${project.id}`, changes),
    onSuccess: ({ data }) => {
      qc.setQueryData(["project", project.id], data);
      qc.invalidateQueries();
      toast.success(t("saved"));
      close();
    },
    onError: () => toast.error(fr ? "Enregistrement impossible. Vérifiez les champs." : "Could not save. Check the fields."),
  });
  let error = "";
  if (!current.name?.trim()) error = fr ? "Indiquez le nom du projet." : "Enter a project name.";
  else if (current.start_date && current.target_date && current.start_date > current.target_date)
    error = fr ? "La livraison précède le début du projet." : "Delivery precedes the start date.";
  for (const key of ["fees_mad", "land_area"]) {
    const v = current[key]?.trim();
    if (v && (!/^\d{1,12}([.,]\d{1,2})?$/.test(v) || (key === "land_area" && !Number(v.replace(",", ".")))))
      error = fr ? "Vérifiez le terrain et les honoraires. Deux décimales maximum, sans espaces." : "Check land area and fees. Use up to two decimals, without spaces.";
  }
  return (
    <Modal open testId="project-editor" title={fr ? "Modifier le projet" : "Edit project"}
      onClose={() => !save.isPending && close()} footer={<>
        <GhostBtn onClick={() => !save.isPending && close()}>{t("cancel")}</GhostBtn>
        <PrimaryBtn testId="save-project" disabled={!!error || save.isPending || !Object.keys(changes).length}
          onClick={() => save.mutate()}>{t("save")}</PrimaryBtn>
      </>}>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <SelectField testId="edit-category" label={fr ? "Catégorie du projet" : "Project category"}
          value={current.drive_category || ""} onChange={v => setChanges(old => ({ ...old, drive_category: v }))}
          options={[{ value: "", label: fr ? "Automatique selon le type" : "Automatic by type" },
            ...projectCategories.map(([value, french, english]) => ({ value, label: fr ? french : english }))]} />
        {team.enabled && <div className="space-y-1">
          <SelectField testId="edit-mission_user_id" label={fr ? "Chargé de mission · Compte" : "Project lead · Account"}
            options={[{ value: "", label: fr ? "Nom libre, sans accès" : "Free text, no access" }, ...team.options,
              ...(unavailable ? [{ value: current.mission_user_id, label: project.mission_lead ||
                (fr ? "Compte indisponible" : "Account unavailable") }] : [])]}
            value={current.mission_user_id || ""} onChange={setLead} />
          {current.mission_user_id && <p className="text-xs" style={{ color: "var(--ink-muted)" }}>
            {unavailable && !team.loading ? (fr ? "Compte indisponible." : "Account unavailable.")
              : (fr ? "Le compte voit uniquement le nom du projet et la date de livraison."
                : "The account only sees the project name and delivery date.")}
          </p>}
          {team.failed && !current.mission_user_id && <p role="alert" className="text-xs">
            {fr ? "Comptes indisponibles." : "Accounts unavailable."}
          </p>}
        </div>}
        {fields.filter(([key]) => key !== "mission_lead" || !current.mission_user_id).map(([key, french, english, type, placeholder]) =>
          <Field key={key} testId={`edit-${key}`} label={fr ? french : english}
            type={type} value={current[key] ?? ""} placeholder={placeholder}
            onChange={(value) => setChanges((old) => ({ ...old, [key]: value }))} />)}
      </div>
      {error && <p role="alert" className="text-sm" style={{ color: "var(--danger)" }}>{error}</p>}
    </Modal>
  );
}

export function Delivery({ project }) {
  const fr = useLang().lang === "fr";
  const due = project.target_date;
  const parts = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Casablanca",
    year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  const today = ["year", "month", "day"].map((k) => parts.find((p) => p.type === k).value).join("-");
  const late = due && due < today && !["termine", "archive"].includes(project.status);
  if (!project.mission_lead && !due) return null;
  return <div className="mt-2 flex flex-wrap gap-2 text-xs" style={{ color: "var(--ink-muted)" }}>
    {project.mission_lead && <span>{fr ? "Responsable" : "Lead"} · {project.mission_lead}</span>}
    {due && <span style={{ color: late ? "var(--danger)" : undefined }}>
      {fr ? "Livraison" : "Delivery"} · {due.split("-").reverse().join("/")}
      {late && (fr ? " · En retard" : " · Overdue")}
    </span>}
  </div>;
}
