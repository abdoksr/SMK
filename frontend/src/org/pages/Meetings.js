import SiteVisit from "@/org/components/SiteVisit";
import SiteReserves from "@/org/components/SiteReserves";
import { useAuth } from "@/org/context/AuthContext";
import { ChecklistLibrary } from "@/org/components/SitePhases";
import { useRef, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { MeetingCard } from "@/org/components/MeetingCard";
import { EmptyState } from "@/org/components/EmptyState";
import { Modal, Field, SelectField, PrimaryBtn, GhostBtn } from "@/org/components/kit";
import { DocumentDialog } from "@/org/components/DocumentDialog";
import { AutoSaveText } from "@/org/components/AutoSaveText";
import { MEETING_TYPES } from "@/org/lib/i18n";
import { toast } from "sonner";
import { Plus, CalendarClock, CheckSquare, Gavel, Trash2, FileText } from "lucide-react";

export default function Meetings({ embeddedProjectId, visitsOnly = false }) {
  const { t, lang } = useLang();
  const viewer = useAuth()?.user?.role === "viewer";
  const qc = useQueryClient();
  const [projectFilter, setProjectFilter] = useState("");
  const [open, setOpen] = useState(false);
  const [detailId, setDetailId] = useState(null);

  const { data: projects = [] } = useQuery({ queryKey: ["projects-min"], queryFn: async () => (await api.get("/projects")).data });
  const { data: records = [], isLoading } = useQuery({
    queryKey: ["meetings", embeddedProjectId || ""],
    queryFn: async () => (await api.get("/meetings", { params: embeddedProjectId ? { project_id: embeddedProjectId } : {} })).data,
  });
  const meetings = visitsOnly ? records.filter((m) => m.type === "visite_chantier" && (!projectFilter || m.project_id === projectFilter)) : records;
  const projectName = (id) => projects.find((p) => p.id === id)?.name;
  const refetch = () => {
    qc.invalidateQueries({ queryKey: ["meetings"] });
    qc.invalidateQueries({ queryKey: ["site-reserves"] });
    qc.invalidateQueries({ queryKey: ["meeting"] });
    qc.invalidateQueries({ queryKey: ["direction"] });
    qc.invalidateQueries({ queryKey: ["agenda"] });
  };
  const [siteId, setSiteId] = useState(null);
  const created = (item) => {
    refetch();
    setOpen(false);
    if (visitsOnly && item?.id) {
      if (projectFilter) setProjectFilter(item.project_id);
      setSiteId(item.id);
    }
  };

  return (
    <div className={embeddedProjectId ? "" : "mx-auto max-w-4xl"}>
      <div className={`mb-6 flex flex-wrap items-center ${embeddedProjectId ? "justify-end" : "justify-between"} gap-3`}>
        {!embeddedProjectId && <h1 className="text-[28px] font-semibold md:text-[32px]" style={{ color: "var(--ink)" }}>{t(visitsOnly ? "visits" : "meetings")}</h1>}
        <div className="flex flex-wrap gap-2">
          {visitsOnly && <ChecklistLibrary />}
          {!viewer && <PrimaryBtn testId="new-meeting-btn" onClick={() => setOpen(true)}><Plus size={16} /> {t(visitsOnly ? "new_visit" : "new_meeting")}</PrimaryBtn>}
        </div>
      </div>
      {visitsOnly && !embeddedProjectId && <select data-testid="site-project-filter" value={projectFilter}
        className="mb-4 max-w-full rounded-[8px] border px-3 py-2 text-sm"
        style={{ background: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" }}
        aria-label={t("project")} onChange={e => setProjectFilter(e.target.value)}>
        <option value="">{t("all_projects")}</option>
        {projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>}
      {visitsOnly && <SiteReserves key={embeddedProjectId || projectFilter} projectId={embeddedProjectId || projectFilter} openVisit={setSiteId} />}

      {isLoading ? <p style={{ color: "var(--ink-muted)" }}>{t("loading")}</p>
        : meetings.length === 0 ? <EmptyState icon={CalendarClock} title={t(visitsOnly ? "no_visits" : "no_meetings")} description={visitsOnly ? "" : t("no_meetings_desc")} />
        : (
          <div className="flex flex-col gap-3">
            {meetings.map((m) => <div key={m.id} className={visitsOnly ? "grid items-center gap-2 sm:grid-cols-[1fr_auto]" : ""}>
              <MeetingCard meeting={m} projectName={projectName(m.project_id)}
                onClick={() => (visitsOnly || m.site?.final || (viewer && m.type === "visite_chantier")) ? setSiteId(m.id) : setDetailId(m.id)} />
              {visitsOnly && <GhostBtn testId={"open-visit-" + m.id} onClick={() => setSiteId(m.id)}>
                {m.site?.final ? (lang === "fr" ? "Consulter le PV" : "View minutes") :
                  (lang === "fr" ? "Contrôles et photos" : "Checks and photos")}
              </GhostBtn>}
            </div>)}
          </div>
        )}

      {open && <MeetingDialog visitsOnly={visitsOnly} projects={projects} defaultProject={embeddedProjectId || projectFilter}
        onClose={() => setOpen(false)} onCreated={created} />}
      {siteId && <SiteVisit key={siteId} id={siteId} close={() => setSiteId(null)} changed={refetch} readOnly={viewer} />}
      {detailId && <MeetingDetail id={detailId} projectName={projectName} onClose={() => setDetailId(null)} onChanged={refetch} />}
    </div>
  );
}

function MeetingDialog({ visitsOnly, projects, defaultProject, onClose, onCreated }) {
  const { t, label, lang } = useLang();
  const [form, setForm] = useState({ title: "", project_id: defaultProject || "", type: visitsOnly ? "visite_chantier" : "reunion_client", date: "", time: "", location: "" });
  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }));
  const site = form.type === "visite_chantier";
  const mut = useMutation({
    mutationFn: () => api.post("/meetings", { ...form, project_id: form.project_id || null }),
    onSuccess: (res) => { toast.success(t("created")); onCreated(res.data); },
    onError: (e) => toast.error(apiError(e.response?.data?.detail)),
  });
  return (
    <Modal open onClose={() => !mut.isPending && onClose()} title={t(visitsOnly ? "new_visit" : "new_meeting")} testId="meeting-dialog"
      footer={<><GhostBtn testId="cancel-meeting" onClick={() => !mut.isPending && onClose()}>{t("cancel")}</GhostBtn>
        <PrimaryBtn testId="submit-meeting" disabled={!form.title.trim() || (site && (!form.project_id || !form.date)) || mut.isPending} onClick={() => mut.mutate()}>{t("create")}</PrimaryBtn></>}>
      {site && <p className="text-sm" style={{ color: "var(--ink-muted)" }}>{lang === "fr"
        ? "Indiquez le titre, le projet et la date pour préparer le PV de visite."
        : "Enter the title, project and date to prepare the site report."}</p>}
      <Field label={t("title")} testId="meeting-title-input" value={form.title} onChange={set("title")} autoFocus />
      {!visitsOnly && <SelectField label={t("type")} testId="meeting-type-select" value={form.type} onChange={set("type")}
        options={MEETING_TYPES.map((c) => ({ value: c, label: label(c) }))} />}
      <SelectField label={t("project")} testId="meeting-project-select" value={form.project_id} onChange={set("project_id")}
        options={[{ value: "", label: site ? (lang === "fr" ? "Choisir un projet" : "Choose a project") : t("unassigned") },
          ...projects.map((p) => ({ value: p.id, label: p.name }))]} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("date")} testId="meeting-date-input" type="date" value={form.date} onChange={set("date")} />
        <Field label={t("time")} testId="meeting-time-input" type="time" value={form.time} onChange={set("time")} />
      </div>
      <Field label={t("location")} testId="meeting-location-input" value={form.location} onChange={set("location")} />
    </Modal>
  );
}

