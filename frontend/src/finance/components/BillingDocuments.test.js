import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "@/finance/context/AuthContext";
import { api } from "@/finance/lib/api";
import { availableCents, paymentError } from "@/finance/lib/payments";
import { toast } from "sonner";
import Devis from "../pages/Devis";
import Factures from "../pages/Factures";
import Paiements from "../pages/Paiements";

jest.mock("@/finance/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn(), put: jest.fn() },
  formatApiErrorDetail: text => text || "Réessayez",
}));
jest.mock("@/finance/context/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("react-router-dom", () => ({
  useLocation: () => ({ pathname: "/devis" }),
  useSearchParams: jest.fn(),
  useNavigate: jest.fn(),
  Link: ({ to, ...props }) => <a href={to} {...props} />,
}), { virtual: true });
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const quote = {
  id: "d", numero: "DEV-2026-001", date: "2026-01-01", project_id: "p", project_nom: "Villa",
  client_id: "c", client_nom: "Client fictif", objet: "Visite", statut: "En attente",
  montant_ht: 100, tva_pct: 20, montant_ttc: 120, revision: 3,
};
const invoice = {
  id: "f", numero: "FA-2026-001", devis_id: "d", devis_numero: quote.numero, project_id: "p",
  montant_ttc: 120, montant_encaisse: 0, solde_du: 120, client_nom: quote.client_nom,
};
const find = key => document.querySelector('[data-testid="' + key + '"]');
const click = async key => act(async () => { find(key).click(); });
const settle = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 12)); });
const setInput = async (key, value) => act(async () => {
  const field = find(key);
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(field, value);
  field.dispatchEvent(new Event("input", { bubbles: true }));
});
let host, root, qc, fixture, navigate;
beforeEach(() => {
  jest.resetAllMocks();
  navigate = jest.fn();
  useNavigate.mockReturnValue(navigate);
  useSearchParams.mockReturnValue([new URLSearchParams()]);
  useAuth.mockReturnValue({ user: { role: "admin" } });
  fixture = {
    "/projects": [{ id: "p", nom: "Villa" }], "/clients": [],
    "/devis": [quote], "/factures": [invoice], "/paiements": [],
  };
  api.get.mockImplementation(async path => ({ data: fixture[path] }));
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
  jest.restoreAllMocks();
});
async function mount(ui) {
  await act(async () => root.render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>));
  await settle();
}

test("confirmation explicite, date choisie, bonne révision, un seul envoi et accès à la facture", async () => {
  let finish;
  api.post.mockImplementation(() => new Promise(resolve => { finish = resolve; }));
  await mount(<Devis />);
  await click("devis-convert-btn");
  expect(api.post).not.toHaveBeenCalled();
  const summary = find("conversion-confirm").closest('[role="dialog"]').textContent;
  for (const text of ["120,00", "En attente", "Client fictif", "Villa", "Visite"]) expect(summary).toContain(text);
  await setInput("conversion-emission", "2026-02-01");
  await setInput("conversion-echeance", "2026-02-28");
  await act(async () => {
    const btn = find("conversion-confirm");
    btn.click();
    btn.click();
  });
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.post).toHaveBeenCalledWith("/devis/d/convertir", {
    date_emission: "2026-02-01", date_echeance: "2026-02-28", revision: 3,
  });
  expect(find("conversion-confirm").disabled).toBe(true);
  await act(async () => finish({ data: invoice }));
  expect(navigate).toHaveBeenCalledWith("/factures?project=p&invoice=f");
});

test("une conversion refusée laisse l’erreur visible, sans changer de page", async () => {
  api.post.mockRejectedValueOnce({ response: { status: 409, data: { detail: "Devis modifié" } } });
  await mount(<Devis />);
  await click("devis-convert-btn");
  await click("conversion-confirm");
  expect(document.querySelector('[role="alert"]').textContent).toBe("Devis modifié");
  expect(navigate).not.toHaveBeenCalled();
  expect(find("conversion-confirm").disabled).toBe(false);
});

