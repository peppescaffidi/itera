import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { WeeklyReviewHistory } from "@/components/WeeklyReviewHistory";
import { api } from "@/lib/api";
import type { WeeklyReviewOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getWeeklyReviews: vi.fn(),
      patchWeeklyReviewGoal: vi.fn(),
    },
  };
});

const completedReview: WeeklyReviewOut = {
  id: "wr-2",
  week_start_date: "2026-12-21",
  status: "completed",
  checklist_state: {
    email_reviewed: true,
    brain_dump_done: true,
    overdue_reviewed: true,
    inbox_planned: true,
    today_reviewed: true,
    week_reviewed: true,
    unscheduled_home_reviewed: true,
    unscheduled_projects_reviewed: true,
    waiting_for_reviewed: true,
    someday_maybe_reviewed: true,
    annual_goals_reviewed: true,
  },
  went_well: "Ottima settimana",
  stop_doing: null,
  start_doing: null,
  weekly_goals: [
    {
      id: "g-1",
      text: "Completare task A",
      completed: true,
      notes: "Fatto martedì",
    },
    {
      id: "g-2",
      text: "Preparare demo",
      completed: false,
      notes: null,
    },
  ],
  ai_summary: null,
  completed_at: "2026-12-27T18:00:00Z",
  created_at: "2026-12-21T08:00:00Z",
  updated_at: "2026-12-27T18:00:00Z",
};

const inProgressReview: WeeklyReviewOut = {
  ...completedReview,
  id: "wr-1",
  week_start_date: "2026-12-07",
  status: "in_progress",
  weekly_goals: [],
  went_well: null,
  completed_at: null,
};

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("WeeklyReviewHistory", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getWeeklyReviews).mockResolvedValue([
      completedReview,
      inProgressReview,
    ]);
  });

  it("renders recent missing weeks up to 8 weeks back and triggers onStartPastReview", async () => {
    const onStartPastReview = vi.fn();

    renderWithQuery(
      <WeeklyReviewHistory
        currentWeekStartDate="2026-12-28"
        onStartPastReview={onStartPastReview}
      />
    );

    expect(
      await screen.findByText(/Settimane recenti da compilare/i)
    ).toBeInTheDocument();

    // 2026-12-21 and 2026-12-07 exist; 2026-12-14 is missing
    expect(screen.getByText(/2026-12-14/)).toBeInTheDocument();
    // 8 weeks before 2026-12-28 goes back to 2026-11-02 (8 weeks: 12-21, 12-14, 12-07, 11-30, 11-23, 11-16, 11-09, 11-02)
    expect(screen.getByText(/2026-11-02/)).toBeInTheDocument();
    expect(screen.queryByText(/2026-10-26/)).not.toBeInTheDocument();

    const compileButtons = screen.getAllByRole("button", {
      name: /Compila review/i,
    });
    expect(compileButtons).toHaveLength(6);

    fireEvent.click(compileButtons[0]);
    expect(onStartPastReview).toHaveBeenCalledWith("2026-12-14");
  });

  it("supports picking an arbitrary past date with max set to Sunday before currentWeekStart", async () => {
    const onStartPastReview = vi.fn();

    renderWithQuery(
      <WeeklyReviewHistory
        currentWeekStartDate="2026-12-28"
        onStartPastReview={onStartPastReview}
      />
    );

    const dateInput = await screen.findByLabelText(
      /Compila un'altra settimana passata/i
    );
    expect(dateInput).toHaveAttribute("max", "2026-12-27");

    fireEvent.change(dateInput, { target: { value: "2026-10-15" } });
    const openBtn = screen.getByRole("button", { name: /Apri review/i });
    fireEvent.click(openBtn);

    expect(onStartPastReview).toHaveBeenCalledWith("2026-10-15");
  });

  it("renders Modifica/Riprendi buttons on existing reviews and stops propagation", async () => {
    const onEditReview = vi.fn();

    renderWithQuery(
      <WeeklyReviewHistory
        currentWeekStartDate="2026-12-28"
        onEditReview={onEditReview}
      />
    );

    const modificaBtn = await screen.findByRole("button", { name: /Modifica/i });
    const riprendiBtn = screen.getByRole("button", { name: /Riprendi/i });

    fireEvent.click(modificaBtn);
    expect(onEditReview).toHaveBeenCalledWith(completedReview);
    // Should not have expanded the accordion
    expect(screen.queryByText("Ottima settimana")).not.toBeInTheDocument();

    fireEvent.click(riprendiBtn);
    expect(onEditReview).toHaveBeenCalledWith(inProgressReview);
  });

  it("toggles goal completion and saves/cancels inline goal notes in expanded detail", async () => {
    const onReviewPatched = vi.fn();
    const toggledReview: WeeklyReviewOut = {
      ...completedReview,
      weekly_goals: [
        completedReview.weekly_goals[0],
        { id: "g-2", text: "Preparare demo", completed: true, notes: null },
      ],
    };
    const notedReview: WeeklyReviewOut = {
      ...completedReview,
      weekly_goals: [
        completedReview.weekly_goals[0],
        {
          id: "g-2",
          text: "Preparare demo",
          completed: true,
          notes: "Rimandato a lunedì",
        },
      ],
    };
    vi.mocked(api.patchWeeklyReviewGoal)
      .mockResolvedValueOnce(toggledReview)
      .mockResolvedValueOnce(notedReview);

    renderWithQuery(
      <WeeklyReviewHistory
        currentWeekStartDate="2026-12-28"
        onReviewPatched={onReviewPatched}
      />
    );

    const rowToggle = await screen.findByRole("button", {
      name: /Settimana del 2026-12-21/i,
    });
    fireEvent.click(rowToggle);

    // Completed goal has line-through and displays existing notes
    const goal1Text = await screen.findByText("Completare task A");
    expect(goal1Text).toHaveClass("line-through");
    expect(screen.getByText("Fatto martedì")).toBeInTheDocument();

    // Toggle second goal checkbox
    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes[0]).toBeChecked();
    expect(checkboxes[1]).not.toBeChecked();

    fireEvent.click(checkboxes[1]);
    await waitFor(() => {
      expect(api.patchWeeklyReviewGoal).toHaveBeenCalledWith("wr-2", "g-2", {
        completed: true,
      });
      expect(onReviewPatched).toHaveBeenCalledWith(toggledReview);
    });

    // Open note editor for goal 2 ("Aggiungi nota")
    const addNoteBtn = screen.getByRole("button", { name: /Aggiungi nota/i });
    fireEvent.click(addNoteBtn);

    const textarea = screen.getByPlaceholderText(/Aggiungi una nota/i);
    fireEvent.change(textarea, { target: { value: "  Rimandato a lunedì  " } });
    fireEvent.click(screen.getByRole("button", { name: /Salva nota/i }));

    await waitFor(() => {
      expect(api.patchWeeklyReviewGoal).toHaveBeenCalledWith("wr-2", "g-2", {
        notes: "Rimandato a lunedì",
      });
      expect(onReviewPatched).toHaveBeenCalledWith(notedReview);
    });

    // Open note editor for goal 1 ("Modifica nota") and cancel
    const editNoteBtn = screen.getByRole("button", { name: /Modifica nota/i });
    fireEvent.click(editNoteBtn);
    const editTextarea = screen.getByDisplayValue("Fatto martedì");
    fireEvent.change(editTextarea, { target: { value: "Altro" } });
    fireEvent.click(screen.getByRole("button", { name: /Annulla/i }));
    expect(screen.queryByDisplayValue("Altro")).not.toBeInTheDocument();
  });
});
