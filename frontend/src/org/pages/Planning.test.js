import { act } from "react";
import { createRoot } from "react-dom/client";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAgenda } from "@/org/components/Agenda";
import Planning from "./Planning";

jest.mock("@/org/context/LangContext", () => ({ useLang: () => ({ t: key => key, lang: "fr" }) }));
jest.mock("@/org/context/AuthContext", () => ({ useAuth: () => ({ user: { id: "fixture" } }) }));
jest.mock("@/org/components/TaskEditor", () => ({ TaskEditor: () => null }));
jest.mock("@/org/components/Agenda", () => ({ useAgenda: jest.fn() }));
jest.mock("@/org/components/MonthCalendar", () => ({
  MonthCalendar: ({ events, onEvent }) => <div data-testid="events">{events.map(row =>
    <button key={row.id} onClick={() => onEvent(row)}>{row.label}</button>)}</div>,
}));
jest.mock("@tanstack/react-query", () => ({ useQuery: jest.fn(), useMutation: () => ({}), useQueryClient: () => ({}) }));
jest.mock("react-router-dom", () => ({ useNavigate: jest.fn() }), { virtual: true });

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
let host, root, navigate;
const task = { id: "t", kind: "task", label: "Rappel de tâche" };
const event = { id: "sample", key: "key", kind: "issue", label: "Réserve", project_id: "A 1" };
beforeEach(() => {
  host = document.createElement("div");
  root = createRoot(host);
  navigate = jest.fn();
  useNavigate.mockReturnValue(navigate);
  useAgenda.mockReturnValue({ alerts: [event], events: [event, task], fr: true, canEdit: false });
});
afterEach(() => act(() => root.unmount()));

test("une réserve ouvre les visites de son projet depuis le rappel et le calendrier", () => {
  useQuery.mockReturnValue({ data: [{ id: "t", due_date: "2027-01-02" }] });
  act(() => root.render(<Planning />));
  const buttons = host.querySelectorAll("button");
  expect(buttons).toHaveLength(2);
  act(() => buttons.forEach(b => b.click()));
  expect(navigate.mock.calls).toEqual([["/projects/A%201?tab=visits"], ["/projects/A%201?tab=visits"]]);
});

test("une perte du flux des tâches garde les dates de l’agenda en lecture seule et permet de recharger", () => {
  const refetch = jest.fn();
  useQuery.mockReturnValue({ isError: true, refetch });
  act(() => root.render(<Planning />));
  expect(host.querySelector('[data-testid="events"]').textContent).toContain(task.label);
  act(() => host.querySelector('[data-testid="retry-planning-tasks"]').click());
  expect(refetch).toHaveBeenCalledTimes(1);
});
