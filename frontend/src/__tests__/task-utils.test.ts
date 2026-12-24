import { describe, it, expect } from "vitest";
import { compareTasks, sortTasks } from "@/utils/task-utils";
import type { TaskOut } from "@/lib/types";

function makeTask(overrides: Partial<TaskOut> = {}): TaskOut {
  return {
    id: "t-1",
    title: "Task",
    description: null,
    status: "active",
    priority: 4,
    due_date: null,
    due_time: null,
    estimated_minutes: null,
    area_id: null,
    project_id: null,
    goal_id: null,
    area_name: null,
    project_name: null,
    postpone_count: 0,
    completed_at: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

describe("task-utils sorting", () => {
  it("sorts by due_date ASC with nulls last", () => {
    const a = makeTask({ id: "no-date", due_date: null });
    const b = makeTask({ id: "later", due_date: "2026-12-10" });
    const c = makeTask({ id: "earlier", due_date: "2026-12-08" });

    const sorted = sortTasks([a, b, c]);
    expect(sorted.map((t) => t.id)).toEqual(["earlier", "later", "no-date"]);
  });

  it("sorts by due_time ASC with nulls last when due_date is equal (before priority and estimated_minutes)", () => {
    const noTimeP3 = makeTask({
      id: "no-time-p3",
      due_date: "2026-12-08",
      due_time: null,
      priority: 3,
    });
    const noTimeP1 = makeTask({
      id: "no-time-p1",
      due_date: "2026-12-08",
      due_time: null,
      priority: 1,
    });
    const t2330P3 = makeTask({
      id: "t2330-p3",
      due_date: "2026-12-08",
      due_time: "23:30",
      priority: 3,
    });
    const t2300P1 = makeTask({
      id: "t2300-p1",
      due_date: "2026-12-08",
      due_time: "23:00",
      priority: 1,
    });
    const t1430P2 = makeTask({
      id: "t1430-p2",
      due_date: "2026-12-08",
      due_time: "14:30",
      priority: 2,
    });
    const t1000P1 = makeTask({
      id: "t1000-p1",
      due_date: "2026-12-08",
      due_time: "10:00",
      priority: 1,
    });

    const sorted = sortTasks([
      noTimeP3,
      t2330P3,
      t1430P2,
      noTimeP1,
      t2300P1,
      t1000P1,
    ]);
    expect(sorted.map((t) => t.id)).toEqual([
      "t1000-p1",
      "t1430-p2",
      "t2300-p1",
      "t2330-p3",
      "no-time-p1",
      "no-time-p3",
    ]);
  });

  it("sorts by priority ASC (1..4) when due_date and due_time are equal", () => {
    const p4 = makeTask({ id: "p4", due_date: "2026-12-08", due_time: "09:00", priority: 4 });
    const p1 = makeTask({ id: "p1", due_date: "2026-12-08", due_time: "09:00", priority: 1 });
    const p2 = makeTask({ id: "p2", due_date: "2026-12-08", due_time: "09:00", priority: 2 });

    const sorted = sortTasks([p4, p2, p1]);
    expect(sorted.map((t) => t.id)).toEqual(["p1", "p2", "p4"]);
  });

  it("sorts by estimated_minutes ASC with nulls last when due_date, due_time, and priority are equal", () => {
    const noEst = makeTask({
      id: "no-est",
      due_date: "2026-12-08",
      due_time: "09:00",
      priority: 2,
      estimated_minutes: null,
    });
    const est60 = makeTask({
      id: "est-60",
      due_date: "2026-12-08",
      due_time: "09:00",
      priority: 2,
      estimated_minutes: 60,
    });
    const est15 = makeTask({
      id: "est-15",
      due_date: "2026-12-08",
      due_time: "09:00",
      priority: 2,
      estimated_minutes: 15,
    });

    const sorted = sortTasks([noEst, est60, est15]);
    expect(sorted.map((t) => t.id)).toEqual(["est-15", "est-60", "no-est"]);
  });

  it("sorts by created_at DESC as final tie-breaker", () => {
    const older = makeTask({
      id: "older",
      created_at: "2026-12-01T08:00:00Z",
    });
    const newer = makeTask({
      id: "newer",
      created_at: "2026-12-02T08:00:00Z",
    });

    expect(compareTasks(newer, older)).toBeLessThan(0);
    const sorted = sortTasks([older, newer]);
    expect(sorted.map((t) => t.id)).toEqual(["newer", "older"]);
  });

  it("does not mutate the input array", () => {
    const input = [
      makeTask({ id: "b", priority: 3 }),
      makeTask({ id: "a", priority: 1 }),
    ];
    const sorted = sortTasks(input);
    expect(input.map((t) => t.id)).toEqual(["b", "a"]);
    expect(sorted.map((t) => t.id)).toEqual(["a", "b"]);
  });
});
