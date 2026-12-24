import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TaskDetailDrawer } from "@/components/TaskDetailDrawer";
import { api } from "@/lib/api";
import type { AreaWithProjects, TaskOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn(),
      getGoals: vi.fn(),
      getPlaces: vi.fn(),
      updateTask: vi.fn(),
      deleteTask: vi.fn(),
      habits: {
        ...actual.api.habits,
        list: vi.fn(),
      },
    },
  };
});

const mockAreas: AreaWithProjects[] = [
  {
    id: "a-home",
    name: "Home",
    slug: "home",
    icon: "home",
    color: "#10b981",
    sort_order: 1,
    task_count: 1,
    projects: [],
  },
];

const mockTask: TaskOut = {
  id: "t-42",
  title: "Chiamare idraulico",
  description: "Controllare perdita cucina",
  status: "inbox",
  priority: 2,
  due_date: "2026-12-05",
  due_time: "10:00",
  estimated_minutes: 15,
  area_id: "a-home",
  project_id: null,
  goal_id: null,
  area_name: "Home",
  project_name: null,
  postpone_count: 0,
  completed_at: null,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("TaskDetailDrawer", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue(mockAreas);
    vi.mocked(api.getGoals).mockResolvedValue([]);
    vi.mocked(api.getPlaces).mockResolvedValue([]);
    vi.mocked(api.habits.list).mockResolvedValue([]);
  });

  it("edits fields and saves via PATCH /api/v1/tasks/{id}", async () => {
    const onClose = vi.fn();
    vi.mocked(api.updateTask).mockResolvedValueOnce({
      ...mockTask,
      title: "Chiamare idraulico urgente",
      status: "waiting_for",
    });

    renderWithQuery(<TaskDetailDrawer task={mockTask} onClose={onClose} />);

    const titleInput = screen.getByLabelText(/titolo/i);
    fireEvent.change(titleInput, {
      target: { value: "Chiamare idraulico urgente" },
    });

    const statusSelect = screen.getByLabelText(/stato gtd/i);
    fireEvent.change(statusSelect, { target: { value: "waiting_for" } });

    const saveBtn = screen.getByRole("button", { name: /salva modifiche/i });
    fireEvent.submit(saveBtn.closest("form")!);

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith(
        "t-42",
        expect.objectContaining({
          title: "Chiamare idraulico urgente",
          status: "waiting_for",
        })
      );
    });

    await waitFor(() => {
      expect(onClose).toHaveBeenCalled();
    });
  });

  it("selects a recurrence preset and saves recurrence_rule", async () => {
    const onClose = vi.fn();
    vi.mocked(api.updateTask).mockResolvedValueOnce({
      ...mockTask,
      recurrence_rule: { frequency: "weekdays", interval: 1 },
    });

    renderWithQuery(<TaskDetailDrawer task={mockTask} onClose={onClose} />);

    const presetSelect = screen.getByLabelText(/ricorrenza/i);
    fireEvent.change(presetSelect, { target: { value: "weekdays" } });

    const saveBtn = screen.getByRole("button", { name: /salva modifiche/i });
    fireEvent.submit(saveBtn.closest("form")!);

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith(
        "t-42",
        expect.objectContaining({
          recurrence_rule: { frequency: "weekdays", interval: 1 },
        })
      );
    });
  });

  it("supports custom recurrence with interval, weekdays, and end condition", async () => {
    const onClose = vi.fn();
    vi.mocked(api.updateTask).mockResolvedValueOnce(mockTask);

    renderWithQuery(<TaskDetailDrawer task={mockTask} onClose={onClose} />);

    const presetSelect = screen.getByLabelText(/ricorrenza/i);
    fireEvent.change(presetSelect, { target: { value: "custom" } });

    const intervalInput = screen.getByLabelText(/ogni/i);
    fireEvent.change(intervalInput, { target: { value: "2" } });

    const freqSelect = screen.getByLabelText(/frequenza/i);
    fireEvent.change(freqSelect, { target: { value: "weekly" } });

    fireEvent.click(screen.getByRole("button", { name: "Lun" }));
    fireEvent.click(screen.getByRole("button", { name: "Mer" }));

    const endTypeSelect = screen.getByLabelText(/fine ricorrenza/i);
    fireEvent.change(endTypeSelect, { target: { value: "max_occurrences" } });

    const maxOccInput = screen.getByLabelText(/numero massimo/i);
    fireEvent.change(maxOccInput, { target: { value: "5" } });

    const saveBtn = screen.getByRole("button", { name: /salva modifiche/i });
    fireEvent.submit(saveBtn.closest("form")!);

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith(
        "t-42",
        expect.objectContaining({
          recurrence_rule: {
            frequency: "weekly",
            interval: 2,
            weekdays: [0, 2],
            max_occurrences: 5,
          },
        })
      );
    });
  });

  it("clears recurrence_rule to null when Nessuna is selected", async () => {
    const onClose = vi.fn();
    const recurringTask: TaskOut = {
      ...mockTask,
      recurrence_rule: {
        frequency: "daily",
        interval: 1,
        label: "Ogni giorno",
      },
    };
    vi.mocked(api.updateTask).mockResolvedValueOnce({
      ...recurringTask,
      recurrence_rule: null,
    });

    renderWithQuery(
      <TaskDetailDrawer task={recurringTask} onClose={onClose} />
    );

    const presetSelect = screen.getByLabelText(/ricorrenza/i);
    expect((presetSelect as HTMLSelectElement).value).toBe("daily");

    fireEvent.change(presetSelect, { target: { value: "none" } });

    const saveBtn = screen.getByRole("button", { name: /salva modifiche/i });
    fireEvent.submit(saveBtn.closest("form")!);

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith(
        "t-42",
        expect.objectContaining({
          recurrence_rule: null,
        })
      );
    });
  });

  it("selects and saves a linked habit_id (excluding archived habits unless already linked)", async () => {
    const onClose = vi.fn();
    vi.mocked(api.habits.list).mockResolvedValue([
      {
        id: "h-1",
        title: "Meditazione",
        description: null,
        icon: "sparkles",
        color: "#10b981",
        cadence_type: "daily",
        target_weekdays: null,
        metric_type: "boolean",
        direction: "at_least",
        target_value: 1,
        unit: null,
        status: "active",
        paused_intervals: [],
        freeze_allowance_per_month: 2,
        start_date: "2026-11-01",
        area_id: null,
        goal_id: null,
        linked_project_id: null,
        health_metric_key: null,
        sort_order: 0,
        created_at: "2026-11-01T08:00:00Z",
        updated_at: "2026-12-19T08:00:00Z",
        area_name: null,
        goal_title: null,
        linked_project_name: null,
        today_status: "pending",
        today_value: 0,
        current_period_status: "pending",
        current_period_value: 0,
        current_period_target: 1,
        current_period_progress: 0,
        current_streak: 0,
        best_streak: 0,
        streak_unit: "days",
        adherence_30d: 0,
        freezes_used_this_month: 0,
        can_freeze_previous_period: false,
        previous_missed_date: null,
        recent_history: [],
        linked_tasks_count: 0,
        today_has_task_log: false,
      },
      {
        id: "h-arch",
        title: "Abitudine archiviata",
        description: null,
        icon: "flame",
        color: "#f97316",
        cadence_type: "daily",
        target_weekdays: null,
        metric_type: "boolean",
        direction: "at_least",
        target_value: 1,
        unit: null,
        status: "archived",
        paused_intervals: [],
        freeze_allowance_per_month: 2,
        start_date: "2026-11-01",
        area_id: null,
        goal_id: null,
        linked_project_id: null,
        health_metric_key: null,
        sort_order: 1,
        created_at: "2026-11-01T08:00:00Z",
        updated_at: "2026-12-19T08:00:00Z",
        area_name: null,
        goal_title: null,
        linked_project_name: null,
        today_status: "pending",
        today_value: 0,
        current_period_status: "pending",
        current_period_value: 0,
        current_period_target: 1,
        current_period_progress: 0,
        current_streak: 0,
        best_streak: 0,
        streak_unit: "days",
        adherence_30d: 0,
        freezes_used_this_month: 0,
        can_freeze_previous_period: false,
        previous_missed_date: null,
        recent_history: [],
        linked_tasks_count: 0,
        today_has_task_log: false,
      },
    ]);
    vi.mocked(api.updateTask).mockResolvedValueOnce({
      ...mockTask,
      habit_id: "h-1",
    });

    renderWithQuery(<TaskDetailDrawer task={mockTask} onClose={onClose} />);

    await screen.findByRole("option", { name: "Meditazione" });
    expect(
      screen.queryByRole("option", { name: "Abitudine archiviata" })
    ).not.toBeInTheDocument();

    const habitSelect = screen.getByLabelText(/abitudine collegata/i);
    fireEvent.change(habitSelect, { target: { value: "h-1" } });

    const saveBtn = screen.getByRole("button", { name: /salva modifiche/i });
    fireEvent.submit(saveBtn.closest("form")!);

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith(
        "t-42",
        expect.objectContaining({
          habit_id: "h-1",
        })
      );
    });
  });
});
