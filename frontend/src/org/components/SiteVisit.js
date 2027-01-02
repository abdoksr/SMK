import SitePhotos from "@/org/components/SitePhotos";
import SitePhases from "@/org/components/SitePhases";
import { useRef, useState } from "react";
import useSiteDraft from "./SiteDraft";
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
    retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false, gcTime: 0,
  });
  if (!data) return <Modal open title="SMK" onClose={close}>
    {isError ? (fr ? "Visite indisponible" : "Visit unavailable") : "…"}
  </Modal>;
  return <Form initial={data} {...{ id, path, close, changed, fr, readOnly }} />;
}

function Form({ initial, id, path, close, changed, fr, readOnly }) {
  const tr = (a, b) => fr ? a : b;
  const [busy, lock] = useState(false);
  const [downloadError, warn] = useState("");
  const fields = useRef(null);
  const { form, change, flush, finalize, reload, dirty, saving, conflict, error } =
    useSiteDraft({ initial, path, fr, readOnly, busy });
  const editable = !readOnly && !form.final && !conflict;
  const blocked = busy || saving || conflict;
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
  function discard() {
    if (!busy && !saving && window.confirm(tr("Quitter en perdant les modifications non enregistrées ?", "Discard unsaved changes and leave?"))) close();
  }
  async function cancel() {
    if (busy) return;
    if (conflict || error) { discard(); return; }
    if (!editable || (!dirty && !saving)) {
      if (form.revision !== initial.revision) changed?.();
      close();
      return;
    }
    lock(true);
    const ok = await flush();
    lock(false);
    if (ok) { changed(); close(); }
  }
  async function save(official) {
    if (!editable || busy) return;
    if (official && (blocked || dirty || missing.length || pending || !form.revision ||
      !window.confirm(tr("Valider et verrouiller ce PV ? Cette action est définitive.", "Finalize and lock these minutes? This cannot be undone.")))) return;
    lock(true);
    warn("");
    const ok = official ? await finalize() : await flush(true);
    lock(false);
    if (ok) {
      changed();
      toast.success(tr("PV enregistré", "Minutes saved"));
    }
  }
  async function reviewConflict() {
    if (busy || saving) return;
    if (dirty && !window.confirm(tr("Remplacer vos modifications locales par la version du serveur ?", "Replace unsaved changes with the server version?"))) return;
    lock(true);
    await reload();
    lock(false);
    changed();
  }
  async function download() {
    lock(true);
    warn("");
    try {
      const response = await api.get(path + "/pdf", { responseType: "blob", params: { revision: form.revision } });
      const url = URL.createObjectURL(response.data);
      const a = document.createElement("a");
      a.download = `SMK-PV-${id.slice(0, 8)}-v${form.revision}.pdf`;
      a.href = url; a.click(); setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (e) {
      warn(e.response?.status === 409 ? tr("Visite modifiée. Rouvrez la fiche et enregistrez le brouillon actualisé avant le PDF.", "Visit changed. Reopen and save the updated draft before exporting.") :
        tr("Export impossible", "Export failed"));
    }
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
      {editable && <p role="status" data-testid="site-draft-state" className="text-xs" style={{ color: "var(--ink-muted)" }}>
        {saving ? tr("Enregistrement…", "Saving…") :
          error ? tr("Enregistrement interrompu", "Saving interrupted") :
          dirty ? tr("Modifications en attente", "Changes pending") :
          form.revision ? tr("Brouillon enregistré", "Draft saved") : tr("Sauvegarde automatique dès la première modification", "Autosave after your first edit")}
      </p>}
      {(error || conflict) && <div role="alert" className="space-y-1 rounded border p-2" style={{ color: "var(--danger)" }}>
        {conflict && <p>{tr("Visite modifiée ou verrouillée. Copiez vos modifications avant de recharger.", "Visit changed or locked. Copy your edits before reloading.")}</p>}
        {error && <p>{error}</p>}
        {conflict ? <button data-testid="site-reload" className="font-medium underline" disabled={busy || saving} onClick={reviewConflict}>
          {tr("Relire la version du serveur", "Reload server version")}
        </button> : <button data-testid="site-retry" disabled={blocked} className="font-medium underline" onClick={() => save(false)}>
          {tr("Réessayer l’enregistrement", "Retry saving")}
        </button>}
      </div>}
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
      <SitePhases {...{ form, change, lock, tr }} readOnly={!editable} />
      {pending && <p className="text-sm" style={{ color: "var(--danger)" }}>
        {tr("Brouillon à valider par Khaoula · Validation du PV bloquée", "Khaoula must approve the checklist before finalization.")}
      </p>}
      <Field label={tr("Phase ou lot", "Phase or trade")} {...bind("phase")} />
      <TextArea label={tr("Personnes présentes", "Attendees")} rows={2} {...bind("participants")} />
      {Object.entries(form.prior).map(([key, item]) => <div key={key} className="rounded-lg border p-3 text-sm" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
        <strong>{tr("Réserve du", "Issue from")} {item.date} · {tr(item.label, item.english)}</strong>
        <p>{item.note}</p><p>{item.assignee} · {item.due}</p>
        {item.last_review && <p className="my-2 text-xs">
          {tr("Dernière reprise du", "Last follow-up on")} {item.last_review.date} · {item.last_review.note}
        </p>}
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
    {(error || conflict || downloadError) && <p className="text-sm" style={{ color: "var(--danger)" }}>
      {downloadError || error || tr("Conflit de version. Consultez le message en haut.", "Version conflict. See the message above.")}
    </p>}
    <div className="flex flex-wrap gap-2">
      {editable && <>
        <PrimaryBtn testId="site-save" disabled={busy} onClick={() => save(false)}>{tr("Enregistrer le brouillon", "Save draft")}</PrimaryBtn>
        <PrimaryBtn testId="site-final" disabled={missing.length > 0 || pending || blocked || dirty || !!error || !form.revision} onClick={() => save(true)}>{tr("Valider le PV", "Finalize")}</PrimaryBtn>
      </>}
      <PrimaryBtn testId="site-pdf" disabled={blocked || dirty || !form.revision} onClick={download}>
        {form.final ? "PDF · FR" : tr("PDF brouillon", "Draft PDF")}
      </PrimaryBtn>
      <GhostBtn onClick={cancel}>{tr("Fermer", "Close")}</GhostBtn>
    </div>
    {dirty && !error && !conflict && <p className="text-xs" style={{ color: "var(--ink-muted)" }}>
      {tr("Le PDF et la validation seront disponibles après enregistrement des modifications.", "Changes must be saved before export and validation.")}
    </p>}
  </Modal>;
}
