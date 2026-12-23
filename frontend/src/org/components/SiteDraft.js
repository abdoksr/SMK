import { useCallback, useEffect, useRef, useState } from "react";
import api from "@/org/lib/api";

const timeout = 45000;
export const SAVE_DELAY = 900;

function payload(form, finalize) {
  const { revision, participants, phase, summary, next_date, checks, follow } = form;
  const templates = Object.fromEntries((form.specialties || []).map((item) => [item.code, item.version]));
  const photos = (form.photos || []).map(p => p.digest ? { ...p, image: "" } : p);
  // A lost reply can be reconciled with GET, never by bypassing revision checks.
  const bytes = window.crypto?.getRandomValues?.(new Uint8Array(16));
  const save_id = bytes ? Array.from(bytes, n => n.toString(16).padStart(2, "0")).join("") : "";
  return { revision, participants, phase, summary, next_date, checks, follow, templates, photos, finalize, save_id };
}

function mergeReply(sent, saved, local) {
  // Preserve edits and trailing spaces while typing. A new photo may already
  // have been moved or annotated while the server was preparing its digest.
  const images = new Map((sent.photos || []).map((p, i) => [p.image, saved.photos[i]]));
  if (saved.final) return { ...saved, photos: saved.photos.map((p, i) =>
    p.image ? p : { ...p, image: sent.photos[i].image }) };
  const photos = (local.photos || []).map(p => {
    const server = images.get(p.image);
    return server ? { ...p, image: server.image || p.image, digest: server.digest } : p;
  });
  const specialties = local.specialties === sent.specialties ? saved.specialties : local.specialties;
  return { ...saved, ...local, revision: saved.revision, saved_at: saved.saved_at, save_id: saved.save_id,
    header: saved.header, prior: saved.prior, author: saved.author, specialties, photos };
}

const initialState = form => ({ form, dirty: false, saving: false, conflict: false, error: "" });

export default function useSiteDraft({ initial, path, fr, readOnly, busy }) {
  const [state, setState] = useState(() => initialState(initial));
  const current = useRef(state);
  const pending = useRef(null);
  const uncertain = useRef(null);
  const update = useCallback(patch => {
    current.current = { ...current.current, ...patch };
    setState(current.current);
  }, []);

  function change(patch) {
    const { form, conflict } = current.current;
    if (readOnly || form.final || conflict) return;
    update({ form: { ...form, ...patch }, dirty: true, error: "" });
  }

  const save = useCallback((finalize = false) => {
    if (pending.current) return pending.current;
    const { form, conflict, dirty } = current.current;
    if (readOnly || form.final || conflict || (finalize && (dirty || !form.revision))) return Promise.resolve(false);
    update({ saving: true, error: "" });

    async function perform() {
      let attempted = null;
      try {
        // The previous response may have been lost after Mongo committed.
        // Reconcile only our exact write. A different version is a conflict.
        if (uncertain.current) {
          const { sent, id } = uncertain.current;
          const { data } = await api.get(path, { timeout });
          uncertain.current = null;
          if (data.revision !== sent.revision || data.final) {
            const local = current.current.form;
            const changedIssues = Object.keys(data.prior).length !== Object.keys(sent.prior).length ||
              Object.keys(data.prior).some(key => !sent.prior[key] ||
                !!data.prior[key].closed_elsewhere !== !!sent.prior[key].closed_elsewhere);
            if (!id || data.save_id !== id || data.revision !== sent.revision + 1 ||
                (local !== sent && data.final) || changedIssues) {
              update({ conflict: true });
              return false;
            }
            update({ form: mergeReply(sent, data, local), dirty: local !== sent && !data.final });
            if (!current.current.dirty) return true;
          }
        }
        const sent = current.current.form;
        const body = payload(sent, finalize);
        attempted = { sent, id: body.save_id };
        const { data } = await api.put(path, body, { timeout, params: { compact: true } });
        const local = current.current.form;
        update({ form: mergeReply(sent, data, local), dirty: local !== sent && !data.final });
        return true;
      } catch (e) {
        const status = e.response?.status;
        const detail = e.response?.data?.detail;
        if (attempted && (!status || status >= 500 || status === 408)) uncertain.current = attempted;
        update({ conflict: status === 409,
          error: fr && typeof detail === "string" ? detail :
            fr ? "Enregistrement impossible. Vérifiez la connexion et les champs." : "Save failed. Check your connection and fields." });
        return false;
      } finally {
        pending.current = null;
        update({ saving: false });
      }
    }
    pending.current = Promise.resolve().then(perform);
    return pending.current;
  }, [path, readOnly, fr, update]);

  // Manual save and close wait for an active write and any subsequent edits.
  async function flush(force = false) {
    if (pending.current || force || current.current.dirty || uncertain.current) {
      if (!await save()) return false;
    }
    while (current.current.dirty) if (!await save()) return false;
    return !current.current.conflict;
  }

  async function reload() {
    if (pending.current) return;
    update({ saving: true });
    try {
      const { data } = await api.get(path, { timeout });
      uncertain.current = null;
      update(initialState(data));
    } catch {
      update({ saving: false, error: fr ? "Rechargement impossible." : "Could not reload." });
    }
  }

  useEffect(() => {
    if (!state.dirty || state.error || state.saving || state.conflict || busy || readOnly || state.form.final) return;
    const timer = setTimeout(() => save(false), SAVE_DELAY);
    const hide = () => {
      if (document.visibilityState === "hidden") {
        clearTimeout(timer);
        save();
      }
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [state, busy, readOnly, save]);

  useEffect(() => {
    if (!state.dirty && !state.saving) return;
    const warnBeforeLeaving = event => { event.preventDefault(); event.returnValue = true; };
    window.addEventListener("beforeunload", warnBeforeLeaving);
    return () => window.removeEventListener("beforeunload", warnBeforeLeaving);
  }, [state.dirty, state.saving]);

  return { ...state, change, flush, finalize: () => save(true), reload };
}
