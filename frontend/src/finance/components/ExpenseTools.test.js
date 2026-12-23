import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";
import { useAuth } from "@/finance/context/AuthContext";
import { api } from "@/finance/lib/api";
import { CATEGORIES_DEPENSES } from "@/finance/lib/format";
import { monthlyDates, PlanExpense, ExpenseCalendar, ExpenseReceipt } from "./ExpenseTools";
import Depenses from "../pages/Depenses";
import Budget from "../pages/Budget";

jest.mock("@/finance/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn(), put: jest.fn() },
  formatApiErrorDetail: text => text || "Réessayez",
}));
jest.mock("@/finance/context/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("react-router-dom", () => ({
  useLocation: () => ({ pathname: "/depenses" }),
  useSearchParams: () => [new URLSearchParams()],
  Link: ({ to, ...props }) => <a href={to} {...props} />,
}), { virtual: true });
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const source = {
  id: "d", categorie: "Rokhas", date: "2026-12-31", montant_ht: 100, tva_pct: 20,
  statut_paiement: "Payée", mode_paiement: "Virement", date_reglement: "2027-01-03",
};
const find = id => document.querySelector('[data-testid="' + id + '"]');
const click = async key => act(async () => { find(key).click(); });
const settle = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 15)); });
const input = async (key, value) => act(async () => {
  const node = find(key);
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(node, value);
  node.dispatchEvent(new Event("input", { bubbles: true }));
});
const request = "bcf2654e-8318-4415-8893-2f4c2f20e811";
let root, host, qc;
const originalCrypto = Object.getOwnPropertyDescriptor(globalThis, "crypto");
beforeEach(() => {
  jest.resetAllMocks();
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { randomUUID: () => request } });
  useAuth.mockReturnValue({ user: { role: "admin" } });
  api.get.mockImplementation(async path => ({ data: path === "/depenses" ? [source] : [] }));
  api.post.mockResolvedValue({ data: {} });
  api.put.mockResolvedValue({ data: {} });
  qc = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
  if (originalCrypto) Object.defineProperty(globalThis, "crypto", originalCrypto);
  else delete globalThis.crypto;
});
async function mount(ui) {
  await act(async () => root.render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>));
  await settle();
}

test("échéances de fin de mois, année bissextile et bornes", () => {
  expect(monthlyDates("2027-01-31", 3)).toEqual(["2027-01-31", "2027-02-28", "2027-03-31"]);
  expect(monthlyDates("2027-12-31", "3")).toEqual(["2027-12-31", "2028-01-31", "2028-02-29"]);
  expect(monthlyDates("", 1)).toEqual([]);
  expect(monthlyDates("2027-12-31", 25)).toEqual([]);
});

test("prévoir une série sans générer de charges", async () => {
  await mount(<PlanExpense row={source} />);
  await click("depenses-serie-create");
  await input("depenses-serie-debut", "2027-01-31");
  await input("depenses-serie-mois", "3");
  expect(find("depenses-serie-preview")).not.toBeNull();
  expect(api.post).not.toHaveBeenCalled();
  await click("depenses-serie-submit");
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.post).toHaveBeenCalledWith("/depense-series", {
    depense_id: source.id, request_id: request, echeances: ["2027-01-31", "2027-02-28", "2027-03-31"],
  });
});

test("confirmer une seule échéance impayée après vérification du montant", async () => {
  qc.setQueryData(["/depense-series"], [{ ...source, id: "serie", echeances: ["2027-01-31"] }]);
  await mount(<ExpenseCalendar scope={{ matches: () => true, projects: [] }} category="" />);
  await click("depenses-serie-confirm");
  expect(find("depenses-confirm-statut").value).toBe("Impayée");
  expect(find("depenses-confirm-reglement")).toBeNull();
  await input("depenses-confirm-ht", "72.34");
  expect(api.post).not.toHaveBeenCalled();
  await act(async () => {
    const save = find("depenses-serie-submit");
    save.click();
    save.click();
  });
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.post).toHaveBeenCalledWith("/depense-series/serie/confirmer", {
    echeance: "2027-01-31", depense: expect.objectContaining({
      date: "2027-01-31", statut_paiement: "Impayée", montant_ht: 72.34, date_reglement: null,
    }),
  });
});

test("contrôle du format de justificatif et envoi binaire avec nom encodé", async () => {
  qc.setQueryData(["/depenses"], [source]);
  await mount(<ExpenseReceipt row={source} />);
  const choose = async file => act(async () => {
    const picker = find("depenses-justificatif-input");
    Object.defineProperty(picker, "files", { configurable: true, value: [file] });
    picker.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await choose(new File(["test"], "test.js"));
  expect(api.post).not.toHaveBeenCalled();
  expect(toast.error).toHaveBeenCalledTimes(1);
  const file = new File(["%PDF-test"], "Reçu.pdf");
  api.post.mockResolvedValue({ data: { name: file.name, size: file.size } });
  await choose(file);
  expect(api.post).toHaveBeenCalledWith("/depenses/d/justificatif", file, {
    headers: { "Content-Type": "application/octet-stream", "X-File-Name": "Re%C3%A7u.pdf" },
  });
  expect(qc.getQueryData(["/depenses"])[0].justificatif.name).toBe(file.name);
});

test("un lecteur ne voit ni justificatif ni action de gestion des échéances", async () => {
  useAuth.mockReturnValue({ user: { role: "viewer" } });
  await mount(<Depenses />);
  expect(find("expense-settlement")).not.toBeNull();
  expect(find("depenses-justificatif-input")).toBeNull();
  expect(find("depenses-serie-create")).toBeNull();
  expect(api.get).not.toHaveBeenCalledWith("/depense-series");
  expect(find("depenses-add-btn")).toBeNull();
});

test("la modification conserve la date d'engagement et la date de règlement distinctes", async () => {
  await mount(<Depenses />);
  await click("depenses-edit-btn");
  expect(find("depenses-field-date_reglement").value).toBe("2027-01-03");
  await input("depenses-field-date_reglement", "2027-02-08");
  await click("depenses-submit-btn");
  await settle();
  expect(api.put).toHaveBeenCalledWith("/depenses/d", expect.objectContaining({
    date: "2026-12-31", date_reglement: "2027-02-08",
  }));
});

test("tous les postes budgétaires sont visibles et un brouillon survit au rafraîchissement", async () => {
  const year = new Date().getFullYear();
  const data = { ca: {}, depenses: Object.fromEntries(CATEGORIES_DEPENSES.map(cat => [cat, Array(12).fill(0)])) };
  qc.setQueryData(["/budget/" + year], data);
  api.get.mockResolvedValue({ data: null });
  await mount(<Budget />);
  expect(CATEGORIES_DEPENSES).toHaveLength(12);
  for (const cat of CATEGORIES_DEPENSES) expect(find("budget-depenses-" + cat + "-11")).not.toBeNull();
  await input("budget-depenses-Rokhas-0", "13.5");
  expect(qc.getQueryData(["/budget/" + year]).depenses.Rokhas[0]).toBe(0);
  await act(async () => { qc.setQueryData(["/budget/" + year], { ...data, annee: year }); });
  await settle();
  expect(find("budget-depenses-Rokhas-0").value).toBe("13.5");
});
