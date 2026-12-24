import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import GoalsPage from "@/app/goals/page";
import { api } from "@/lib/api";
import type { AnnualPlanOut, GoalOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn(),
      getAnnualPlan: vi.fn(),
      updateAnnualPlan: vi.fn(),
      updateQuarter: vi.fn(),
      createGoal: vi.fn(),
      updateGoal: vi.fn(),
      deleteGoal: vi.fn(),
    },
  };
});

const mockGoals: GoalOut[] = [
  {
    id: "g-1",
    annual_plan_id: "ap-2026",
    quarter_id: "q-1",
    quarter_number: 1,
    area_id: "a-lavoro",
    area_name: "Lavoro",
    title: "Lanciare Personal GTD v1",
    description: "Completare tutte le milestone",
    goal_type: "milestone",
    priority_order: 1,
    target_value: 4,
    current_value: 2,
    unit: "milestone",
    deadline: "2026-06-30",
    smart_actions: [
      { id: "sa-1", text: "Completare M1.2", completed: false },
    ],
    status: "active",
    linked_projects_count: 1,
    linked_tasks_count: 5,
    completed_tasks_count: 2,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "g-2",
    annual_plan_id: "ap-2026",
    quarter_id: null,
    quarter_number: null,
    area_id: null,
    area_name: null,
    title: "Correre 3 volte a settimana",
    description: null,
    goal_type: "habit",
    priority_order: 2,
    target_value: null,
    current_value: 0,
    unit: null,
    deadline: null,
    smart_actions: [],
    status: "active",
    linked_projects_count: 0,
    linked_tasks_count: 0,
    completed_tasks_count: 0,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const mockPlan: AnnualPlanOut = {
  id: "ap-2026",
  year: 2026,
  vision_3_5y: "Costruire sistemi solidi",
  retrospective: {
    work: "Ottimo anno",
    relationships_personal: "",
    health: "",
    finances: "",
    other: "",
  },
  money_no_object: "Viaggiare e studiare",
  principles: "Chiarezza e costanza",
  mission: "Crescere ogni giorno",
  year_title: "Anno della Costruzione",
  quarters: [
    { id: "q-1", annual_plan_id: "ap-2026", quarter_number: 1, theme: "Fondamenta", notes: null },
    { id: "q-2", annual_plan_id: "ap-2026", quarter_number: 2, theme: null, notes: null },
    { id: "q-3", annual_plan_id: "ap-2026", quarter_number: 3, theme: null, notes: null },
    { id: "q-4", annual_plan_id: "ap-2026", quarter_number: 4, theme: null, notes: null },
  ],
  goals: mockGoals,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("GoalsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue([]);
    vi.mocked(api.getAnnualPlan).mockResolvedValue(mockPlan);
  });

  it("renders year title, goal counter, and distinguishes milestone vs habit", async () => {
    renderWithQuery(<GoalsPage />);

    expect(await screen.findByText("Anno della Costruzione")).toBeInTheDocument();
    expect(screen.getByText("2 / 10 obiettivi")).toBeInTheDocument();
    expect(screen.getByText("Traguardo")).toBeInTheDocument();
    expect(screen.getByText("Abitudine")).toBeInTheDocument();
  });

  it("toggles a SMART action via PATCH /api/v1/goals/{id}", async () => {
    vi.mocked(api.updateGoal).mockResolvedValueOnce({
      ...mockGoals[0],
      smart_actions: [{ id: "sa-1", text: "Completare M1.2", completed: true }],
    });

    renderWithQuery(<GoalsPage />);

    const checkbox = await screen.findByRole("checkbox", {
      name: /completare m1\.2/i,
    });
    fireEvent.click(checkbox);

    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-1", {
        smart_actions: [{ id: "sa-1", text: "Completare M1.2", completed: true }],
      });
    });
  });

  it("creates a new goal from the modal", async () => {
    vi.mocked(api.createGoal).mockResolvedValueOnce({
      ...mockGoals[0],
      id: "g-3",
      title: "Imparare Rust",
    });

    renderWithQuery(<GoalsPage />);
    await screen.findByText("Anno della Costruzione");

    fireEvent.click(screen.getByRole("button", { name: /nuovo obiettivo/i }));

    const titleInput = screen.getByLabelText(/titolo obiettivo/i);
    fireEvent.change(titleInput, { target: { value: "Imparare Rust" } });

    const form = titleInput.closest("form")!;
    fireEvent.submit(form);

    await waitFor(() => {
      expect(api.createGoal).toHaveBeenCalledWith(
        expect.objectContaining({
          year: 2026,
          title: "Imparare Rust",
        })
      );
    });
  });
});
