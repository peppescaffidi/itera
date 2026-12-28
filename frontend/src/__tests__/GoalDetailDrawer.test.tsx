import React from "react";
import { describe, it, expect, vi, beforeAll, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { GoalDetailDrawer } from "@/components/GoalDetailDrawer";
import { api } from "@/lib/api";
import type { GoalDetailOut } from "@/lib/types";

const mockPush = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: vi.fn(),
    prefetch: vi.fn(),
  }),
}));

beforeAll(() => {
  if (!Range.prototype.getClientRects) {
    Range.prototype.getClientRects = () =>
      ({
        length: 0,
        item: () => null,
        [Symbol.iterator]: function* () {},
      }) as unknown as DOMRectList;
  }
  if (!Range.prototype.getBoundingClientRect) {
    Range.prototype.getBoundingClientRect = () =>
      ({
        x: 0,
        y: 0,
        top: 0,
        left: 0,
        bottom: 0,
        right: 0,
        width: 0,
        height: 0,
        toJSON: () => ({}),
      }) as DOMRect;
  }
});

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getGoalDetail: vi.fn(),
      updateGoal: vi.fn(),
      deleteGoal: vi.fn(),
      createTask: vi.fn(),
      completeTask: vi.fn(),
      updateTask: vi.fn(),
      getAreas: vi.fn(),
      getGoals: vi.fn(),
      getPlaces: vi.fn(),
      habits: {
        ...actual.api.habits,
        list: vi.fn(),
      },
      wiki: {
        ...actual.api.wiki,
        getTree: vi.fn(),
        getLinksByEntity: vi.fn(),
      },
    },
  };
});

