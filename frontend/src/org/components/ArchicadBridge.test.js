import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useAuth } from "@/org/context/AuthContext";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import ArchicadBridge, { validReport } from "./ArchicadBridge";

jest.mock("@/org/context/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn() },
}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const report = {
  format: "smk.archicad.1", created_at: "2026-12-24T10:57:01Z", version: 28, build: 3000,
  counts: { Wall: 4, Slab: 1, Roof: 1, Beam: 2, Door: 1, Window: 3, Column: 0, Zone: 2 },
  area_m2: 0, measured_zones: 1,
};
let root, qc, host;
const find = name => host.querySelector('[data-testid="archicad-' + name + '"]');
const tick = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 18)); });

async function mount(role) {
  useAuth.mockReturnValue({ user: { role } });
  await act(async () => root.render(
    <QueryClientProvider client={qc}><LangProvider><ArchicadBridge id="p" /></LangProvider></QueryClientProvider>
  ));
}

async function choose(data) {
  await act(async () => {
    const file = { name: "private.json", size: 300, text: async () => JSON.stringify(data) };
    Object.defineProperty(find("file"), "files", { value: [file], configurable: true });
    find("file").dispatchEvent(new Event("change", { bubbles: true }));
  });
}

beforeEach(() => {
  jest.resetAllMocks();
  api.get.mockResolvedValue({ data: { items: [] } });
  api.post.mockResolvedValue({ data: { created: true } });
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  qc.clear();
});

test("partial, unavailable and invalid area values are distinct", () => {
  expect(validReport(report)).toBe(true);
  expect(validReport({ ...report, measured_zones: 0, area_m2: null })).toBe(true);
  for (const err of [null, "text", {}, { ...report, created_at: "2026-02-31T01:00:00Z" },
    { ...report, measured_zones: 0 }, { ...report, area_m2: Infinity },
    { ...report, counts: { ...report.counts, Zone: false } }, { ...report, measured_zones: 3 }]) {
    expect(validReport(err)).toBe(false);
  }
});

test("a collaborator cannot fetch or see the project inventory", async () => {
  await mount("collaborator");
  expect(find("open")).toBeNull();
  expect(api.get).not.toHaveBeenCalled();
});

test("invalid file stays local, valid report requires confirmation, failed import can retry", async () => {
  await mount("direction");
  await act(async () => find("open").click());
  for (let i = 0; i < 30 && !find("file"); i++) await tick();
  await choose({ ...report, client: "sensitive" });
  expect(find("error")).toBeTruthy();
  expect(find("preview")).toBeNull();
  await choose(report);
  expect(find("preview").textContent).toContain("1/2");
  expect(api.post).not.toHaveBeenCalled();
  api.post.mockRejectedValueOnce(new Error("temporary"));
  await act(async () => find("attach").click());
  expect(find("error")).toBeTruthy();
  expect(find("preview")).toBeTruthy();
  await act(async () => find("attach").click());
  expect(api.post).toHaveBeenLastCalledWith("/projects/p/archicad", report);
  expect(find("preview")).toBeNull();
  expect(find("status")).toBeTruthy();
});