export function MeetingDetail({ id, projectName, onClose, onChanged }) {
  const { t, label } = useLang();
  const qc = useQueryClient();
  const [newAction, setNewAction] = useState("");
  const [showDoc, setShowDoc] = useState(false);
  const { data: meeting } = useQuery({ queryKey: ["meeting", id], queryFn: async () => (await api.get(`/meetings/${id}`)).data });
  const { data: allDocs = [] } = useQuery({ queryKey: ["documents"], queryFn: async () => (await api.get("/documents")).data });
  const refetch = () => { qc.invalidateQueries({ queryKey: ["meeting", id] }); onChanged(); };

  const linkedDocs = allDocs.filter((d) => (meeting?.document_ids || []).includes(d.id));

  const onDocCreated = async (doc) => {
    const ids = [...((meeting && meeting.document_ids) || []), doc.id];
    await api.put(`/meetings/${id}`, { document_ids: ids });
    qc.invalidateQueries({ queryKey: ["documents"] });
    refetch();
    setShowDoc(false);
  };

  const decisions = useRef(null);
  const agenda = useRef(null);
  const notes = useRef(null);
  const closingRef = useRef(false);
  const [closing, setClosing] = useState(false);
  // Every close control waits for pending text; on failure the window stays open with the draft and Retry.
  const requestClose = async () => {
    if (closingRef.current) return;
    closingRef.current = true; setClosing(true);
    try {
      const fields = [agenda, notes, decisions].map((h) => h.current).filter(Boolean);
      for (let round = 0; round < 5; round++) {
        if (!(await Promise.all(fields.map((f) => f.flush()))).every(Boolean)) {
          toast.error(t("close_blocked"));
          return;
        }
        if (fields.every((f) => f.clean())) { onClose(); return; }
      }
    } finally {
      closingRef.current = false; setClosing(false);
    }
  };
  const converting = useRef(new Set());
  const [decText, setDecText] = useState("");
  const saveField = (field) => async (value) => {
    await api.put(`/meetings/${id}`, { [field]: value });
    qc.setQueryData(["meeting", id], (m) => (m ? { ...m, [field]: value } : m));
    refetch();
  };
  // One request per conversion at a time; the server also returns the existing item on repeat.
  const once = (key, fn) => async (...args) => {
    if (converting.current.has(key)) return;
    converting.current.add(key);
    try { await fn(...args); } finally { converting.current.delete(key); }
  };
  const adding = useRef(false);
  const actionComposing = useRef(false);
  const addAction = async () => {
    const submitted = newAction;
    if (!submitted.trim() || adding.current || actionComposing.current) return;
    adding.current = true;
    try {
      await api.post(`/meetings/${id}/actions`, { text: submitted.trim() });
      setNewAction((current) => current === submitted ? "" : current);
    } catch (e) {
      toast.error(apiError(e.response?.data?.detail));
    } finally {
      adding.current = false;
    }
    refetch();
  };
  const toTask = useMutation({
    mutationFn: (index) => api.post(`/meetings/${id}/actions/${index}/convert-to-task`),
    onSettled: (_, __, index) => converting.current.delete(`task-${index}`),
    onSuccess: () => { toast.success(t("convert_to_task") + " ✓"); qc.invalidateQueries({ queryKey: ["tasks"] }); refetch(); },
    onError: (e) => toast.error(apiError(e.response?.data?.detail)),
  });
  const toDecision = useMutation({
    mutationFn: () => api.post(`/meetings/${id}/convert-decision`),
    onSettled: () => converting.current.delete("decision"),
    onSuccess: () => { toast.success(t("save_as_decision") + " ✓"); qc.invalidateQueries({ queryKey: ["decisions"] }); },
    onError: (e) => toast.error(apiError(e.response?.data?.detail)),
  });

  const convertTask = (index) => {
    if (converting.current.has(`task-${index}`)) return;
    converting.current.add(`task-${index}`);
    toTask.mutate(index);
  };
  const convertDecision = once("flush", async () => {
    if (converting.current.has("decision")) return;
    if (!(await decisions.current?.flush())) return;
    converting.current.add("decision");
    toDecision.mutate();
  });

  if (!meeting) return null;
  return (
    <Modal open onClose={requestClose} title={meeting.title} testId="meeting-detail"
      footer={<GhostBtn testId="close-meeting-detail" onClick={requestClose}>{closing ? t("saving") : t("close")}</GhostBtn>}>
      <div className="flex flex-wrap items-center gap-2 text-xs" style={{ color: "var(--ink-muted)" }}>
        <span>{label(meeting.type)}</span>{meeting.date && <span>· {meeting.date} {meeting.time}</span>}
        {projectName(meeting.project_id) && <span>· {projectName(meeting.project_id)}</span>}
      </div>

      <AutoSaveText label={t("agenda")} testId="meeting-agenda" value={meeting.agenda} save={saveField("agenda")} handle={agenda} />
      <AutoSaveText label={t("notes")} testId="meeting-notes" value={meeting.notes} save={saveField("notes")} handle={notes} />

      <div>
        <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide" style={{ color: "var(--ink-muted)" }}>{t("decisions_field")}</label>
        <AutoSaveText testId="meeting-decisions-text" value={meeting.decisions_text} save={saveField("decisions_text")} handle={decisions} onText={setDecText} />
        <div className="mt-2">
          <PrimaryBtn testId="save-decision-btn" disabled={!decText.trim() || toDecision.isPending} onClick={convertDecision}>
            <Gavel size={15} /> {t("save_as_decision")}
          </PrimaryBtn>
        </div>
      </div>

      <div>
        <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide" style={{ color: "var(--ink-muted)" }}>{t("linked_documents")}</label>
        <div className="flex flex-col gap-2">
          {linkedDocs.map((d) => (
            <div key={d.id} data-testid={`meeting-doc-${d.id}`} className="flex items-center gap-2 rounded-[8px] border p-2.5" style={{ borderColor: "var(--org-border)" }}>
              <FileText size={15} strokeWidth={1.5} style={{ color: "var(--ink-muted)" }} />
              <span className="flex-1 truncate text-sm" style={{ color: "var(--ink)" }}>{d.title}</span>
              {d.version && <span className="text-[11px]" style={{ color: "var(--ink-muted)" }}>{d.version}</span>}
            </div>
          ))}
        </div>
        <div className="mt-2">
          <GhostBtn testId="add-document-to-meeting" onClick={() => setShowDoc(true)}><Plus size={14} /> {t("add_document")}</GhostBtn>
        </div>
      </div>

      <div>
        <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide" style={{ color: "var(--ink-muted)" }}>{t("actions")}</label>
        <div className="flex flex-col gap-2">
          {(meeting.actions || []).map((a, i) => (
            <div key={i} data-testid={`meeting-action-${i}`} className="flex items-center gap-2 rounded-[8px] border p-2.5" style={{ borderColor: "var(--org-border)" }}>
              <span className="flex-1 text-sm" style={{ color: "var(--ink)" }}>{a.text}</span>
              {a.converted_to_task_id ? (
                <span className="inline-flex items-center gap-1 text-[11px]" style={{ color: "var(--success)" }}><CheckSquare size={13} /> ✓</span>
              ) : (
                <button data-testid={`action-to-task-${i}`} disabled={toTask.isPending} onClick={() => convertTask(i)}
                  className="inline-flex items-center gap-1 rounded-[6px] border px-2 py-1 text-[11px] font-medium hover:bg-[var(--bg)] disabled:opacity-50" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
                  <CheckSquare size={13} strokeWidth={1.5} /> {t("convert_to_task")}
                </button>
              )}
            </div>
          ))}
        </div>
        <div className="mt-2 flex gap-2">
          <input data-testid="meeting-new-action" value={newAction} onChange={(e) => setNewAction(e.target.value)}
            onCompositionStart={() => { actionComposing.current = true; }}
            onCompositionEnd={() => { actionComposing.current = false; }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing && e.keyCode !== 229) addAction();
            }} placeholder={t("add_action")}
            className="flex-1 rounded-[8px] border px-3 py-2 text-sm outline-none" style={{ backgroundColor: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" }} />
          <GhostBtn testId="add-action-btn" onClick={addAction}><Plus size={14} /></GhostBtn>
        </div>
      </div>

      {showDoc && <DocumentDialog defaultProject={meeting.project_id} onClose={() => setShowDoc(false)} onCreated={onDocCreated} />}
    </Modal>
  );
}