const mockGoalDetail: GoalDetailOut = {
  id: "g-1",
  annual_plan_id: "ap-2026",
  quarter_id: "q-1",
  quarter_number: 1,
  area_id: "a-lavoro",
  area_name: "Lavoro",
  title: "Lanciare Personal GTD v1",
  description: "Costruire **Itera** con qualità",
  expected_outcome: "Sistema usato quotidianamente senza attrito",
  outcome_notes: "Ottimi progressi su Q1",
  goal_type: "milestone",
  priority_order: 1,
  target_value: 10,
  current_value: 4,
  unit: "milestone",
  deadline: "2026-06-30",
  smart_actions: [{ id: "sa-1", text: "Completare Step 4", completed: false }],
  status: "active",
  linked_projects_count: 1,
  linked_tasks_count: 2,
  completed_tasks_count: 1,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  linked_projects: [
    {
      id: "p-1",
      name: "Itera Core",
      area_id: "a-lavoro",
      area_name: "Lavoro",
      area_slug: "lavoro",
      status: "active",
      tasks_total: 5,
      tasks_done: 3,
    },
  ],
  linked_tasks: [
    {
      id: "t-1",
      title: "Scrivere test frontend",
      description: null,
      status: "active",
      priority: 1,
      due_date: "2026-06-15",
      due_time: null,
      estimated_minutes: 30,
      area_id: "a-lavoro",
      area_name: "Lavoro",
      project_id: "p-1",
      project_name: "Itera Core",
      goal_id: "g-1",
      goal_title: "Lanciare Personal GTD v1",
      habit_id: null,
      recurrence_rule: null,
      postpone_count: 0,
      completed_at: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
    {
      id: "t-2",
      title: "Setup backend",
      description: null,
      status: "done",
      priority: 3,
      due_date: null,
      due_time: null,
      estimated_minutes: null,
      area_id: "a-lavoro",
      area_name: "Lavoro",
      project_id: null,
      project_name: null,
      goal_id: "g-1",
      goal_title: "Lanciare Personal GTD v1",
      habit_id: null,
      recurrence_rule: null,
      postpone_count: 0,
      completed_at: "2026-01-02T00:00:00Z",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    },
  ],
  linked_habits: [
    {
      id: "h-1",
      title: "Review giornaliera",
      status: "active",
      frequency_type: "daily",
      current_streak: 7,
    },
  ],
  linked_leisure_items: [
    {
      id: "l-1",
      title: "Getting Things Done",
      category: "book",
      status: "reading",
      creator: "David Allen",
      rating: null,
    },
  ],
};

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("GoalDetailDrawer", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getGoalDetail).mockResolvedValue(mockGoalDetail);
    vi.mocked(api.getAreas).mockResolvedValue([]);
    vi.mocked(api.getGoals).mockResolvedValue([]);
    vi.mocked(api.habits.list).mockResolvedValue([]);
    vi.mocked(api.getPlaces).mockResolvedValue([]);
    vi.mocked(api.wiki.getTree).mockResolvedValue({
      today_daily_path: "daily/2026-12-28.md",
      tree: [],
      notes: [],
    });
    vi.mocked(api.wiki.getLinksByEntity).mockResolvedValue([]);
  });

  it("renders description, expected outcome, final considerations, and all linked entities", async () => {
    renderWithQuery(
      <GoalDetailDrawer goalId="g-1" onClose={vi.fn()} onEdit={vi.fn()} />
    );

    expect(
      await screen.findByRole("dialog", { name: "Lanciare Personal GTD v1" })
    ).toBeInTheDocument();

    // Markdown description, expected outcome, final considerations
    expect(screen.getByText("Itera")).toBeInTheDocument();
    expect(
      screen.getByText("Sistema usato quotidianamente senza attrito")
    ).toBeInTheDocument();
    expect(screen.getByText("Ottimi progressi su Q1")).toBeInTheDocument();

    // Linked projects, tasks, habits, leisure, wiki notes section
    expect(screen.getAllByText("Itera Core").length).toBeGreaterThan(0);
    expect(screen.getByText("3/5")).toBeInTheDocument();
    expect(screen.getByText("Scrivere test frontend")).toBeInTheDocument();
    expect(screen.getByText("Setup backend")).toBeInTheDocument();
    expect(screen.getByText("Review giornaliera")).toBeInTheDocument();
    expect(screen.getByText(/7/)).toBeInTheDocument();
    expect(screen.getByText("Getting Things Done")).toBeInTheDocument();
    expect(screen.getByText("Note Wiki collegate")).toBeInTheDocument();
  });

  it("toggles a linked task done and creates a new linked task inline", async () => {
    vi.mocked(api.completeTask).mockResolvedValueOnce({
      ...mockGoalDetail.linked_tasks[0],
      status: "done",
    });
    vi.mocked(api.createTask).mockResolvedValueOnce({
      ...mockGoalDetail.linked_tasks[0],
      id: "t-new",
      title: "Nuovo task collegato",
    });

    renderWithQuery(
      <GoalDetailDrawer goalId="g-1" onClose={vi.fn()} />
    );

    await screen.findByText("Scrivere test frontend");

    const taskCheckbox = screen.getByRole("checkbox", {
      name: /completa attività scrivere test frontend/i,
    });
    fireEvent.click(taskCheckbox);

    await waitFor(() => {
      expect(api.completeTask).toHaveBeenCalledWith("t-1");
    });

    const addInput = screen.getByPlaceholderText(
      /\+ aggiungi attività collegata/i
    );
    fireEvent.change(addInput, { target: { value: "Nuovo task collegato" } });
    fireEvent.submit(addInput.closest("form")!);

    await waitFor(() => {
      expect(api.createTask).toHaveBeenCalledWith({
        title: "Nuovo task collegato",
        goal_id: "g-1",
        status: "active",
      });
    });
  });

  it("opens TaskDetailDrawer when clicking a linked task row", async () => {
    renderWithQuery(
      <GoalDetailDrawer goalId="g-1" onClose={vi.fn()} />
    );

    const taskTitle = await screen.findByText("Scrivere test frontend");
    fireEvent.click(taskTitle);

    // TaskDetailDrawer renders the task title in an input or heading
    await waitFor(() => {
      expect(
        screen.getByDisplayValue("Scrivere test frontend")
      ).toBeInTheDocument();
    });
  });
});
