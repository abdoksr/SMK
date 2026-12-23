import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { PrimaryBtn, GhostBtn } from "./kit";

export default function Contracts({ id }) {
  const fr = useLang().lang === "fr";
  const file = useRef(null);
  const [busy, setBusy] = useState(false);
  const [selected, select] = useState(false);
  const path = "/projects/" + id + "/contracts";
  const { data, error, refetch } = useQuery({ queryKey: ["contracts", id],
    queryFn: async () => (await api.get(path)).data, retry: false, gcTime: 0 });
  const states = { signed: fr ? "Signé" : "Signed", legalized: fr ? "Légalisé" : "Legalized",
    endorsed: fr ? "Visé par l’Ordre" : "Endorsed by the Order" };
  async function execute(action) {
    setBusy(true);
    try { await action(); }
    catch (e) { toast.error(apiError(e.response?.data?.detail)); }
    finally { setBusy(false); }
  }
  function create() {
    const upload = file.current.files[0];
    if (upload && (!upload.size || upload.size > 5000000)) return toast.error("DOCX · 5 Mo max.");
    if (upload && data.template && !window.confirm(fr ? "Remplacer le gabarit du studio pour les prochaines versions ?" : "Replace the studio template for future versions?")) return;
    execute(async () => {
      await api.post(path, upload || null, { headers: { "Content-Type": "application/octet-stream" } });
      file.current.value = "";
      select(false);
      await refetch();
    });
  }
  function download(version, fmt) {
    execute(async () => {
      const result = await api.get(path + "/" + version + "/" + fmt, { responseType: "blob" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(result.data);
      link.download = "SMK-" + id.slice(0, 8) + "-V" + version + "." + fmt;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    });
  }
  if (error) return <p>{apiError(error.response?.data?.detail)}</p>;
  if (!data) return null;
  return <fieldset disabled={busy} className="mb-6 min-w-0 space-y-3 rounded-[10px] border p-4 text-sm"
    style={{ borderColor: "var(--org-border)", color: "var(--ink)" }}>
    <h3 className="font-semibold">{fr ? "Contrat d’architecte" : "Architect agreement"}</h3>
    <p>{fr ? "Dans Word, insérez les balises utiles à la place des valeurs. Importez le gabarit vierge du studio." :
      "Replace values with the required tags in Word and upload the blank studio template."}</p>
    <p className="break-words text-xs">{data.fields.map(k => "{{" + k + "}}").join(" · ")}</p>
    <input className="block max-w-full" type="file" accept=".docx" ref={file} onChange={e => select(!!e.target.files.length)} />
    <PrimaryBtn disabled={busy || (!selected && !data.template)} onClick={create}>
      {fr ? "Générer une nouvelle version" : "Generate a new version"}
    </PrimaryBtn>
    {data.versions.map(v => <div key={v.version} className="border-t pt-3">
      <strong>V{v.version} · {v.created.slice(0, 10)}</strong>
      {["docx", "pdf"].map(fmt => <GhostBtn key={fmt} onClick={() => download(v.version, fmt)}>{fmt.toUpperCase()}</GhostBtn>)}
      <div className="flex flex-wrap gap-2">{Object.entries(states).map(([key, name]) => {
        const event = v.events.find(e => e.state === key);
        return event ? <span key={key}>✓ {name} · {event.at.slice(0, 10)}</span> :
          <GhostBtn key={key} onClick={() => {
            if (window.confirm((fr ? "Consigner définitivement ce statut sur V" : "Record this status permanently on V") + v.version + " · " + name + " ?"))
              execute(async () => { await api.post(path + "/" + v.version + "/" + key); await refetch(); });
          }}>{name}</GhostBtn>;
      })}</div>
    </div>)}
  </fieldset>;
}
