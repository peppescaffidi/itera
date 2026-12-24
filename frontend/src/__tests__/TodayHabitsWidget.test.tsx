import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { TodayHabitsWidget } from "@/components/TodayHabitsWidget";
import { Providers } from "@/components/Providers";
import type { HabitOut, HabitTodaySummaryOut } from "@/lib/types";

const mockLogHabit = vi.fn().mockResolvedValue({});
const mockFreezeHabit = vi.fn().mockResolvedValue({});
const mockUseHabitsToday = vi.fn();

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...props
  }: {
    href: string;
    children: React.ReactNode;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/hooks", async () => {
  const actual = await vi.importActual<typeof import("@/lib/hooks")>("@/lib/hooks");
  return {
    ...actual,
    useHabitsToday: () => mockUseHabitsToday(),
    useLogHabit: () => ({
      mutateAsync: mockLogHabit,
      isPending: false,
    }),
    useFreezeHabit: () => ({
      mutateAsync: mockFreezeHabit,
      isPending: false,
    }),
  };
});

const DAILY_BOOLEAN_HABIT: HabitOut = {
  id: "h-meditate",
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
  current_streak: 5,
  best_streak: 12,
  streak_unit: "days",
  adherence_30d: 85,
  freezes_used_this_month: 0,
  can_freeze_previous_period: true,
  previous_missed_date: "2026-12-18",
  recent_history: [],
  linked_tasks_count: 1,
  today_has_task_log: true,
};

const WEEKLY_WORKOUT_HABIT: HabitOut = {
  ...DAILY_BOOLEAN_HABIT,
  id: "h-workout",
  title: "Allenamento",
  icon: "dumbbell",
  color: "#f97316",
  cadence_type: "weekly",
  metric_type: "count",
  direction: "at_least",
  target_value: 3,
  unit: "volte",
  today_status: "in_progress",
  today_value: 0,
  current_period_status: "in_progress",
  current_period_value: 1,
  current_period_target: 3,
  current_period_progress: 0.33,
  current_streak: 3,
  best_streak: 6,
  streak_unit: "weeks",
  can_freeze_previous_period: false,
  previous_missed_date: null,
  today_has_task_log: false,
};

const LIMIT_COFFEE_HABIT: HabitOut = {
  ...DAILY_BOOLEAN_HABIT,
  id: "h-coffee",
  title: "Caffè",
  icon: "coffee",
  color: "#ef4444",
  cadence_type: "daily",
  metric_type: "count",
  direction: "at_most",
  target_value: 2,
  unit: "tazze",
  today_status: "pending",
  today_value: 0,
  current_period_status: "pending",
  current_period_value: 0,
  current_period_target: 2,
  current_period_progress: 0,
  current_streak: 4,
  best_streak: 10,
  streak_unit: "days",
  can_freeze_previous_period: false,
  previous_missed_date: null,
  today_has_task_log: false,
};

const mockSummary: HabitTodaySummaryOut = {
  date: "2026-12-19",
  due_today_count: 3,
  completed_today_count: 1,
  at_risk_streak_count: 1,
  habits: [DAILY_BOOLEAN_HABIT, WEEKLY_WORKOUT_HABIT, LIMIT_COFFEE_HABIT],
};

function renderWidget() {
  return render(
    <Providers>
      <TodayHabitsWidget />
    </Providers>
  );
}

describe("TodayHabitsWidget", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders nothing when loading or when there are no active habits", () => {
    mockUseHabitsToday.mockReturnValue({
      data: undefined,
      isLoading: true,
    });
    const { container: loadingContainer } = renderWidget();
    expect(loadingContainer.querySelector("section")).toBeNull();

    mockUseHabitsToday.mockReturnValue({
      data: {
        date: "2026-12-19",
        due_today_count: 0,
        completed_today_count: 0,
        at_risk_streak_count: 0,
        habits: [],
      },
      isLoading: false,
    });
    const { container: emptyContainer } = renderWidget();
    expect(emptyContainer.querySelector("section")).toBeNull();
  });

  it("renders active habits, completion counter, streak pills, via Task badge, and link to /habits", () => {
    mockUseHabitsToday.mockReturnValue({
      data: mockSummary,
      isLoading: false,
    });

    renderWidget();

    expect(screen.getByText("Abitudini di oggi")).toBeInTheDocument();
    expect(screen.getByText("1/3")).toBeInTheDocument();
    expect(screen.getByText(/1 a rischio/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /apri tracker/i })).toHaveAttribute(
      "href",
      "/habits"
    );

    expect(screen.getByText("Meditazione")).toBeInTheDocument();
    expect(screen.getByText("5g")).toBeInTheDocument();
    expect(screen.getByText("via Task")).toBeInTheDocument();

    expect(screen.getByText("Allenamento")).toBeInTheDocument();
    expect(screen.getByText("3 sett.")).toBeInTheDocument();
    expect(screen.getByText("1/3 volte")).toBeInTheDocument();

    expect(screen.getByText("Caffè")).toBeInTheDocument();
    expect(screen.getByText("4g")).toBeInTheDocument();
  });

  it("handles quick check-in toggle, +1, limit Rispettato (0), freeze CTA, and collapse toggle", async () => {
    mockUseHabitsToday.mockReturnValue({
      data: mockSummary,
      isLoading: false,
    });

    renderWidget();

    // Boolean toggle
    fireEvent.click(
      screen.getByRole("button", { name: /completa meditazione/i })
    );
    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-meditate",
        data: { mode: "set", value: 1 },
      });
    });

    // Weekly count +1
    fireEvent.click(
      screen.getByRole("button", { name: /aumenta allenamento/i })
    );
    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-workout",
        data: { mode: "increment", value: 1 },
      });
    });

    // Limit "Rispettato (0)"
    fireEvent.click(
      screen.getByRole("button", { name: "Rispettato (0)" })
    );
    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-coffee",
        data: { mode: "set", value: 0 },
      });
    });

    // Freeze CTA
    fireEvent.click(
      screen.getByRole("button", { name: /freeze meditazione/i })
    );
    await waitFor(() => {
      expect(mockFreezeHabit).toHaveBeenCalledWith({
        id: "h-meditate",
        data: { log_date: "2026-12-18" },
      });
    });

    // Collapse toggle
    fireEvent.click(
      screen.getByRole("button", { name: /comprimi abitudini di oggi/i })
    );
    expect(screen.queryByText("Meditazione")).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /espandi abitudini di oggi/i })
    );
    expect(screen.getByText("Meditazione")).toBeInTheDocument();
  });
});
