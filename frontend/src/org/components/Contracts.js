import { useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, Paperclip } from "lucide-react";
import { toast } from "sonner";
import api, { apiError } from "@/org/lib/api";
import { useLang } from "@/org/context/LangContext";
import { CONTRACT_CATEGORIES } from "@/org/lib/i18n";
import ContractReview, { encodedSource } from "./ContractReview";
import { DocumentDialog } from "./DocumentDialog";
import { PrimaryBtn, GhostBtn } from "./kit";

// Keep the project mapping aligned with backend/contracts.py. Only fields present
// in the uploaded template are required. The server checks them before saving.
const mergeFields = {
  client: ["client_name", "Client", "Client"],
  adresse_client: ["client_address", "Adresse du client", "Client address"],
  adresse_projet: ["address", "Adresse du terrain", "Site address"],
  titre_foncier: ["land_title", "Titre foncier", "Land title"],
  superficie_terrain: ["land_area", "Terrain (m²)", "Land area (m²)"],
  superficie_projet: ["surface", "Superficies du projet", "Project areas"],
  honoraires: ["fees_mad", "Honoraires (MAD)", "Fees (MAD)"],
  projet: ["name", "Projet", "Project"],
  reference: ["reference", "Référence", "Reference"],
  ville: ["city", "Ville", "City"],
};

function MergeValues({ values, tags, tr }) {
  async function copy(tag) {
    try {
      await navigator.clipboard.writeText(tag);
      toast.success(tr("Balise copiée", "Tag copied"));
    } catch {
      toast.error(tr("Sélectionnez la balise et copiez-la manuellement.", "Select the tag and copy it manually."));
    }
  }
  return <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
    {Object.entries(values).map(([key, value]) => {
      const tag = "{{" + key + "}}";
      const name = mergeFields[key] ? tr(mergeFields[key][1], mergeFields[key][2]) : key;
      return <div key={key} className="min-w-0">
        <dt className="text-xs" style={{ color: "var(--ink-muted)" }}>{name}</dt>
        <dd className="break-words font-medium" data-testid={"merge-value-" + key}>
          {value || <span style={{ color: "var(--org-accent)" }}>{tr("Non renseigné", "Not provided")}</span>}
        </dd>
        {tags && <dd className="flex items-center gap-2">
          <code className="select-all break-all text-xs">{tag}</code>
          <button type="button" className="rounded p-2 hover:bg-[var(--bg)]"
            aria-label={tr("Copier la balise ", "Copy tag ") + tag} onClick={() => copy(tag)}>
            <Copy size={14} />
          </button>
        </dd>}
      </div>;
    })}
  </dl>;
}

