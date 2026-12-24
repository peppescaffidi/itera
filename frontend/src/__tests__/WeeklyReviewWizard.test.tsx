import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ReviewPage from "@/app/review/page";
import { api } from "@/lib/api";
import type { WeeklyReviewOut, WeeklyReviewSnapshotOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn(),
      getGoals: vi.fn(),
      getCurrentWeeklyReview: vi.fn(),
      getWeeklyReviews: vi.fn(),
      getWeeklyReviewSnapshot: vi.fn(),
      updateWeeklyReview: vi.fn(),
      completeWeeklyReview: vi.fn(),
      generateWeeklyReviewCopilot: vi.fn(),
      quickAddTask: vi.fn(),
    },
  };
});

const mockReview: WeeklyReviewOut = {
  id: "wr-1",
  week_start_date: "2026-11-30",
  status: "in_progress",
  checklist_state: {
    email_reviewed: false,
    brain_dump_done: false,
    overdue_reviewed: false,
    inbox_planned: false,
    today_reviewed: false,
    week_reviewed: false,
    unscheduled_home_reviewed: false,
    unscheduled_projects_reviewed: false,
    waiting_for_reviewed: false,
    someday_maybe_reviewed: false,
    annual_goals_reviewed: false,
  },
  went_well: "",
  stop_doing: "",
  start_doing: "",
  weekly_goals: [],
  ai_summary: null,
  completed_at: null,
  created_at: "2026-11-30T08:00:00Z",
  updated_at: "2026-11-30T08:00:00Z",
};

