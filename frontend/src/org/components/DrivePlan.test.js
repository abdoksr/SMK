import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useAuth } from "@/org/context/AuthContext";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import DrivePlan from "./DrivePlan";

jest.mock("@/org/context/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn(), put: jest.fn() },
}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
let qc, root, host;
const find = id => host.querySelector('[data-testid="drive-plan-' + id + '"]');
const until = async predicate => {
  for (let i = 0; i < 80 && !predicate(); i++) await act(async () => { await new Promise(r => setTimeout(r, 8)); });
  expect(Boolean(predicate())).toBe(true);
};
const select = async file => act(async () => {
  const node = find("file");
  Object.defineProperty(node, "files", { value: [file], configurable: true });
  node.dispatchEvent(new Event("change", { bubbles: true }));
});
async function mount(role = "direction") {
  useAuth.mockReturnValue({ user: { role } });
  await act(async () => root.render(<QueryClientProvider client={qc}>
    <LangProvider><DrivePlan id="villa" /></LangProvider>
  </QueryClientProvider>));
}
async function open() {
  await mount();
  expect(api.get).not.toHaveBeenCalled();
  await act(async () => find("open").click());
  await until(() => find("file"));
}
beforeEach(() => {
  jest.resetAllMocks();
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  api.get.mockResolvedValue({ data: {
    category: "Villa", connected: false, configured: false,
    folders: [{ key: "aps", parent: "project", name: "02 – APS" }, { key: "dwg", parent: "aps", name: "Plans DWG" }],
    examples: [{ extension: "pln", folder: "02 – APS/" }],
  } });
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
  localStorage.clear();
});

test("la direction peut lire le classement sans Drive et vérifier un PLN en local", async () => {
  await open();
  expect(host.textContent).toContain("Plans DWG");
  expect(host.textContent).toContain("Drive non configuré");
  const local = new File(["ROF FDB demo"], "villa.PLN");
  await select(local);
  await until(() => find("digest"));
  expect(find("digest").textContent).toBe("4cbb320ce859d718f71575b648293eb8bd9d3e3666b6ebce26178dde86520859");
  expect(find("result").textContent).toContain("02 – APS/");
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(api.get.mock.calls[0][0]).toBe("/projects/villa/drive/plan");
  expect(api.post).not.toHaveBeenCalled();
  expect(api.put).not.toHaveBeenCalled();
  await act(async () => find("clear").click());
  expect(find("digest")).toBeNull();
  expect(host.textContent).not.toContain("villa.PLN");
  expect(Object.keys(localStorage)).toEqual(["smk_lang"]);
});

test("un fichier renommé, un décalage de signature et une taille excessive sont refusés", async () => {
  await open();
  for (const file of [new File(["ROF FDB demo"], "renamed.pdf"), new File(["xROF FDB sample"], "wrong.pln"),
    new File(["ROF FDB "], "header.pln"), { name: "large.pln", size: 5 * 1024 ** 3 + 1 }]) {
    await select(file);
    await until(() => host.querySelector('[role="alert"]'));
    expect(find("result")).toBeNull();
  }
  expect(host.textContent).toContain("5 Gio");
  expect(api.post).not.toHaveBeenCalled();
});

test("aucun bouton ni demande de classement pour un collaborateur", async () => {
  await mount("collaborator");
  expect(find("open")).toBeNull();
  expect(api.get).not.toHaveBeenCalled();
});
