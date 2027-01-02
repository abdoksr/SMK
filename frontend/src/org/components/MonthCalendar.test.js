import { act } from "react";
import { createRoot } from "react-dom/client";
import { MonthCalendar } from "./MonthCalendar";
jest.mock("date-fns/locale", () => ({ fr: jest.requireActual("date-fns/locale/fr.cjs").fr, enUS: jest.requireActual("date-fns/locale/en-US.cjs").enUS }));

jest.mock("@/org/context/LangContext", () => ({ useLang: () => ({ t: key => key, lang: "fr" }) }));
jest.mock("@hello-pangea/dnd", () => ({
  DragDropContext: ({ children }) => children,
  Droppable: ({ children }) => children({}, {}),
  Draggable: ({ children }) => children({ draggableProps: {} }, {}),
}));

globalThis.IS_REACT_ACT_ENVIRONMENT = true;
let host, root;
beforeEach(() => {
  jest.useFakeTimers();
  jest.setSystemTime(new Date("2026-01-31T23:30:00Z"));
  host = document.createElement("div");
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  jest.useRealTimers();
});
const find = id => host.querySelector('[data-testid="' + id + '"]');

test("le mois initial et la date du jour suivent Casablanca, pas le fuseau du terminal", () => {
  act(() => root.render(<MonthCalendar tasks={[]} />));
  expect(host.textContent).toContain("février 2026");
  expect(find("cal-day-2026-02-01").querySelector('[aria-current="date"]')).not.toBeNull();
});

test("l’index lit chaque date une seule fois et garde l’ordre et la sélection après navigation", () => {
  const size = 500;
  let taskReads = 0, eventReads = 0;
  const tasks = Array.from({ length: size }, (_, i) => ({
    id: "task-" + i, title: "Test " + i,
    get due_date() { taskReads += 1; return i === 0 ? "2026-02-01T10:00" : "2025-01-01"; },
  }));
  const events = Array.from({ length: size }, (_, i) => ({
    key: "entry-" + i, label: "Visite " + i,
    get day() { eventReads += 1; return i < 2 ? "2026-02-01" : "2025-01-01"; },
  }));
  const onTaskClick = jest.fn(), onEvent = jest.fn();
  act(() => root.render(<MonthCalendar {...{ tasks, events, onEvent, onTaskClick }} />));
  expect({ taskReads, eventReads }).toEqual({ taskReads: size, eventReads: size });
  act(() => find("cal-next").click());
  act(() => find("cal-prev").click());
  act(() => find("cal-mode-week").click());
  expect({ taskReads, eventReads }).toEqual({ taskReads: size, eventReads: size });
  const buttons = [...find("cal-day-2026-02-01").querySelectorAll("button")];
  expect(buttons.map(b => b.textContent)).toEqual(["Visite 0", "Visite 1"]);
  act(() => buttons[1].click());
  act(() => find("cal-task-task-0").click());
  expect(onEvent.mock.calls[0][0]).toBe(events[1]);
  expect(onTaskClick.mock.calls[0][0]).toBe(tasks[0]);
  act(() => root.render(<MonthCalendar tasks={[]} events={[]} />));
  expect(find("cal-task-task-0")).toBeNull();
  expect(host.textContent).not.toContain("Visite 0");
});