test("devis déjà facturé, accès direct sans suppression ni nouvelle conversion", async () => {
  fixture["/devis"] = [{ ...quote, facture_id: "f", facture_numero: invoice.numero }];
  await mount(<Devis />);
  expect(find("devis-invoice-link").getAttribute("href")).toBe("/factures?project=p&invoice=f");
  for (const id of ["devis-convert-btn", "devis-edit-btn", "devis-delete-btn"]) expect(find(id)).toBeNull();
});

test("factures liées ou encaissées protégées, échéance d’un centime toujours payable", async () => {
  fixture["/factures"] = [invoice, { id: "f2", montant_encaisse: 12, solde_du: 0.01 }];
  await mount(<Factures />);
  expect(find("factures-delete-btn")).toBeNull();
  expect(find("factures-edit-btn")).toBeNull();
  expect(document.querySelectorAll('[data-testid="invoice-payment-link"]')).toHaveLength(2);
});

test("lien sur une facture masquant les autres factures du même projet", async () => {
  useSearchParams.mockReturnValue([new URLSearchParams("project=p&invoice=f")]);
  fixture["/factures"].push({ ...invoice, id: "f2", numero: "FA-2026-002" });
  await mount(<Factures />);
  expect(document.querySelectorAll('[data-testid="factures-row"]')).toHaveLength(1);
  expect(find("factures-row").textContent).toContain("FA-2026-001");
  expect(find("factures-row").textContent).toContain("DEV-2026-001");
});

test.each([["devis", <Devis />, "d"], ["factures", <Factures />, "f"]])("PDF en lecture seule pour %s", async (kind, ui, id) => {
  useAuth.mockReturnValue({ user: { role: "viewer" } });
  await mount(ui);
  for (const key of [kind + "-add-btn", "devis-convert-btn", kind + "-delete-btn", "invoice-payment-link", "studio-issuer-open"]) expect(find(key)).toBeNull();
  const blob = new Blob(["%PDF"], { type: "application/pdf" });
  api.get.mockResolvedValueOnce({ data: blob });
  URL.createObjectURL = jest.fn().mockReturnValue("blob:test");
  URL.revokeObjectURL = jest.fn();
  const clickLink = jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  await click(kind + "-pdf-btn");
  expect(api.get).toHaveBeenCalledWith("/" + kind + "/" + id + "/pdf", { responseType: "blob" });
  expect(URL.createObjectURL).toHaveBeenCalledWith(blob);
  expect(clickLink).toHaveBeenCalledTimes(1);
  expect(clickLink.mock.instances[0].download).toBe((kind === "devis" ? quote.numero : invoice.numero) + ".pdf");
});

test("un échec PDF est signalé, sans fichier corrompu", async () => {
  await mount(<Devis />);
  api.get.mockResolvedValueOnce({ data: new Blob(["Erreur"], { type: "text/html" }) });
  await click("devis-pdf-btn");
  expect(toast.error).toHaveBeenCalled();
  expect(find("devis-pdf-btn").disabled).toBe(false);
});

test("paiements vérifiés en centimes, le montant précédent ne s’ajoute qu’à sa propre facture", () => {
  const remaining = { id: "a", solde_du: 0.1 };
  const original = { facture_id: "a", montant: 0.2 };
  expect(availableCents(remaining, original)).toBe(30);
  expect(paymentError(remaining, "0.30", original)).toBe("");
  expect(paymentError(remaining, "0.31", original)).toMatch(/dépasse/);
  expect(paymentError({ id: "b", solde_du: 0.1 }, "0.11", original)).toMatch(/dépasse/);
  expect(paymentError({ id: "c", solde_du: 0 }, 0.01)).toMatch(/réglée/);
  expect(paymentError(null, 1)).toMatch(/existante/);
  for (const bad of ["", 0, -2, 0.001, Infinity, "NaN", "0.305"]) expect(paymentError(remaining, bad)).toBeTruthy();
});

