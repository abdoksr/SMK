import { dailyList, destination } from "@/org/lib/daily";

test("Ma journée conserve les échéances lues et distingue les tâches urgentes", () => {
  const rows = [
    { id: "past", kind: "task", day: "2026-12-22", active: true, pending: false },
    { id: "later", kind: "visit", day: "2026-12-27" },
    { id: "archived", kind: "meeting", day: "2026-12-21" },
    { id: "visit", kind: "visit", day: "2026-12-23", time: "08:00" },
    { id: "first", kind: "task", day: "2026-12-27", urgent: true },
  ];
  expect(dailyList(rows,"2026-12-23").map(r => r.id)).toEqual(["first","past","visit"]);
});
test("Une affectation arrivée à échéance ne dédouble pas la tâche", () => {
  const row = {id:"t", delegated:true, day:"2026-12-22", active:true, pending:true};
  expect(dailyList([{...row, kind:"assignment"}, {...row, kind:"assigned_due"}], "2026-12-23")).toHaveLength(1);
  expect(destination(row)).toBe("/tasks?assigned=t");
  expect(destination({id:"123",kind:"invoice"})).toBe("/finance/factures?invoice=123");
  expect(destination({kind:"issue",project_id:"v1"})).toBe("/projects/v1?tab=visits");
});
