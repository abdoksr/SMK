import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import { useAuth } from "@/org/context/AuthContext";
import api from "@/org/lib/api";
import ProjectFiles from "./ProjectFiles";

jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn(), put: jest.fn() },
}));
jest.mock("@/org/context/AuthContext", () => ({ useAuth: jest.fn() }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const path = "/projects/p/drive";
const find = key => document.querySelector('[data-testid="project-files-' + key + '"]');
const settle = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 15)); });
const click = async key => {
  await act(async () => find(key).click());
  await settle();
};
let data, root, host, qc;
beforeEach(() => {
  jest.resetAllMocks();
  jest.spyOn(window, "confirm").mockReturnValue(false);
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  qc = new QueryClient();
  data = { state: "ready", automatic: false, items: ["a", "b", "c"].map(id => ({
    id, name: id + ".docx", path: "Contrats/", title: id, status: id === "a" ? "copied" : "local",
  })) };
  api.get.mockImplementation(async () => ({ data }));
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
  jest.restoreAllMocks();
});
async function mount(role = "direction") {
  useAuth.mockReturnValue({ user: { role } });
  await act(async () => root.render(<QueryClientProvider client={qc}><LangProvider>
    <ProjectFiles id="p" />
  </LangProvider></QueryClientProvider>));
  expect(api.get).not.toHaveBeenCalled();
  if (role === "direction") {
    await click("open");
    await settle();
    expect(api.get).toHaveBeenCalledWith(path + "/files", expect.any(Object));
  }
}
test("No control or request for a collaborator", async () => {
  await mount("collaborator");
  expect(find("open")).toBeNull();
});
test("ZIP works without Drive or external permission", async () => {
  data.state = "disabled";
  await mount();
  expect(find("auto")).toBeNull();
  expect(find("copy")).toBeNull();
  expect(find("zip").disabled).toBe(true);
  await click("all");
  api.post.mockRejectedValue({ response: { status: 413 } });
  await click("zip");
  expect(api.post).toHaveBeenCalledWith(path + "/archive", { keys: ["a", "b", "c"] },
    expect.objectContaining({ responseType: "blob" }));
  expect(host.querySelector('[role="alert"]').textContent).toContain("100");
  expect(find("all").checked).toBe(true);
});
test("Approval is required for enabling new transfers but never for disabling them", async () => {
  await mount();
  api.put.mockImplementation(async (_, body) => { data = { ...data, automatic: body.enabled }; });
  await click("auto");
  expect(api.put).not.toHaveBeenCalled();
  window.confirm.mockReturnValueOnce(true);
  await click("auto");
  expect(find("auto").checked).toBe(true);
  await click("auto");
  expect(api.put).toHaveBeenLastCalledWith(path + "/automatic", { enabled: false }, expect.any(Object));
  expect(window.confirm).toHaveBeenCalledTimes(2);
});
test("Only unsent items are copied after explicit confirmation and a partial failure can be retried", async () => {
  await mount();
  await click("all");
  await click("copy");
  expect(api.post).not.toHaveBeenCalled();
  window.confirm.mockReturnValue(true);
  api.post.mockResolvedValueOnce({ data: { complete: true } }).mockRejectedValueOnce(new Error());
  await click("copy");
  expect(host.querySelector('[role="alert"]')).not.toBeNull();
  api.post.mockResolvedValueOnce({ data: { complete: true } });
  await click("copy");
  expect(api.post.mock.calls.map(c => c[0])).toEqual(["b", "c", "c"].map(id => path + "/files/" + id));
  expect(find("copy").disabled).toBe(true);
});
