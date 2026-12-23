import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "@/org/context/AuthContext";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import { TaskEditor } from "./TaskEditor";
import { ProjectEditor } from "./ProjectEditor";
import Tasks from "../pages/Tasks";
import Planning from "../pages/Planning";

jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), put: jest.fn(), post: jest.fn() },
  apiError: message => message,
}));
jest.mock("@/org/context/AuthContext", () => ({ useAuth: jest.fn() }));
jest.mock("react-router-dom", () => ({ useSearchParams: jest.fn(), useNavigate: () => jest.fn() }), { virtual: true });
jest.mock("date-fns/locale", () => jest.requireActual("date-fns/locale.cjs"));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let host, root, qc, fixture;
const task = {
  id: "t", title: "Esquisse", description: "Plan étage", priority: "normale",
  due_date: "2027-05-12", status: "en_cours", can_update_status: true,
};
const find = name => host.querySelector('[data-testid="' + name + '"]');
const user = role => useAuth.mockReturnValue({ user: { role, id: role, name: "Studio" } });
const settle = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 12)); });
async function mount(ui) {
  await act(async () => root.render(
    <QueryClientProvider client={qc}><LangProvider>{ui}</LangProvider></QueryClientProvider>
  ));
  await settle();
}
async function select(name, value) {
  await act(async () => {
    const field = find(name);
    field.value = value;
    field.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await settle();
}
async function click(name) {
  await act(async () => find(name).click());
  await settle();
}
beforeEach(() => {
  localStorage.setItem("smk_lang", "fr");
  jest.resetAllMocks();
  user("direction");
  useSearchParams.mockReturnValue([new URLSearchParams(), jest.fn()]);
  fixture = {
    "/task-assignees": [{ id: "m", name: "Lou", role: "collaborator" }, { id: "r", name: "Max", role: "viewer" }],
    "/contacts": [{ id: "c", name: "Lou" }], "/projects": [], "/tasks": [],
    "/assigned-tasks": [task], "/assigned-missions": [{ id: "p", name: "Villa", target_date: "2027-08-01" }],
  };
  api.get.mockImplementation(async path => ({ data: fixture[path] }));
  api.put.mockResolvedValue({ data: {} });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(async () => {
  await act(async () => root.unmount());
  qc.clear();
  host.remove();
  localStorage.removeItem("smk_lang");
});

test("direction distinguishes a contact from an account without overwriting the current task status", async () => {
  await mount(<TaskEditor task={{ ...task, responsible_id: "c" }} close={jest.fn()} />);
  const options = find("task-responsible_id").textContent;
  expect(options).toContain("Contact · Lou");
  expect(options).toContain("Compte · Lou · Collaborateur");
  expect(options).toContain("Compte · Max · Lecture seule");
  expect(find("save-task").disabled).toBe(true);
  await select("task-responsible_id", "team:m");
  expect(host.textContent).toContain("Le projet reste privé");
  await click("save-task");
  expect(api.put).toHaveBeenCalledWith("/tasks/t", { assigned_user_id: "m" });
});

test("returning to a contact issues only an explicit reassignment", async () => {
  await mount(<TaskEditor task={{ ...task, responsible_id: "m", assigned_user_id: "m" }} close={jest.fn()} />);
  expect(find("task-responsible_id").value).toBe("team:m");
  await select("task-responsible_id", "c");
  await click("save-task");
  expect(api.put).toHaveBeenCalledWith("/tasks/t", { responsible_id: "c" });
});

test("a delegated project lead replaces the manual field and shares only the selected ID", async () => {
  await mount(<ProjectEditor project={{ id: "p", name: "Villa", mission_lead: "Lou" }} close={jest.fn()} />);
  expect(find("edit-mission_lead").value).toBe("Lou");
  await select("edit-mission_user_id", "m");
  expect(find("edit-mission_lead")).toBeNull();
  await click("save-project");
  expect(api.put).toHaveBeenCalledWith("/projects/p", { mission_user_id: "m" });
});

test("a collaborator updates only the received status and sees reassignments disappear after refresh", async () => {
  user("collaborator");
  useSearchParams.mockReturnValue([new URLSearchParams("assigned=t"), jest.fn()]);
  await mount(<Tasks />);
  expect(find("received-task-t").textContent).toContain("Plan étage");
  expect(find("received-mission-p")).toBeNull();
  expect(find("received-task-t").querySelector("a")).toBeNull();
  expect(api.get.mock.calls.map(([url]) => url)).not.toContain("/task-assignees");
  fixture["/assigned-tasks"] = [];
  api.put.mockRejectedValueOnce({ response: { status: 404 } });
  await select("received-status-t", "terminee");
  expect(api.put).toHaveBeenCalledWith("/assigned-tasks/t/status", { status: "terminee" });
  expect(find("received-task-t")).toBeNull();
  expect(host.textContent).toContain("Cette affectation n’est plus disponible");
});

test("viewer has no editing controls even when a stale payload allows status updates", async () => {
  localStorage.setItem("smk_lang", "en");
  user("viewer");
  await mount(<Tasks />);
  expect(find("received-mission-p").textContent).toContain("Project lead · Villa");
  expect(find("received-mission-p").querySelector("a")).toBeNull();
  expect(find("received-status-t")).toBeNull();
  expect(find("received-task-t").textContent).toContain("Read only");
  expect(find("new-task")).toBeNull();
  expect(find("task-quick-create")).toBeNull();
});

test("a filter link cannot silently delegate a quick task", async () => {
  useSearchParams.mockReturnValue([new URLSearchParams("responsible_id=team%3Am"), jest.fn()]);
  await mount(<Tasks />);
  expect(find("filter-task-responsible").value).toBe("team:m");
  expect(api.get).toHaveBeenCalledWith("/tasks", { params: { assigned_user_id: "m" } });
  const field = find("task-quick-create");
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(field, "Plan");
    field.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await act(async () => field.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })));
  await settle();
  expect(api.post).not.toHaveBeenCalled();
  expect(find("task-responsible_id").value).toBe("team:m");
  expect(find("task-title").value).toBe("Plan");
  await click("save-task");
  expect(api.post).toHaveBeenCalledWith("/tasks", expect.objectContaining({ assigned_user_id: "m", title: "Plan" }));
  expect(api.post.mock.calls[0][1].responsible_id).toBeUndefined();
});

test("planning viewers can read task details without dragging, editing or marking the alert as read", async () => {
  user("viewer");
  const day = new Date();
  const today = [day.getFullYear(), day.getMonth() + 1, day.getDate()].map(v => String(v).padStart(2, "0")).join("-");
  fixture["/tasks"] = [{ ...task, due_date: today }];
  fixture["/agenda"] = [{ key: "alert", id: "t", day: today, title: "Confirmer", kind: "task", pending: true }];
  await mount(<Planning />);
  expect(host.textContent).toContain("Confirmer");
  expect(host.textContent).not.toContain("Marquer lu");
  expect(find("cal-task-t").textContent).toContain("Esquisse");
  expect(find("cal-task-t").hasAttribute("data-rfd-drag-handle-draggable-id")).toBe(false);
  await click("cal-task-t");
  expect(find("task-editor")).toBeNull();
  expect(api.put).not.toHaveBeenCalled();
  expect(api.post).not.toHaveBeenCalled();
});

test("a failed agenda refresh hides old assignments in planning", async () => {
  user("collaborator");
  fixture["/agenda"] = [{ key: "a", id: "t", day: "2026-12-01", kind: "assignment", delegated: true,
    title: "Plan confidentiel", pending: true }];
  await mount(<Planning />);
  expect(host.textContent).toContain("Plan confidentiel");
  api.get.mockRejectedValueOnce(new Error("offline"));
  await act(async () => { await qc.refetchQueries({ queryKey: ["agenda", "collaborator"] }); });
  await settle();
  expect(host.textContent).toContain("Rappels indisponibles");
  expect(host.textContent).not.toContain("Plan confidentiel");
});
