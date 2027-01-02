import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import { useAuth } from "@/org/context/AuthContext";
import { DocumentDialog } from "@/org/components/DocumentDialog";
import { latestDocumentIds } from "@/org/lib/documentFolders";
import api from "@/org/lib/api";
import Documents from "./Documents";

jest.mock("@/org/context/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), put: jest.fn(), post: jest.fn() },
  apiError: d => d || "Erreur",
}));
jest.mock("react-router-dom", () => ({ Link: ({ to, ...props }) => <a href={to} {...props} /> }), { virtual: true });
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const plan = { id: "p", project_id: "villa", category: "plan", folder: "aps", title: "Étage" };
const card = { id: "c", project_id: "villa", category: "cin", folder: "admin", title: "Client" };
let host, root, qc;

beforeEach(() => {
  jest.resetAllMocks();
  useAuth.mockReturnValue({ user: { role: "direction" } });
  const data = {
    "/projects": [{ id: "villa", name: "Villa" }],
    "/documents": [plan, card],
    "/projects/villa/contracts": { versions: [{ version: 3, events: [{ state: "signed" }], created: "2026-12-22" }] },
    "/meetings": [
      { id: "saved", project_id: "villa", type: "visite_chantier", title: "Étude", site: { revision: 1, final: false } },
      { id: "future", project_id: "villa", type: "visite_chantier", title: "Visite à venir" },
      { id: "other", project_id: "outside", type: "visite_chantier", site: { revision: 1, final: true } },
    ],
    "/meetings/saved/site": {
      header: { title: "Étude", actions: [] }, revision: 1, final: false, points: [], checks: {}, prior: {}, follow: {},
    },
  };
  api.get.mockImplementation(async path => ({ data: data[path] }));
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
});

const byId = id => host.querySelector(`[data-testid="${id}"]`);
const tick = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 0)); });
async function render(children) {
  await act(async () => root.render(<QueryClientProvider client={qc}><LangProvider>{children}</LangProvider></QueryClientProvider>));
  await tick();
}
async function click(id) {
  await act(async () => byId(id).click());
  await tick();
}

test("ouverture d’un dossier et ajout d’un plan dans le bon projet", async () => {
  await render(<Documents embeddedProjectId="villa" />);
  expect(byId("document-card-c")).not.toBeNull();
  await click("folder-aps");
  expect(byId("document-card-c")).toBeNull();
  expect(byId("document-card-p")).not.toBeNull();
  await click("new-document-btn");
  expect(byId("document-project-select")).toBeNull();
  expect(byId("document-folder-select").value).toBe("aps");
  expect(byId("document-category-select").value).toBe("esquisse");
});

test("navigation directe vers le générateur depuis le menu Contrats", async () => {
  await render(<Documents contractsOnly />);
  expect(byId("open-project-documents").getAttribute("href")).toBe("/projects/villa?tab=contracts");
});

test("la lecture seule cache les actions d’écriture", async () => {
  useAuth.mockReturnValue({ user: { role: "viewer" } });
  await render(<Documents embeddedProjectId="villa" />);
  expect(byId("document-card-c")).not.toBeNull();
  expect(api.get).not.toHaveBeenCalledWith("/projects/villa/contracts");
  for (const id of ["new-document-btn", "move-document-c", "document-delete-c"]) expect(byId(id)).toBeNull();
});

test("une relance du téléversement conserve la fiche et sa version", async () => {
  const onCreated = jest.fn();
  api.post.mockResolvedValueOnce({ data: { ...plan, awaiting_file: true } });
  api.put.mockRejectedValueOnce(new Error("Réseau")).mockResolvedValueOnce({ data: {} });
  await render(<DocumentDialog initialTitle="Étage" defaultProject="villa" initialVersion="V2" onCreated={onCreated} />);
  const input = byId("document-file");
  const file = new File(["AC10"], "étage.dwg");
  Object.defineProperty(input, "files", { value: [file] });
  await act(async () => input.dispatchEvent(new Event("change", { bubbles: true })));
  await click("submit-document");
  expect(api.post).toHaveBeenCalledWith("/documents", expect.objectContaining({ awaiting_file: true, version: "V2", project_id: "villa" }));
  expect(host.querySelector('[role="alert"]').textContent).toContain("Fiche enregistrée");
  expect(onCreated).not.toHaveBeenCalled();
  await click("submit-document");
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.put).toHaveBeenCalledTimes(2);
  expect(api.put).toHaveBeenLastCalledWith("/documents/p/file", file, expect.anything());
  expect(onCreated).toHaveBeenCalledTimes(1);
});

test("dernière version indépendante par dossier, hors téléversements incomplets", () => {
  const ids = latestDocumentIds([plan, { ...plan, id: "exe", folder: "execution" },
    { ...plan, id: "new", created_at: "2026", awaiting_file: true }]);
  expect([...ids]).toEqual(["p", "exe"]);
});

test("les versions générées sont consultables depuis le dossier Contrats", async () => {
  await render(<Documents embeddedProjectId="villa" />);
  expect(byId("count-contracts").textContent).toBe("1");
  await click("folder-contracts");
  expect(byId("file-contract-3").textContent).toContain("Signé");
  expect(byId("file-contract-3").querySelectorAll("button")).toHaveLength(2);
  expect(byId("empty-state")).toBeNull();
  expect(host.querySelector('a[href="?tab=contracts"]')).not.toBeNull();
});

test("seuls les PV enregistrés du projet sont comptés et ouverts en lecture seule", async () => {
  await render(<Documents embeddedProjectId="villa" />);
  expect(byId("count-site").textContent).toBe("1");
  await click("folder-site");
  expect(byId("file-visit-saved").textContent).toContain("Brouillon");
  expect(byId("empty-state")).toBeNull();
  await click("read-visit-saved");
  expect(byId("site-visit").textContent).toContain("Lecture seule");
  expect(byId("site-save")).toBeNull();
  expect(byId("site-final")).toBeNull();
  expect(byId("site-phase").closest("fieldset").disabled).toBe(true);
  expect(byId("site-pdf").disabled).toBe(false);
  expect(api.get).not.toHaveBeenCalledWith("/site-templates");
});

test("le dossier chantier demande la révision affichée et ne télécharge rien en cas de conflit", async () => {
  await render(<Documents embeddedProjectId="villa" />);
  await click("folder-site");
  api.get.mockRejectedValueOnce({ response: { status: 409 } });
  const button = byId("file-visit-saved").querySelector('button[aria-label$=".pdf"]');
  await act(async () => button.click());
  expect(api.get).toHaveBeenLastCalledWith("/meetings/saved/site/pdf", { responseType: "blob", params: { revision: 1 } });
  expect(button.disabled).toBe(false);
  expect(api.put).not.toHaveBeenCalled();
});
