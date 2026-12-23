import SitePhotos from "@/org/components/SitePhotos";
import SitePhases from "@/org/components/SitePhases";
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import api from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { Modal, Field, TextArea, SelectField, PrimaryBtn, GhostBtn } from "@/org/components/kit";

export default function SiteVisit({ id, close, changed, readOnly = false }) {
  const fr = useLang().lang === "fr";
  const path = `/meetings/${id}/site`;
  const { data, isError } = useQuery({
    queryKey: ["site", id], queryFn: async () => (await api.get(path)).data,
    retry: false, refetchOnWindowFocus: false, gcTime: 0,
  });
  if (!data || isError) return <Modal open title="SMK" onClose={close}>
    {isError ? (fr ? "Visite indisponible" : "Visit unavailable") : "…"}
  </Modal>;
  return <Form initial={data} {...{ id, path, close, changed, fr, readOnly }} />;
}

function Form({ initial, id, path, close, changed, fr, readOnly }) {
  const tr = (a, b) => fr ? a : b;
  const [form, set] = useState(initial);
  const editable = !readOnly && !form.final;
  const [busy, lock] = useState(false);
  const [dirty, mark] = useState(false);
  const [error, warn] = useState("");
  const fields = useRef(null);
  useEffect(() => {
    if (!dirty) return;
    const warnBeforeLeaving = (event) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", warnBeforeLeaving);
    return () => window.removeEventListener("beforeunload", warnBeforeLeaving);
  }, [dirty]);
  const change = (patch) => { set({ ...form, ...patch }); mark(true); warn(""); };
  const bind = (key) => ({ value: form[key], testId: "site-" + key, onChange: (v) => change({ [key]: v }) });
  const patchItem = (group, key, patch) => change({
    [group]: { ...form[group], [key]: { ...form[group][key], ...patch } },
  });
  const photos = form.photos || [];
  const pending = (form.specialties || []).some((item) => !item.approved_at);
  const evidence = (target) => <SitePhotos {...{ target, photos, lock }} readOnly={!editable}
    update={(next) => change({ photos: next })} />;
  const h = form.header;
  const missing = [];
  const required = (key, value) => { if (!value?.trim()) missing.push(key); };
  required("site-phase", form.phase);
  required("site-participants", form.participants);
  Object.entries(form.follow).forEach(([key, item]) => required("follow-" + key, item.note));
  const photographed = new Set(photos.map((photo) => photo.target));
  for (const [, key] of form.points) {
    const item = form.checks[key];
    required("check-" + key, item.result);
    if (item.result === "issue" || item.result === "unverified" || photographed.has(key)) {
      required("note-" + key, item.note);
    }
    if (item.result === "issue") {
      required("owner-" + key, item.assignee);
      required("due-" + key, item.due);
    }
  }
  function reveal(field) {
    const input = Array.from(fields.current.elements).find((el) => el.dataset.testid === field);
    if (!input) return;
    const section = input.closest("details");
    if (section) section.open = true;
    input.focus({ preventScroll: true });
    input.scrollIntoView({ block: "center" });
  }
  const rows = Object.values(form.checks);
  const completed = rows.filter((c) => c.result).length;
  const issues = [
    ...Object.entries(form.prior).filter(([key]) => !form.follow[key].closed)
      .map(([key, item]) => ({ field: "follow-" + key, label: tr(item.label, item.english), item })),
    ...form.points.filter(([, key]) => form.checks[key].result === "issue")
      .map(([, key, label, en]) => ({ field: "check-" + key, label: tr(label, en), item: form.checks[key] })),
  ];
  const cancel = () => {
    if (!busy && (!dirty || window.confirm(tr("Quitter sans enregistrer les modifications ?", "Discard unsaved changes?")))) close();
  };
  async function save(finalize) {
    if (!editable) return;
    if (finalize && !window.confirm(tr("Valider et verrouiller ce PV ? Cette action est définitive.", "Finalize and lock these minutes? This cannot be undone."))) return;
    const { revision, participants, phase, summary, next_date, checks, follow } = form;
    lock(true);
    try {
      const templates = Object.fromEntries((form.specialties || []).map((item) => [item.code, item.version]));
      const attachments = photos.map((p) => p.digest ? { ...p, image: "" } : p);
      const { data } = await api.put(path, { revision, participants, phase, summary, next_date,
        checks, follow, templates, photos: attachments, finalize });
      set(data); mark(false); warn(""); changed();
      toast.success(tr("PV enregistré", "Minutes saved"));
    } catch (e) {
      const detail = e.response?.data?.detail;
      warn(fr && typeof detail === "string" ? detail : tr("Vérifiez les champs et la connexion.", "Check required fields, dates and connection."));
    } finally { lock(false); }
  }
  async function download() {
    lock(true);
    try {
      const response = await api.get(path + "/pdf", { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const a = document.createElement("a");
      a.download = `SMK-PV-${id.slice(0, 8)}-v${form.revision}.pdf`;
      a.href = url; a.click(); setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch { warn(tr("Export impossible", "Export failed")); }
    finally { lock(false); }
  }
  const options = [
    ["", "À vérifier", "Pending"], ["ok", "Vérifié", "Checked"], ["issue", "Réserve", "Issue"],
    ["unverified", "Non vérifié", "Not verified"], ["na", "Sans objet", "Not applicable"],
  ].map(([value, french, english]) => ({ value, label: tr(french, english) }));
  return <Modal open title={h.title} onClose={cancel} testId="site-visit">
    <div className="space-y-2 break-words text-sm" style={{ color: "var(--ink)" }}>
      {readOnly && <p className="text-xs">{tr("Lecture seule", "Read only")}</p>}
      <p>{h.project} · {h.date} {h.time} {h.location}</p>
      <p className="font-semibold">{form.final ? tr("PV validé", "Final minutes") : tr("Brouillon", "Draft")}
        {form.revision > 0 && " · V" + form.revision} · {completed}/{rows.length} {tr("contrôles renseignés", "checks recorded")}</p>
      <div className="flex flex-wrap items-center gap-2">
        {form.final && <PrimaryBtn testId="download-final-report" disabled={busy} onClick={download}>
          {tr("Télécharger le PV", "Download minutes")} · PDF
        </PrimaryBtn>}
        {editable && missing.length > 0 && <button type="button" disabled={busy} onClick={() => reveal(missing[0])}
          data-testid="site-missing" className="text-left text-sm font-semibold underline" style={{ color: "var(--org-accent)" }}>
          {missing.length} {tr("champ(s) à compléter · Aller au premier", "missing field(s) · Go to first")}
        </button>}
        <span className="text-xs" style={{ color: "var(--ink-muted)" }}>{photos.length}/12 photos</span>
      </div>
      {issues.length > 0 && <details className="rounded-lg border p-3" style={{ borderColor: "var(--org-border)" }}>
        <summary className="cursor-pointer font-semibold">{tr("Réserves ouvertes", "Open issues")} · {issues.length}</summary>
        <ul>{issues.map(({ field, label, item }) => <li key={field} className="mt-2">
          <button type="button" className="text-left underline" onClick={() => reveal(field)}>{label}</button>
          {item.note && <p>{item.note}</p>}
          <p className="text-xs">{item.assignee || tr("Responsable à préciser", "Assign a responsible party")} · {item.due || tr("Échéance à préciser", "Set a deadline")}</p>
        </li>)}</ul>
      </details>}
    </div>
    <fieldset ref={fields} disabled={busy || !editable} className="flex min-w-0 flex-col gap-3">
      <SitePhases {...{ form, change, lock, tr, readOnly }} />
      {pending && <p className="text-sm" style={{ color: "var(--danger)" }}>
        {tr("Brouillon à valider par Khaoula · Validation du PV bloquée", "Khaoula must approve the checklist before finalization.")}
      </p>}
      <Field label={tr("Phase ou lot", "Phase or trade")} {...bind("phase")} />
      <TextArea label={tr("Personnes présentes", "Attendees")} rows={2} {...bind("participants")} />
      {Object.entries(form.prior).map(([key, item]) => <div key={key} className="rounded-lg border p-3 text-sm" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
        <strong>{tr("Réserve du", "Issue from")} {item.date} · {tr(item.label, item.english)}</strong>
        <p>{item.note}</p><p>{item.assignee} · {item.due}</p>
        <TextArea testId={"follow-" + key} label={tr("Vérification et suites", "Verification and follow-up")} rows={2} value={form.follow[key].note}
          onChange={(note) => patchItem("follow", key, { note })} />
        {evidence(key)}
        <label><input type="checkbox" disabled={!!item.closed_elsewhere} checked={form.follow[key].closed}
          onChange={(e) => patchItem("follow", key, { closed: e.target.checked })} /> {item.closed_elsewhere ? tr("Déjà levée dans un autre PV", "Closed in another report") : tr("Réserve levée", "Issue closed")}</label>
      </div>)}
      {editable && <p className="text-xs" style={{ color: "var(--ink-muted)" }}>{tr(
        "Ouvrez un contrôle pour joindre une photo et l’annoter. Choisissez « Réserve » pour indiquer qui doit intervenir et à quelle date.",
        "Open any check to attach and annotate a photo. Select “Issue” to assign a responsible party and a deadline."
      )}</p>}
      {[["before", "Avant la visite", "Before"], ["during", "Sur le chantier", "On site"], ["special", "Contrôles spécialisés", "Trade checks"], ["after", "Après la visite", "After"]].map(([phase, french, english]) => {
        const controls = form.points.filter(([group]) => group === phase);
        if (!controls.length) return null;
        const targets = new Set(controls.map(([, key]) => key));
        const images = photos.filter(photo => targets.has(photo.target)).length;
        return <details key={phase} className="rounded-[8px] border p-3" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
          <summary data-testid={"stage-" + phase} className="cursor-pointer text-sm font-semibold">
            {tr(french, english)} · {controls.filter(([, key]) => form.checks[key].result).length}/{controls.length}
            {images > 0 && <span className="ml-1 text-xs font-normal"> · {images} photo{images > 1 ? "s" : ""}</span>}
          </summary>
          {controls.map(([, key, caption, en]) => {
            const item = form.checks[key];
            const update = (patch) => patchItem("checks", key, patch);
            return <div key={key} className="mt-4 flex flex-col gap-2">
              <SelectField testId={"check-" + key} label={tr(caption, en)} options={options} value={item.result} onChange={(result) => update({ result })} />
              <TextArea testId={"note-" + key} label={tr("Observation et localisation", "Observation and location") +
                (["issue", "unverified"].includes(item.result) || photographed.has(key) ? tr(" · Requis", " · Required") : "")} rows={2} value={item.note} onChange={(note) => update({ note })} />
              {evidence(key)}
              {item.result === "issue" && <>
                <Field label={tr("Responsable de la reprise", "Responsible party")} testId={"owner-" + key} value={item.assignee} onChange={(assignee) => update({ assignee })} />
                <Field label={tr("Échéance", "Deadline")} type="date" testId={"due-" + key} value={item.due} onChange={(due) => update({ due })} />
              </>}
            </div>;
          })}
        </details>;
      })}
      <TextArea label={tr("Synthèse et décisions", "Summary and decisions")} {...bind("summary")} />
      <Field label={tr("Prochaine visite prévue", "Next planned visit")} type="date" {...bind("next_date")} />
    </fieldset>
    {(h.notes || h.decisions || h.actions.length > 0) && <div className="whitespace-pre-wrap text-sm" style={{ color: "var(--ink)" }}>
      {[h.notes, h.decisions, ...h.actions].filter(Boolean).join("\n")}</div>}
    {error && <p role="alert" className="text-sm" style={{ color: "var(--danger)" }}>{error}</p>}
    <div className="flex flex-wrap gap-2">
      {editable && <>
        <PrimaryBtn testId="site-save" disabled={busy} onClick={() => save(false)}>{tr("Enregistrer le brouillon", "Save draft")}</PrimaryBtn>
        <PrimaryBtn testId="site-final" disabled={missing.length > 0 || pending || busy || dirty || !form.revision} onClick={() => save(true)}>{tr("Valider le PV", "Finalize")}</PrimaryBtn>
      </>}
      <PrimaryBtn testId="site-pdf" disabled={busy || dirty || !form.revision} onClick={download}>
        {form.final ? "PDF · FR" : tr("PDF brouillon", "Draft PDF")}
      </PrimaryBtn>
      <GhostBtn onClick={cancel}>{tr("Fermer", "Close")}</GhostBtn>
    </div>
    {dirty && <p className="text-xs" style={{ color: "var(--ink-muted)" }}>{tr("Enregistrez avant de consulter le PDF et de valider.", "Save before reviewing the PDF and finalizing.")}</p>}
  </Modal>;
}