const mockSnapshot: WeeklyReviewSnapshotOut = {
  review_id: "wr-1",
  week_start_date: "2026-11-30",
  overdue_tasks: [
    {
      id: "t-ov-1",
      title: "Pagare bolletta",
      description: null,
      status: "active",
      priority: 1,
      due_date: "2026-11-28",
      due_time: null,
      estimated_minutes: 10,
      area_id: null,
      project_id: null,
      goal_id: null,
      area_name: "Home",
      project_name: null,
      goal_title: null,
      postpone_count: 1,
      completed_at: null,
      created_at: "2026-11-20T00:00:00Z",
      updated_at: "2026-11-20T00:00:00Z",
    },
  ],
  inbox_tasks: [],
  today_tasks: [],
  week_tasks: [],
  unscheduled_home_tasks: [],
  unscheduled_project_tasks: [],
  waiting_for_tasks: [],
  someday_maybe_tasks: [],
  annual_goals: [],
  completed_this_week_count: 4,
  previous_week_goals: [{ id: "pg-1", text: "Chiudere M1.1", completed: true }],
};

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("WeeklyReviewWizard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue([]);
    vi.mocked(api.getGoals).mockResolvedValue([]);
    vi.mocked(api.getCurrentWeeklyReview).mockResolvedValue(mockReview);
    vi.mocked(api.getWeeklyReviews).mockResolvedValue([mockReview]);
    vi.mocked(api.getWeeklyReviewSnapshot).mockResolvedValue(mockSnapshot);
  });

  it("loads phase 1, checks email_reviewed, and captures brain dump into inbox", async () => {
    vi.mocked(api.updateWeeklyReview).mockResolvedValueOnce({
      ...mockReview,
      checklist_state: { ...mockReview.checklist_state, email_reviewed: true },
    });
    vi.mocked(api.quickAddTask).mockResolvedValueOnce({
      task: {
        id: "t-bd-1",
        title: "Comprare quaderno",
        description: null,
        status: "inbox",
        priority: 4,
        due_date: null,
        due_time: null,
        estimated_minutes: null,
        area_id: null,
        project_id: null,
        goal_id: null,
        area_name: null,
        project_name: null,
        goal_title: null,
        postpone_count: 0,
        completed_at: null,
        created_at: "2026-12-02T00:00:00Z",
        updated_at: "2026-12-02T00:00:00Z",
      },
      warnings: [],
    });

    renderWithQuery(<ReviewPage />);

    const emailCheckbox = await screen.findByRole("checkbox", {
      name: /revisionare le e-mail/i,
    });
    fireEvent.click(emailCheckbox);

    await waitFor(() => {
      expect(api.updateWeeklyReview).toHaveBeenCalledWith("wr-1", {
        checklist_state: { email_reviewed: true },
      });
    });

    const brainInput = screen.getByPlaceholderText(/brain dump/i);
    fireEvent.change(brainInput, { target: { value: "Comprare quaderno" } });
    fireEvent.submit(brainInput.closest("form")!);

    await waitFor(() => {
      expect(api.quickAddTask).toHaveBeenCalledWith("Comprare quaderno");
    });
    expect(await screen.findByText("Comprare quaderno")).toBeInTheDocument();
  });

  it("navigates to phase 2 (9 operational steps) and phase 3 (post-review & complete)", async () => {
    vi.mocked(api.updateWeeklyReview).mockResolvedValue(mockReview);
    vi.mocked(api.completeWeeklyReview).mockResolvedValueOnce({
      ...mockReview,
      status: "completed",
      completed_at: "2026-12-02T22:00:00Z",
    });

    renderWithQuery(<ReviewPage />);

    // Go to Phase 2
    const phase2Btn = await screen.findByRole("button", {
      name: /vai alla fase 2/i,
    });
    fireEvent.click(phase2Btn);

    expect(await screen.findByText("Pagare bolletta")).toBeInTheDocument();

    // Go to Phase 3
    const phase3Btn = screen.getByRole("button", {
      name: /fase 3 · post-revisione/i,
    });
    fireEvent.click(phase3Btn);

    expect(await screen.findByText(/4 attività completate/i)).toBeInTheDocument();
    expect(screen.getByText("Chiudere M1.1")).toBeInTheDocument();

    const wentWellInput = screen.getByLabelText(/cosa è andato bene/i);
    fireEvent.change(wentWellInput, { target: { value: "Ottimo focus" } });

    const completeBtn = screen.getByRole("button", {
      name: /completa revisione settimanale/i,
    });
    fireEvent.click(completeBtn);

    await waitFor(() => {
      expect(api.updateWeeklyReview).toHaveBeenCalledWith(
        "wr-1",
        expect.objectContaining({ went_well: "Ottimo focus" })
      );
      expect(api.completeWeeklyReview).toHaveBeenCalledWith("wr-1");
    });
  });

  it("generates AI Copilot draft and applies it to Phase 3 fields", async () => {
    vi.mocked(api.generateWeeklyReviewCopilot).mockResolvedValueOnce({
      review_id: "wr-1",
      summary: "Settimana produttiva con 1 task rimandato spesso.",
      went_well_draft: "Completate 4 attività chiave.",
      stop_doing_draft: "Rimandare le chiamate.",
      start_doing_draft: "Bloccare 30m al mattino.",
      suggested_weekly_goals: ["Chiudere presentazione"],
      chronic_postponed_tasks: [
        { id: "t-ov-1", title: "Pagare bolletta", postpone_count: 3 },
      ],
      provider: "ollama",
      model: "llama3.2",
    });

    renderWithQuery(<ReviewPage />);

    const phase3Btn = await screen.findByRole("button", {
      name: /fase 3 · post-revisione/i,
    });
    fireEvent.click(phase3Btn);

    fireEvent.click(
      await screen.findByRole("button", { name: /genera bozza con ai copilot/i })
    );

    expect(
      await screen.findByText(/settimana produttiva con 1 task rimandato/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/3 rinvii/i)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /applica bozze ai campi/i })
    );

    const wentWellInput = screen.getByLabelText(
      /cosa è andato bene/i
    ) as HTMLTextAreaElement;
    expect(wentWellInput.value).toBe("Completate 4 attività chiave.");
    expect(screen.getByText("Chiudere presentazione")).toBeInTheDocument();
  });

  it("renders habit adherence summary in Phase 3 retrospective when habit_summary has active habits", async () => {
    vi.mocked(api.getWeeklyReviewSnapshot).mockResolvedValueOnce({
      ...mockSnapshot,
      habit_summary: {
        week_start_date: "2026-11-30",
        week_end_date: "2026-12-06",
        active_habits_count: 2,
        overall_adherence_pct: 83.4,
        items: [
          {
            habit_id: "h-meditate",
            title: "Meditazione",
            icon: "sparkles",
            color: "#10b981",
            cadence_type: "daily",
            direction: "at_least",
            unit: null,
            completed_periods: 6,
            scheduled_periods: 7,
            week_value: 6,
            week_target: 7,
            adherence_pct: 85.7,
            status: "on_track",
            current_streak: 6,
            streak_unit: "days",
          },
          {
            habit_id: "h-workout",
            title: "Allenamento",
            icon: "dumbbell",
            color: "#f97316",
            cadence_type: "weekly",
            direction: "at_least",
            unit: "volte",
            completed_periods: 1,
            scheduled_periods: 1,
            week_value: 2,
            week_target: 3,
            adherence_pct: 66.7,
            status: "in_progress",
            current_streak: 2,
            streak_unit: "weeks",
          },
        ],
      },
    });

    renderWithQuery(<ReviewPage />);

    const phase3Btn = await screen.findByRole("button", {
      name: /fase 3 · post-revisione/i,
    });
    fireEvent.click(phase3Btn);

    expect(
      await screen.findByText(/aderenza abitudini della settimana/i)
    ).toBeInTheDocument();
    expect(screen.getByText("83%")).toBeInTheDocument();
    expect(screen.getByText("Meditazione")).toBeInTheDocument();
    expect(screen.getByText("6/7")).toBeInTheDocument();
    expect(screen.getByText("Allenamento")).toBeInTheDocument();
    expect(screen.getByText("2/3 volte")).toBeInTheDocument();
  });
});