test("même identifiant après une coupure et aucune requête pour un dépassement", async () => {
  Object.defineProperty(window, "crypto", { configurable: true, value: { randomUUID: jest.fn(() => "id-essai") } });
  useSearchParams.mockReturnValue([new URLSearchParams("invoice=f")]);
  api.post.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce({ data: {} });
  await mount(<Paiements />);
  await click("paiements-add-btn");
  await setInput("paiements-field-date", "2026-02-01");
  await setInput("paiements-field-montant", "120.01");
  await click("paiements-submit-btn");
  expect(find("paiements-form-error").textContent).toMatch(/dépasse/);
  expect(api.post).not.toHaveBeenCalled();
  await setInput("paiements-field-montant", "120.00");
  await click("paiements-submit-btn");
  await settle();
  await click("paiements-submit-btn");
  expect(api.post).toHaveBeenCalledTimes(2);
  expect(api.post.mock.calls.map(call => call[1].request_id)).toEqual(["id-essai", "id-essai"]);
});

test.each([<Devis />, <Factures />])("l’émetteur se charge à la demande, sans écraser les zéros de l’ICE · écran %#", async ui => {
  fixture["/studio-emetteur"] = { adresse: "Adresse de test", ice: "000X" };
  await mount(ui);
  expect(api.get.mock.calls.some(([path]) => path === "/studio-emetteur")).toBe(false);
  await click("studio-issuer-open");
  await settle();
  expect(find("studio-issuer-address").value).toBe("Adresse de test");
  expect(find("studio-issuer-address").maxLength).toBe(400);
  expect(find("studio-issuer-ice").value).toBe("000X");
  expect(find("studio-issuer-ice").maxLength).toBe(40);
  await setInput("studio-issuer-ice", "000Y");
  find("studio-issuer-address").value = " Adresse modifiée ";
  await click("studio-issuer-save");
  expect(api.put).toHaveBeenCalledWith("/studio-emetteur", { adresse: "Adresse modifiée", ice: "000Y" });
  expect(find("studio-issuer-save")).toBeNull();
});

test("coordonnées facultatives, saisie conservée si l’enregistrement échoue", async () => {
  fixture["/studio-emetteur"] = { adresse: "", ice: "" };
  api.put.mockRejectedValueOnce({ response: { data: { detail: "Réessayez" } } });
  await mount(<Devis />);
  await click("studio-issuer-open");
  await settle();
  await setInput("studio-issuer-ice", "000Z");
  await click("studio-issuer-save");
  expect(document.querySelector('[role="alert"]').textContent).toBe("Réessayez");
  expect(find("studio-issuer-ice").value).toBe("000Z");
  await setInput("studio-issuer-ice", "");
  await click("studio-issuer-save");
  expect(api.put).toHaveBeenLastCalledWith("/studio-emetteur", { adresse: "", ice: "" });
});

test.each([
  ["devis", <Devis />, "date"],
  ["factures", <Factures />, "date_emission"],
])("%s manuel conserve son identifiant après une réponse perdue", async (key, ui, date) => {
  const requestId = "3804d63d-b850-4c06-bc4c-f1176ab1ba85";
  const randomUUID = jest.fn(() => requestId);
  Object.defineProperty(window, "crypto", { configurable: true, value: { randomUUID } });
  fixture["/projects"][0].client_id = "c";
  fixture["/honoraires/p"] = [];
  fixture["/clients"] = [{ id: "c", raison_sociale: "Client fictif" }];
  useSearchParams.mockReturnValue([new URLSearchParams("project=p")]);
  api.post.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce({ data: {} });
  await mount(ui);
  await click(key+"-add-btn");
  await setInput(key+"-field-"+date, "2026-03-19");
  await setInput(key+"-field-montant_ht", "101.13");
  await click(key+"-submit-btn");
  await settle();
  await click(key+"-submit-btn");
  expect(api.post).toHaveBeenCalledTimes(2);
  expect(randomUUID).toHaveBeenCalledTimes(1);
  expect(api.post.mock.calls.map(([url, payload]) => [url, payload.request_id])).toEqual([
    ["/"+key, requestId], ["/"+key, requestId],
  ]);
});