export default function Contracts({ id, project, onEdit }) {
  const { lang } = useLang();
  const tr = (a, b) => lang === "fr" ? a : b;
  const qc = useQueryClient();
  const file = useRef(null);
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState(null);
  const [selected, select] = useState(false);
  const [attachment, attach] = useState(null);
  const [failure, setFailure] = useState("");
  const [pendingCheck, setPendingCheck] = useState(null);
  const check = pendingCheck?.project === id ? pendingCheck : null;
  const path = "/projects/" + id + "/contracts";
  const { data, error, refetch } = useQuery({ queryKey: ["contracts", id],
    queryFn: async () => (await api.get(path)).data, retry: false, gcTime: 0 });
  const snapshot = JSON.stringify([id, project?.updated_at, data?.versions[0]?.version, data?.template,
    ...Object.values(mergeFields).map(([field]) => project?.[field])]);
  const preview = review?.snapshot === snapshot ? review : null;
  const states = { signed: tr("Signé", "Signed"), legalized: tr("Légalisé", "Legalized"),
    endorsed: tr("Visé par l’Ordre", "Endorsed by the Order") };

  async function execute(action) {
    setBusy(true);
    setFailure("");
    try { await action(); }
    catch (e) {
      const detail = e.response?.data?.detail;
      const status = e.response?.status;
      if (status === 409) setReview(null);
      const english = {
        409: "The preview expired or the files, project or template changed. Refresh versions and prepare a new preview.",
        422: "Check the Word template. Remove external links, dynamic fields and tracked changes.",
        413: "The template or generated documents exceed the size limit.",
        503: "PDF conversion is unavailable. Check LibreOffice and the Word template.",
      };
      setFailure(lang === "fr" && detail ? apiError(detail) :
        tr("Opération impossible. Vérifiez la connexion et actualisez les versions.", english[status] || "Check your connection and refresh versions."));
    }
    finally { setBusy(false); }
  }

  async function refresh() {
    await refetch();
    qc.invalidateQueries({ queryKey: ["direction"] });
  }

  function prepare(layout = false) {
    setReview(null);
    const upload = file.current.files[0];
    if (upload && (!/\.docx$/i.test(upload.name) || !upload.size || upload.size > 5000000)) {
      setFailure(tr("Choisissez un fichier Word .docx non vide de 5 Mo maximum.", "Choose a non-empty Word .docx file up to 5 MB."));
      return;
    }
    execute(async () => {
      const { data: report } = await api.post(path + (layout ? "/layout" : "/preview"), upload || null, { headers: { "Content-Type": "application/octet-stream" } });
      setReview({ ...report, upload, snapshot, layout });
    });
  }

  function saved(version, recovered = false) {
    setReview(null);
    if (file.current) file.current.value = "";
    select(false);
    const message = recovered
      ? tr("Version retrouvée après interruption", "Saved version found after interruption")
      : tr("Contrat généré", "Agreement generated");
    toast.success(message + " · V" + version);
  }

  // Never resend an uncertain POST. A version number alone may refer to a
  // competing confirmation. The signed preview's receipt identifies ours.
  async function reconcile(attempt) {
    const { data: latest } = await api.get(path, { timeout: 10000 });
    qc.setQueryData(["contracts", id], latest);
    qc.invalidateQueries({ queryKey: ["direction"] });
    const row = latest.versions.find(v => v.version === attempt.version);
    setPendingCheck(null);
    if (row && attempt.receipt && row.receipt === attempt.receipt) {
      saved(row.version, true);
    } else {
      setFailure(tr("Enregistrement non confirmé. Vérifiez les versions avant de préparer un nouvel aperçu.",
        "Save not confirmed. Check the version history before preparing another preview."));
    }
  }

  function confirmVersion() {
    if (!preview?.ready || preview.layout || busy || check) return;
    execute(async () => {
      const { version, ticket, docx, pdf, upload, receipt } = preview;
      const source = await encodedSource(upload);
      let result;
      try {
        result = await api.post(path + "/confirm", {
          confirmed: true, version, ticket, docx, pdf, source,
        });
      } catch (e) {
        const status = e.response?.status;
        if (status && status !== 408 && status < 500) throw e;
        const attempt = { version, receipt, project: id };
        setReview(null);
        setPendingCheck(attempt);
        await reconcile(attempt);
        return;
      }
      saved(result.data.version);
      await refresh();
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

  function record(version, key, name) {
    if (!window.confirm(tr("Consigner définitivement ce statut sur V", "Permanently record this status on V") + version + " · " + name + " ?")) return;
    execute(async () => {
      await api.post(path + "/" + version + "/" + key);
      await refresh();
    });
  }

  if (error?.response?.status === 403) return <p className="mb-4 text-sm">
    {tr("La génération des contrats est réservée à la direction.", "Only management can generate agreements.")}
  </p>;
  if (error) return <GhostBtn onClick={() => refetch()}>{tr("Recharger les contrats", "Reload agreements")}</GhostBtn>;
  if (!data || !project) return <p role="status">{tr("Chargement du contrat…", "Loading agreement…")}</p>;
  const values = Object.fromEntries(data.fields.map(key => [key, String(project[mergeFields[key]?.[0]] ?? "").trim()]));
  const empty = Object.values(values).filter(v => !v).length;
  const border = { borderColor: "var(--org-border)" };
  return <>
    <fieldset disabled={busy} className="mb-6 min-w-0 space-y-4 rounded-[10px] border p-4 text-sm"
      style={{ ...border, color: "var(--ink)", backgroundColor: "var(--surface)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold">{tr("Contrat d’architecte", "Architect agreement")}</h3>
        <GhostBtn testId="edit-contract-data" onClick={() => { setReview(null); onEdit(); }}>{tr("Modifier les données", "Edit project details")}</GhostBtn>
      </div>
      <details className="rounded-lg border p-3" style={border} open={!data.template}>
        <summary className="cursor-pointer font-medium">{tr("Données du projet et balises Word", "Project data and Word tags")}
          {empty > 0 && <span className="ml-2 text-xs" style={{ color: "var(--ink-muted)" }}>
            {empty} {tr("champ(s) vide(s)", "empty field(s)")}
          </span>}
        </summary>
        <p className="my-3 text-xs" style={{ color: "var(--ink-muted)" }}>{tr(
          "Dans une copie du gabarit Word, remplacez chaque valeur variable par sa balise. Seuls les champs utilisés doivent être renseignés.",
          "In a copy of the Word template, replace each variable value with its tag. Only fields used by the template are required."
        )}</p>
        <MergeValues values={values} tags tr={tr} />
      </details>
      <label className="block space-y-2">
        <span className="font-medium">{data.template ? tr("Gabarit du studio enregistré · Remplacement facultatif", "Saved studio template · Optional replacement") :
          tr("Importer le gabarit du studio", "Upload the studio template")} · .docx · {tr("5 Mo max.", "5 MB max.")}</span>
        <input className="block w-full text-sm" type="file" data-testid="contract-template" accept=".docx" ref={file}
          onChange={e => { setReview(null); select(!!e.target.files.length); setFailure(""); }} />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <PrimaryBtn testId="generate-contract" disabled={busy || !!check || (!selected && !data.template)} onClick={() => prepare()}>
          {tr("Analyser et prévisualiser", "Analyze and preview")} · Word &amp; PDF
        </PrimaryBtn>
        <GhostBtn testId="layout-test" disabled={busy} onClick={() => prepare(true)}>
          {selected ? tr("Tester la mise en page", "Test the layout") : tr("Essayer sans gabarit", "Try a sample template")}
        </GhostBtn>
        {selected && <GhostBtn onClick={() => { file.current.value = ""; setReview(null); select(false); setFailure(""); }}>
          {tr("Retirer la sélection", "Clear selection")}
        </GhostBtn>}
      </div>
      {busy && <p role="status">{tr("Traitement en cours…", "Processing…")}</p>}
      {preview && <ContractReview key={preview.layout ? "test" : "version"} {...{ preview, tr, busy }} onConfirm={confirmVersion} onCancel={() => setReview(null)}>
        {!preview.layout && <MergeValues values={preview.values} tr={tr} />}
      </ContractReview>}
      {check && !busy && <div role="alert" className="space-y-2 break-words" style={{ color: "var(--danger)" }}>
        <p>{tr("Connexion interrompue. Vérifiez la version avant tout nouvel envoi.",
          "Connection interrupted. Check the version before submitting again.")}</p>
        <GhostBtn testId="verify-contract" onClick={() => execute(() => reconcile(check))}>
          {tr("Vérifier l’enregistrement", "Verify save")} · V{check.version}
        </GhostBtn>
      </div>}
      {!check && failure && <div role="alert" className="space-y-2 break-words" style={{ color: "var(--danger)" }}>
        <p>{failure}</p>
        <GhostBtn onClick={() => refetch()}>{tr("Actualiser les versions", "Refresh versions")}</GhostBtn>
      </div>}
      {data.versions.length > 0 && <h4 className="font-semibold">{tr("Versions et suivi", "Versions and status")}</h4>}
      {data.versions.map(v => <section key={v.version} data-testid={"contract-version-" + v.version} className="space-y-3 border-t pt-3" style={border}>
        <div className="flex flex-wrap items-center gap-2">
          <strong className="mr-auto">V{v.version} · {v.created.slice(0, 10)}</strong>
          {["docx", "pdf"].map(fmt => <GhostBtn key={fmt} testId={"contract-" + v.version + "-" + fmt} onClick={() => download(v.version, fmt)}>
            <Download size={15} />{fmt === "docx" ? "Word" : "PDF"}
          </GhostBtn>)}
        </div>
        {v.values && <details>
          <summary className="mb-2 cursor-pointer text-xs">{tr("Données de cette version", "Data used for this version")}</summary>
          <MergeValues values={v.values} tr={tr} />
        </details>}
        <div className="flex flex-wrap items-center gap-2">{Object.entries(states).map(([key, name]) => {
          const event = v.events.find(e => e.state === key);
          return event ? <span key={key} className="text-xs" style={{ color: "var(--success)" }}>✓ {name} · {event.at.slice(0, 10)}</span> :
            <GhostBtn key={key} testId={"contract-" + v.version + "-" + key} onClick={() => record(v.version, key, name)}>{name}</GhostBtn>;
        })}</div>
        <GhostBtn testId={"attach-contract-" + v.version} onClick={() => attach(v)}>
          <Paperclip size={15} />{tr("Joindre un exemplaire", "Attach a copy")} · V{v.version}
        </GhostBtn>
      </section>)}
    </fieldset>
    {attachment && <DocumentDialog contractsOnly lockProject categories={CONTRACT_CATEGORIES} defaultProject={id}
      initialTitle={tr("Contrat d’architecte", "Architect agreement") + " · " + project.name}
      initialVersion={"V" + attachment.version} defaultCategory="contrat_signe" onClose={() => attach(null)}
      onCreated={() => { qc.invalidateQueries({ queryKey: ["documents"] }); attach(null); }} />}
  </>;
}
