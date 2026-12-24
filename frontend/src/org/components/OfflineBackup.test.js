import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import OfflineBackup from "./OfflineBackup";

jest.mock("@/org/lib/api", () => ({ __esModule: true, default: { get: jest.fn(), post: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
let root, host, qc, data;
const find = key => host.querySelector('[data-testid="offline-' + key + '"]');
const click = async key => act(async () => find(key).click());
async function mount() {
  await act(async () => root.render(<QueryClientProvider client={qc}>
    <LangProvider><OfflineBackup /></LangProvider>
  </QueryClientProvider>));
  expect(api.get).not.toHaveBeenCalled();
  await click("open");
  for (let i = 0; i < 50 && !find("list"); i++) await act(async () => { await new Promise(r => setTimeout(r, 8)); });
  expect(find("list")).toBeTruthy();
  expect(api.get.mock.calls[0][0]).toBe("/studio/archives");
}
async function fill(id, value) {
  const element = find(id);
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(element, value);
    element.dispatchEvent(new Event("input", { bubbles: true }));
  });
}
beforeEach(() => {
  jest.resetAllMocks();
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  data = { items: [{ day: "2026-12-24", bytes: 100 }], offsite: { enabled: false, last: null } };
  api.get.mockResolvedValue({ data });
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
  sessionStorage.clear();
  localStorage.clear();
});

test("sans session Finance, aucun téléchargement ni champ de confirmation", async () => {
  await mount();
  expect(find("choice").value).toBe("2026-12-24");
  expect(find("password")).toBeNull();
  expect(host.querySelector('a[href="/finance"]')).toBeTruthy();
  expect(api.post).not.toHaveBeenCalled();
});

test("aucun export automatique quand la liste est vide", async () => {
  data.items = [];
  sessionStorage.setItem("smk_finance_token", "fixture");
  await mount();
  expect(host.textContent).toContain("Aucune archive vérifiée disponible");
  expect(find("export")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});

test("un échec efface les preuves et ne reflète pas les secrets", async () => {
  sessionStorage.setItem("smk_finance_token", "fixture");
  api.post.mockRejectedValueOnce({ response: { status: 403, data: "private" } });
  await mount();
  await fill("password", "private");
  await fill("otp", "123456");
  await click("confirm");
  expect(api.post).not.toHaveBeenCalled();
  await click("export");
  expect(api.post.mock.calls[0][0]).toBe("/studio/archives/2026-12-24");
  expect(api.post.mock.calls[0][1].confirmed).toBe(true);
  expect(find("password").value).toBe("");
  expect(find("otp").value).toBe("");
  expect(find("confirm").checked).toBe(false);
  expect(host.querySelector('[role="alert"]')).toBeTruthy();
  expect(host.textContent).not.toContain("private");
  expect(host.textContent).not.toContain("fixture");
});
