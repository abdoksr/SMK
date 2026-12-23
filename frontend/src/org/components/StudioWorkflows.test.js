import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import Contracts from "./Contracts";
import SiteVisit from "./SiteVisit";
import Meetings from "../pages/Meetings";

jest.mock("@/org/lib/api", () => ({
  __esModule: true,
  default: { get: jest.fn(), put: jest.fn(), post: jest.fn() },
  apiError: d => d || "Erreur",
}));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let root, host, qc, fixture;
const find = id => host.querySelector('[data-testid="' + id + '"]');
const phase = {
  code: "test", version: "version-test", title: "Finitions", english: "Finishes",
  points: [["during", "test_one", "Point fictif", "Sample point"]],
};
const project = { id: "villa", name: "Villa fictive", client_name: "Client A", fees_mad: "0" };
const version = { version: 1, created: "2026-01-09", values: { client: "Ancien nom" }, events: [{ state: "signed", at: "2026-01-10" }] };

beforeEach(() => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  fixture = {
    "/projects": [project], "/meetings": [],
    "/site-templates": { items: [phase], can_review: false },
    "/projects/villa/contracts": {
      fields: ["client", "titre_foncier", "honoraires"], template: false, versions: [version],
    },
    "/meetings/visit/site": {
      revision: 1, phase: phase.title, header: { title: "Visite fictive", actions: [] }, participants: "A",
      checks: { test_one: { result: "ok", note: "" } }, prior: {}, follow: {}, specialties: [phase],
      points: [["special", "test_one", "Point fictif", "Sample point"]], photos: [],
    },
  };
  api.get.mockImplementation(async url => ({ data: fixture[url] }));
});

afterEach(async () => {
  await act(async () => root.unmount());
  qc.clear();
  host.remove();
  jest.restoreAllMocks();
});

async function settle() {
  await act(async () => { await new Promise(resolve => setTimeout(resolve, 5)); });
}
async function mount(ui) {
  await act(async () => root.render(<QueryClientProvider client={qc}>
    <LangProvider>{ui}</LangProvider>
  </QueryClientProvider>));
  await settle();
}
async function click(id) {
  await act(async () => find(id).click());
  await settle();
}

test("les balises, champs absents et valeurs figées sont distingués, le scan est prérempli", async () => {
  const edit = jest.fn();
  await mount(<Contracts id="villa" project={project} onEdit={edit} />);
  expect(find("merge-value-client").textContent).toBe("Client A");
  expect(find("merge-value-titre_foncier").textContent).toBe("Non renseigné");
  expect(find("merge-value-honoraires").textContent).toBe("0");
  expect(find("contract-version-1").textContent).toContain("Ancien nom");
  expect(find("contract-1-signed")).toBeNull();
  expect(find("generate-contract").disabled).toBe(true);
  await click("edit-contract-data");
  expect(edit).toHaveBeenCalledTimes(1);
  await click("attach-contract-1");
  expect(find("document-version-input").value).toBe("V1");
  expect(find("document-category-select").value).toBe("contrat_signe");
  expect(find("document-project-select")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});

test.each([true, false])("réutilisation du gabarit avec lecteur PDF intégré = %s", async enabled => {
  const previous = Object.getOwnPropertyDescriptor(navigator, "pdfViewerEnabled");
  Object.defineProperty(navigator, "pdfViewerEnabled", { configurable: true, value: enabled });
  fixture["/projects/villa/contracts"].template = true;
  api.post.mockResolvedValueOnce({ data: { version: 2, ready: true, used: ["client"], unused: ["titre_foncier"],
    values: { client: "Client A" }, docx: "YQ==", pdf: "Yg==", ticket: "preview", expires: Date.now() / 1000 + 900 } });
  const original = window.URL;
  window.URL = class extends original {
    static createObjectURL() { return "blob:fixture"; }
    static revokeObjectURL() {}
  };
  await mount(<Contracts id="villa" project={project} onEdit={jest.fn()} />);
  await click("generate-contract");
  expect(api.post).toHaveBeenCalledWith("/projects/villa/contracts/preview", null, expect.any(Object));
  expect(find("confirm-contract").disabled).toBe(true);
  expect(find("contract-preview-pdf").download).toEqual("SMK-APERCU-V2.pdf");
  expect(!!host.querySelector("iframe")).toBe(enabled);
  expect(!!find("contract-download-help")).toBe(!enabled);
  await click("accept-contract");
  api.post.mockResolvedValueOnce({ data: { version: 2 } });
  await click("confirm-contract");
  expect(api.post).toHaveBeenLastCalledWith("/projects/villa/contracts/confirm",
    { version: 2, ticket: "preview", confirmed: true, docx: "YQ==", pdf: "Yg==", source: "" });
  expect(find("contract-review")).toBeNull();
  window.URL = original;
  if (previous) Object.defineProperty(navigator, "pdfViewerEnabled", previous);
  else delete navigator.pdfViewerEnabled;
});

test("un refus du serveur masque les valeurs de fusion et les actions", async () => {
  api.get.mockRejectedValueOnce({ response: { status: 403 } });
  await mount(<Contracts id="villa" project={project} onEdit={jest.fn()} />);
  expect(host.textContent).toContain("réservée à la direction");
  expect(find("merge-value-client")).toBeNull();
  expect(find("generate-contract")).toBeNull();
});

test("la bibliothèque des visites est consultable sans créer de PV ni autoriser une validation", async () => {
  await mount(<Meetings visitsOnly />);
  await click("open-site-library");
  await click("review-test");
  expect(host.textContent).toContain("à valider par Khaoula");
  expect(host.textContent).toContain("Point fictif");
  expect(find("approve-test")).toBeNull();
  expect(find("phase-test")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});

test("la validation requiert confirmation du compte habilité sur la version exacte", async () => {
  fixture["/site-templates"].can_review = true;
  const confirm = jest.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  api.post.mockResolvedValueOnce({ data: { items: [{ ...phase, approved_at: "2026-01-09" }], can_review: true } });
  await mount(<Meetings visitsOnly />);
  await click("open-site-library");
  await click("review-test");
  await click("approve-test");
  expect(api.post).not.toHaveBeenCalled();
  await click("approve-test");
  expect(confirm).toHaveBeenCalledTimes(2);
  expect(api.post).toHaveBeenCalledWith("/site-templates/test/approve", { confirmed: true, version: phase.version });
  expect(host.textContent).toContain("Validée par Khaoula");
});

test("les contrôles renseignés ne suffisent pas pour officialiser une checklist non validée", async () => {
  await mount(<SiteVisit id="visit" close={jest.fn()} changed={jest.fn()} />);
  expect(find("site-missing")).toBeNull();
  expect(find("site-final").disabled).toBe(true);
  expect(find("site-pdf").textContent).toContain("brouillon");
  expect(find("import-test_one")).not.toBeNull();
  expect(api.put).not.toHaveBeenCalled();
});

test("un PV validé reste lisible et verrouillé sans sélection de phases ou ajout de photos", async () => {
  Object.assign(fixture["/meetings/visit/site"], { final: true, specialties: [{ ...phase, approved_at: "2026-01-09" }] });
  await mount(<SiteVisit id="visit" close={jest.fn()} changed={jest.fn()} />);
  expect(find("site-save")).toBeNull();
  expect(find("site-final")).toBeNull();
  expect(find("site-phases")).toBeNull();
  expect(find("import-test_one")).toBeNull();
  expect(find("download-final-report").disabled).toBe(false);
  expect(find("site-phase").closest("fieldset").disabled).toBe(true);
});
