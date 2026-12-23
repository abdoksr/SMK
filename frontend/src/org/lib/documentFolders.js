// Folder IDs are the stable API values. An empty choice asks the API to classify by category.
export const FOLDERS = [
  { id: "admin", fr: "Administratif", en: "Administration", category: "plan_cadastral",
    hint: { fr: "Cadastre, titre foncier et pièces du client", en: "Cadastre, land title and client documents" } },
  { id: "contracts", fr: "Contrats d’architecte", en: "Architect agreements", category: "contrat_initial",
    hint: { fr: "Exemplaires signés, légalisés ou visés", en: "Signed, legalized or endorsed copies" } },
  { id: "aps", fr: "Avant-projet sommaire (APS)", en: "Preliminary design (APS)", category: "esquisse",
    hint: { fr: "Esquisses et plans DWG", en: "Sketches and DWG drawings" } },
  { id: "authorization", fr: "Autorisations", en: "Approvals", category: "planche_autorisation",
    hint: { fr: "Planches d’autorisation, permis et Rokhas", en: "Permit sheets, permits and Rokhas" } },
  { id: "3d", fr: "Modélisation 3D", en: "3D modeling", category: "rendu_3d",
    hint: { fr: "Maquettes et rendus", en: "Models and renderings" } },
  { id: "execution", fr: "Exécution", en: "Construction drawings", category: "plan_execution",
    hint: { fr: "Plans d’exécution, coupes et détails", en: "Working drawings, sections and details" } },
  { id: "site", fr: "Suivi de chantier", en: "Site supervision", category: "pv_chantier",
    hint: { fr: "Rapports, PV et photographies", en: "Reports, minutes and photographs" } },
  { id: "other", fr: "Autres documents", en: "Other documents", category: "courrier",
    hint: { fr: "Pièces hors catégorie", en: "Uncategorized items" } },
];

export const folderOptions = lang => FOLDERS.map(f => ({ value: f.id, label: f[lang] }));

export function latestDocumentIds(documents) {
  const bySeries = new Map();
  for (const doc of documents) {
    if (doc.awaiting_file || ["obsolete", "archive"].includes(doc.status)) continue;
    const key = JSON.stringify([doc.project_id, doc.folder, doc.category, doc.title]);
    const current = bySeries.get(key);
    if (!current || (doc.created_at || "") > (current.created_at || "")) bySeries.set(key, doc);
  }
  return new Set([...bySeries.values()].map(doc => doc.id));
}
