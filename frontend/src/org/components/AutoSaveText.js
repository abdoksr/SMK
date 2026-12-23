import { useEffect, useRef, useState } from "react";
import { useLang } from "@/org/context/LangContext";
import { RotateCcw } from "lucide-react";

const DELAY = 1000;
const fieldStyle = { backgroundColor: "var(--surface)", borderColor: "var(--org-border)", color: "var(--ink)" };

// Text stays local; saves are sent one at a time so a late reply never overwrites newer typing.
export function useAutoSave(value, save, onStatus, onText) {
  const [text, setText] = useState(value || "");
  const [status, setStatus] = useState("idle");
  const st = useRef({ saved: value || "", latest: value || "", busy: false, timer: null, focused: false });

  const report = (next) => { setStatus(next); onStatus?.(next); };

  const run = async () => {
    const s = st.current;
    s.busy = true;
    try {
      while (s.latest !== s.saved) {
        const sent = s.latest;
        report("saving");
        await save(sent);
        s.saved = sent;
      }
      report("saved");
      return true;
    } catch {
      report("error");
      return false;
    } finally {
      s.busy = false;
    }
  };

  // Resolves once everything typed so far is stored (true) or the save failed (false).
  const flush = () => {
    const s = st.current;
    clearTimeout(s.timer);
    if (!s.busy) {
      if (s.latest === s.saved) return Promise.resolve(true);
      s.inflight = run();
    }
    return s.inflight;
  };

  useEffect(() => {
    const s = st.current;
    if (!s.focused && s.latest === s.saved && !s.busy) {
      s.saved = s.latest = value || "";
      setText(value || "");
      onText?.(value || "");
    }
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => { clearTimeout(st.current.timer); flush(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const change = (next) => {
    const s = st.current;
    onText?.(next);
    s.latest = next;
    setText(next);
    report(next === s.saved ? "saved" : "dirty");
    clearTimeout(s.timer);
    s.timer = setTimeout(flush, DELAY);
  };
  const focus = () => { st.current.focused = true; };
  const blur = () => { st.current.focused = false; flush(); };
  return { text, status, change, focus, blur, retry: flush };
}

export function AutoSaveText({ label, value, save, testId, rows = 3, onStatus, onText, handle }) {
  const { t } = useLang();
  const { text, status, change, focus, blur, retry } = useAutoSave(value, save, onStatus, onText);
  if (handle) handle.current = { flush: retry };
  return (
    <div>
      {label && <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide" style={{ color: "var(--ink-muted)" }}>{label}</label>}
      <textarea data-testid={testId} rows={rows} value={text} onChange={(e) => change(e.target.value)} onFocus={focus} onBlur={blur}
        className="w-full rounded-[8px] border px-3 py-2 text-sm outline-none transition-colors focus:border-[var(--org-accent)]" style={fieldStyle} />
      <div className="mt-1 flex min-h-[20px] items-center gap-2 text-[11px]" data-testid={`${testId}-status`} data-status={status} style={{ color: status === "error" ? "var(--danger)" : "var(--ink-muted)" }}>
        {status === "saving" && t("saving")}
        {status === "saved" && t("saved")}
        {status === "error" && <>
          <span>{t("save_failed")}</span>
          <button type="button" data-testid={`${testId}-retry`} onMouseDown={(e) => e.preventDefault()} onClick={retry}
            className="inline-flex items-center gap-1 rounded-[6px] border px-2 py-0.5 font-medium hover:bg-[var(--bg)]" style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
            <RotateCcw size={12} /> {t("retry")}
          </button>
        </>}
      </div>
    </div>
  );
}
