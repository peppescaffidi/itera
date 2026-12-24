import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TaskRow } from "@/components/TaskRow";
import { api } from "@/lib/api";
import type { TaskOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      completeTask: vi.fn(),
      updateTask: vi.fn(),
      deleteTask: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const baseTask: TaskOut = {
  id: "t-1",
  title: "Preparare presentazione",
  description: null,
  status: "active",
  priority: 1,
  due_date: "2020-01-01", // overdue
  due_time: null,
  estimated_minutes: 30,
  area_id: "a-1",
  project_id: "p-1",
  goal_id: null,
  area_name: "Lavoro",
  project_name: "Q1",
  postpone_count: 0,
  completed_at: null,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("TaskRow", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders title, priority checkbox color, overdue styling, project chip, and duration", () => {
    renderWithQuery(<TaskRow task={baseTask} onSelect={vi.fn()} />);

    expect(screen.getByText("Preparare presentazione")).toBeInTheDocument();
    expect(screen.getByText("~30m")).toBeInTheDocument();
    expect(screen.getByText("Lavoro / Q1")).toBeInTheDocument();

    const checkbox = screen.getByRole("button", { name: /completa attività/i });
    expect(checkbox.className).toContain("border-red-500");

    const dueBadge = screen.getByTestId("task-due-badge");
    expect(dueBadge.className).toContain("text-red-600");
  });

  it("toggles completion when checkbox is clicked", async () => {
    vi.mocked(api.completeTask).mockResolvedValueOnce({
      ...baseTask,
      status: "done",
    });

    renderWithQuery(<TaskRow task={baseTask} onSelect={vi.fn()} />);
    const checkbox = screen.getByRole("button", { name: /completa attività/i });
    fireEvent.click(checkbox);

    await waitFor(() => {
      expect(api.completeTask).toHaveBeenCalledWith("t-1");
    });
  });

  it("deletes task when delete action is clicked", async () => {
    vi.mocked(api.deleteTask).mockResolvedValueOnce(undefined);

    renderWithQuery(<TaskRow task={baseTask} onSelect={vi.fn()} />);
    const deleteBtn = screen.getByRole("button", { name: /elimina attività/i });
    fireEvent.click(deleteBtn);

    await waitFor(() => {
      expect(api.deleteTask).toHaveBeenCalledWith("t-1");
    });
  });

  it("calls onSelect when task body is clicked", () => {
    const onSelect = vi.fn();
    renderWithQuery(<TaskRow task={baseTask} onSelect={onSelect} />);
    fireEvent.click(screen.getByText("Preparare presentazione"));
    expect(onSelect).toHaveBeenCalledWith(baseTask);
  });

  it("renders recurrence badge when task has recurrence_rule", () => {
    const recurringTask: TaskOut = {
      ...baseTask,
      recurrence_rule: {
        frequency: "weekly",
        interval: 1,
        weekdays: [0],
        label: "Ogni lunedì",
      },
    };
    renderWithQuery(<TaskRow task={recurringTask} onSelect={vi.fn()} />);

    const badge = screen.getByTestId("task-recurrence-badge");
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveTextContent("Ogni lunedì");
  });

  it("shows obsolete next occurrence prompt on uncomplete and deletes or dismisses it", async () => {
    const doneTask: TaskOut = {
      ...baseTask,
      status: "done",
      recurrence_rule: {
        frequency: "daily",
        interval: 1,
        label: "Ogni giorno",
      },
    };

    vi.mocked(api.completeTask).mockResolvedValueOnce({
      ...doneTask,
      status: "active",
      obsolete_next_task_id: "t-next-99",
    });
    vi.mocked(api.deleteTask).mockResolvedValueOnce(undefined);

    renderWithQuery(<TaskRow task={doneTask} onSelect={vi.fn()} />);
    const checkbox = screen.getByRole("button", { name: /riapri attività/i });
    fireEvent.click(checkbox);

    expect(
      await screen.findByText(/occorrenza successiva presente/i)
    ).toBeInTheDocument();

    const deleteNextBtn = screen.getByRole("button", { name: /^elimina$/i });
    fireEvent.click(deleteNextBtn);

    await waitFor(() => {
      expect(api.deleteTask).toHaveBeenCalledWith("t-next-99");
    });

    await waitFor(() => {
      expect(
        screen.queryByText(/occorrenza successiva presente/i)
      ).not.toBeInTheDocument();
    });
  });

  it("dismisses obsolete next occurrence prompt when Ignora is clicked", async () => {
    const doneTask: TaskOut = {
      ...baseTask,
      status: "done",
    };

    vi.mocked(api.completeTask).mockResolvedValueOnce({
      ...doneTask,
      status: "active",
      obsolete_next_task_id: "t-next-100",
    });

    renderWithQuery(<TaskRow task={doneTask} onSelect={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: /riapri attività/i }));

    expect(
      await screen.findByText(/occorrenza successiva presente/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /ignora/i }));

    expect(
      screen.queryByText(/occorrenza successiva presente/i)
    ).not.toBeInTheDocument();
    expect(api.deleteTask).not.toHaveBeenCalled();
  });

  it("renders habit badge when task.habit_title is present", () => {
    const habitTask: TaskOut = {
      ...baseTask,
      habit_id: "h-1",
      habit_title: "Allenamento",
      habit_icon: "dumbbell",
      habit_color: "#f97316",
    };

    renderWithQuery(<TaskRow task={habitTask} onSelect={vi.fn()} />);

    const badge = screen.getByTestId("task-habit-badge");
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveTextContent("Allenamento");
  });
});
