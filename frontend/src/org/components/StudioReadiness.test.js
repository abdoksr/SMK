import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import StudioReadiness from "./StudioReadiness";

jest.mock("react-router-dom", () => ({
  Link: ({ to, children, ...props }) => <a {...props} href={to}>{children}</a>,
}), { virtual: true });
jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn(), put: jest.fn() },
}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
let qc, root, host, data;
const find = id => host.querySelector('[data-testid="studio-' + id + '"]');
async function until(predicate) {
  for (let i = 0; i < 80 && !predicate(); i++) await act(async () => { await new Promise(r => setTimeout(r, 8)); });
  expect(Boolean(predicate())).toBe(true);
}
async function mount(id) {
  await act(async () => root.render(<QueryClientProvider client={qc}>
    <LangProvider><StudioReadiness projectId={id} /></LangProvider>
  </QueryClientProvider>));
  expect(api.get).not.toHaveBeenCalled();
  await act(async () => find("readiness-open").click());
}
beforeEach(() => {
  jest.resetAllMocks();
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  data = {
    word: { saved: false }, site: { approved: 0, total: 11, reviewer: true },
    finance: { linked: true, name: true, address: false, ice: false },
    drive: { checks: {}, linked: false }, security: { available: true, recovery: true, mfa: false },
    mail: { checks: {}, body: "1 × Livraison", subject: "Studio SMK · Vos rappels", hour: "08:00:00", transport: "smtp" },
  };
  api.get.mockResolvedValue({ data });
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
  localStorage.clear();
});

test("le parcours dirige vers le projet actif et n’envoie aucun message", async () => {
  await mount("villa");
  await until(() => find("readiness"));
  expect(find("checklists").textContent).toContain("0 / 11");
  expect(find("contract-link").getAttribute("href")).toBe("/projects/villa?tab=contracts");
  expect(host.querySelector('a[href="/finance/devis"]')).toBeTruthy();
  await act(async () => find("digest-open").click());
  expect(find("digest").textContent).toContain("1 × Livraison");
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(api.get.mock.calls[0][0]).toBe("/studio/readiness");
  expect(api.post).not.toHaveBeenCalled();
  expect(api.put).not.toHaveBeenCalled();
  await act(async () => find("readiness-open").click());
  expect(find("readiness")).toBeNull();
});

test("absence de projet, de liaison ou de rappel, affichage en anglais", async () => {
  localStorage.setItem("smk_lang", "en");
  data.finance.linked = false;
  data.mail.body = "";
  await mount();
  await until(() => find("readiness"));
  expect(find("contract-link").getAttribute("href")).toBe("/projects");
  expect(host.textContent).toContain("Finance not linked");
  expect(host.textContent).not.toContain("ICE supplied");
  expect(find("digest").textContent).toContain("No reminders due");
});

test("une réponse refusée n’affiche aucun contrôle privé", async () => {
  api.get.mockRejectedValueOnce(new Error("Forbidden"));
  await mount("villa");
  await until(() => host.querySelector('[role="alert"]'));
  expect(find("readiness")).toBeNull();
  expect(find("word-tags")).toBeNull();
});
