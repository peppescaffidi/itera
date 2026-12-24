import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import HabitsPage from "@/app/habits/page";
import { Providers } from "@/components/Providers";
import type {
  AreaWithProjects,
  GoalOut,
  HabitDetailOut,
  HabitHistoryOut,
  HabitOut,
  HabitTodaySummaryOut,
} from "@/lib/types";

const mockLogHabit = vi.fn().mockResolvedValue({});
const mockFreezeHabit = vi.fn().mockResolvedValue({});
const mockCreateHabit = vi.fn().mockResolvedValue({});
const mockUpdateHabit = vi.fn().mockResolvedValue({});
const mockDeleteHabit = vi.fn().mockResolvedValue({});
const mockDeleteHabitLog = vi.fn().mockResolvedValue({});
const mockCreateHabitTask = vi.fn().mockResolvedValue({});
const mockUseHabits = vi.fn();

const DAILY_BOOLEAN_HABIT: HabitOut = {
  id: "h-meditate",
  title: "Meditazione",
  description: "10 minuti al mattino",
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
  area_id: "area-health",
  goal_id: null,
  linked_project_id: null,
  health_metric_key: "mindful_minutes",
  sort_order: 0,
  created_at: "2026-11-01T08:00:00Z",
  updated_at: "2026-12-19T08:00:00Z",
  area_name: "Salute",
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
  recent_history: [
    { date: "2026-12-17", status: "completed", value: 1, target: 1, has_task_log: false, has_freeze: false },
    { date: "2026-12-18", status: "missed", value: 0, target: 1, has_task_log: false, has_freeze: false },
    { date: "2026-12-19", status: "pending", value: 0, target: 1, has_task_log: false, has_freeze: false },
  ],
  linked_tasks_count: 1,
  today_has_task_log: false,
};

const WEEKLY_WORKOUT_HABIT: HabitOut = {
  id: "h-workout",
  title: "Allenamento",
  description: null,
  icon: "dumbbell",
  color: "#f97316",
  cadence_type: "weekly",
  target_weekdays: null,
  metric_type: "count",
  direction: "at_least",
  target_value: 3,
  unit: "volte",
  status: "active",
  paused_intervals: [],
  freeze_allowance_per_month: 1,
  start_date: "2026-11-01",
  area_id: "area-health",
  goal_id: null,
  linked_project_id: null,
  health_metric_key: null,
  sort_order: 1,
  created_at: "2026-11-01T08:00:00Z",
  updated_at: "2026-12-19T08:00:00Z",
  area_name: "Salute",
  goal_title: null,
  linked_project_name: null,
  today_status: "in_progress",
  today_value: 0,
  current_period_status: "in_progress",
  current_period_value: 2,
  current_period_target: 3,
  current_period_progress: 0.6667,
  current_streak: 3,
  best_streak: 6,
  streak_unit: "weeks",
  adherence_30d: 90,
  freezes_used_this_month: 0,
  can_freeze_previous_period: false,
  previous_missed_date: null,
  recent_history: [],
  linked_tasks_count: 0,
  today_has_task_log: false,
};

const QUANT_SLEEP_HABIT: HabitOut = {
  id: "h-sleep",
  title: "Sonno",
  description: null,
  icon: "moon",
  color: "#6366f1",
  cadence_type: "daily",
  target_weekdays: null,
  metric_type: "quantity",
  direction: "at_least",
  target_value: 7.5,
  unit: "ore",
  status: "active",
  paused_intervals: [],
  freeze_allowance_per_month: 2,
  start_date: "2026-11-01",
  area_id: "area-health",
  goal_id: null,
  linked_project_id: null,
  health_metric_key: "sleep_hours",
  sort_order: 2,
  created_at: "2026-11-01T08:00:00Z",
  updated_at: "2026-12-19T08:00:00Z",
  area_name: "Salute",
  goal_title: null,
  linked_project_name: null,
  today_status: "completed",
  today_value: 8,
  current_period_status: "completed",
  current_period_value: 8,
  current_period_target: 7.5,
  current_period_progress: 1,
  current_streak: 8,
  best_streak: 10,
  streak_unit: "days",
  adherence_30d: 95,
  freezes_used_this_month: 0,
  can_freeze_previous_period: false,
  previous_missed_date: null,
  recent_history: [],
  linked_tasks_count: 0,
  today_has_task_log: false,
};

const LIMIT_COFFEE_HABIT: HabitOut = {
  id: "h-coffee",
  title: "Caffè",
  description: null,
  icon: "coffee",
  color: "#ef4444",
  cadence_type: "daily",
  target_weekdays: null,
  metric_type: "count",
  direction: "at_most",
  target_value: 1,
  unit: "caffè",
  status: "active",
  paused_intervals: [],
  freeze_allowance_per_month: 2,
  start_date: "2026-11-01",
  area_id: null,
  goal_id: null,
  linked_project_id: null,
  health_metric_key: null,
  sort_order: 3,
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
  current_streak: 2,
  best_streak: 7,
  streak_unit: "days",
  adherence_30d: 70,
  freezes_used_this_month: 0,
  can_freeze_previous_period: false,
  previous_missed_date: null,
  recent_history: [],
  linked_tasks_count: 0,
  today_has_task_log: false,
};

const ALL_HABITS = [
  DAILY_BOOLEAN_HABIT,
  WEEKLY_WORKOUT_HABIT,
  QUANT_SLEEP_HABIT,
  LIMIT_COFFEE_HABIT,
];

const TODAY_SUMMARY: HabitTodaySummaryOut = {
  date: "2026-12-19",
  due_today_count: 4,
  completed_today_count: 1,
  at_risk_streak_count: 2,
  habits: ALL_HABITS,
};

const DETAIL_DATA: HabitDetailOut = {
  ...DAILY_BOOLEAN_HABIT,
  linked_tasks: [
    {
      id: "t-1",
      title: "Meditazione mattutina",
      description: null,
      status: "active",
      priority: 3,
      due_date: "2026-12-19",
      due_time: null,
      estimated_minutes: 10,
      area_id: "area-health",
      project_id: null,
      goal_id: null,
      habit_id: "h-meditate",
      area_name: "Salute",
      project_name: null,
      postpone_count: 0,
      completed_at: null,
      created_at: "2026-12-01T08:00:00Z",
      updated_at: "2026-12-01T08:00:00Z",
    },
  ],
  recent_logs: [
    {
      id: "log-ah-1",
      habit_id: "h-meditate",
      log_date: "2026-12-19",
      log_type: "entry",
      value: 1,
      source: "apple_health",
      task_id: null,
      task_title: null,
      external_id: "ah-1",
      note: "Sincronizzato da Apple Salute",
      created_at: "2026-12-19T08:00:00Z",
      updated_at: "2026-12-19T08:00:00Z",
    },
  ],
};

const HISTORY_DATA: HabitHistoryOut = {
  habit_id: "h-meditate",
  start_date: "2026-09-27",
  end_date: "2026-12-19",
  cadence_type: "daily",
  direction: "at_least",
  target_value: 1,
  unit: null,
  cells: [
    { date: "2026-12-17", status: "completed", value: 1, target: 1, has_task_log: false, has_freeze: false },
    { date: "2026-12-18", status: "missed", value: 0, target: 1, has_task_log: false, has_freeze: false },
    { date: "2026-12-19", status: "pending", value: 0, target: 1, has_task_log: false, has_freeze: false },
  ],
  logs: [],
};

const AREAS: AreaWithProjects[] = [
  {
    id: "area-health",
    name: "Salute",
    slug: "salute",
    icon: "heart",
    color: "#10b981",
    sort_order: 0,
    task_count: 2,
    projects: [],
  },
];

const GOALS: GoalOut[] = [];

vi.mock("@/lib/hooks", () => ({
  useAreas: () => ({ data: AREAS }),
  useGoals: () => ({ data: GOALS }),
  useHabits: (params?: unknown) => mockUseHabits(params),
  useHabitsToday: () => ({ data: TODAY_SUMMARY }),
  useHabitDetail: (id: string | null) => ({
    data: id === "h-meditate" ? DETAIL_DATA : undefined,
  }),
  useHabitHistory: (id: string | null) => ({
    data: id === "h-meditate" ? HISTORY_DATA : undefined,
  }),
  useCreateHabit: () => ({ mutateAsync: mockCreateHabit, isPending: false }),
  useUpdateHabit: () => ({ mutateAsync: mockUpdateHabit, isPending: false }),
  useDeleteHabit: () => ({ mutateAsync: mockDeleteHabit, isPending: false }),
  useDeleteHabitLog: () => ({ mutateAsync: mockDeleteHabitLog, isPending: false }),
  useLogHabit: () => ({ mutateAsync: mockLogHabit, isPending: false }),
  useFreezeHabit: () => ({ mutateAsync: mockFreezeHabit, isPending: false }),
  useCreateHabitTask: () => ({
    mutateAsync: mockCreateHabitTask,
    isPending: false,
  }),
  useHealthSummary: () => ({
    data: {
      enabled: true,
      last_synced_at: null,
      last_device_name: null,
      days: 14,
      sleep_target_hours: null,
      sleep_habit_id: null,
      sleep_avg_hours: null,
      sleep_nights_passed: 0,
      sleep_nights_total: 0,
      latest_sleep: null,
      recent_sleep: [],
      workouts_total_count: 0,
      workouts_counted_count: 0,
      workouts_total_minutes: 0,
      recent_workouts: [],
    },
    isLoading: false,
  }),
}));

describe("HabitsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseHabits.mockReturnValue({
      data: ALL_HABITS,
      isLoading: false,
    });
  });

  it("renders KPI summary, all 4 habit types, and filters by status and cadence", () => {
    render(
      <Providers>
        <HabitsPage />
      </Providers>
    );

    expect(screen.getByRole("heading", { name: /abitudini/i })).toBeInTheDocument();
    expect(screen.getByText("1/4")).toBeInTheDocument();
    expect(screen.getByText("🔥 8")).toBeInTheDocument();
    expect(screen.getByText("85%")).toBeInTheDocument();

    expect(screen.getByText("Meditazione")).toBeInTheDocument();
    expect(screen.getByText("Allenamento")).toBeInTheDocument();
    expect(screen.getByText("Sonno")).toBeInTheDocument();
    expect(screen.getByText("Caffè")).toBeInTheDocument();
    expect(screen.getByText(/2 \/ 3 volte/)).toBeInTheDocument();
    expect(screen.getByText(/8 \/ 7.5 ore/)).toBeInTheDocument();

    // Filter by cadence
    fireEvent.click(screen.getByRole("button", { name: "Settimanali" }));
    expect(mockUseHabits).toHaveBeenLastCalledWith(
      expect.objectContaining({ status: "active", cadence_type: "weekly" })
    );

    // Filter by status tab
    fireEvent.click(screen.getByRole("tab", { name: "In pausa" }));
    expect(mockUseHabits).toHaveBeenLastCalledWith(
      expect.objectContaining({ status: "paused" })
    );
  });

  it("handles inline check-ins: boolean toggle, weekly +1, limit Rispettato (0) & +1, and freeze CTA", async () => {
    render(
      <Providers>
        <HabitsPage />
      </Providers>
    );

    // Boolean toggle
    fireEvent.click(screen.getByRole("button", { name: "Completa Meditazione" }));
    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-meditate",
        data: { mode: "set", value: 1 },
      });
    });

    // Weekly +1
    fireEvent.click(screen.getByRole("button", { name: "Aumenta Allenamento" }));
    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-workout",
        data: { mode: "increment", value: 1 },
      });
    });

    // Limit Rispettato (0)
    fireEvent.click(screen.getByRole("button", { name: "Rispettato (0)" }));
    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-coffee",
        data: { mode: "set", value: 0 },
      });
    });

    // Limit +1
    fireEvent.click(screen.getByRole("button", { name: "Registra +1 Caffè" }));
    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-coffee",
        data: { mode: "increment", value: 1 },
      });
    });

    // Streak freeze CTA
    fireEvent.click(screen.getByRole("button", { name: /usa freeze/i }));
    await waitFor(() => {
      expect(mockFreezeHabit).toHaveBeenCalledWith({
        id: "h-meditate",
        data: { log_date: "2026-12-18" },
      });
    });
  });

  it("creates a new habit via HabitModal using preset and weekdays picker", async () => {
    render(
      <Providers>
        <HabitsPage />
      </Providers>
    );

    fireEvent.click(screen.getByRole("button", { name: /nuova abitudine/i }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(
      within(dialog).getByRole("button", { name: "workout_count" })
    ).toBeInTheDocument();

    // Select preset
    fireEvent.click(within(dialog).getByText("Frequenza settimanale"));

    // Switch cadence to weekdays and toggle Sabato
    fireEvent.click(within(dialog).getByRole("button", { name: "Giorni fissi" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Sab" }));

    fireEvent.change(within(dialog).getByLabelText("Nome abitudine *"), {
      target: { value: "Corsa al parco" },
    });
    fireEvent.change(within(dialog).getByLabelText("Data inizio abitudine"), {
      target: { value: "2026-12-01" },
    });

    fireEvent.click(within(dialog).getByRole("button", { name: "Crea abitudine" }));

    await waitFor(() => {
      expect(mockCreateHabit).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Corsa al parco",
          cadence_type: "weekdays",
          target_weekdays: [0, 2, 4, 5],
          metric_type: "count",
          direction: "at_least",
          target_value: 3,
          start_date: "2026-12-01",
        })
      );
    });
  });

  it("opens HabitDetailDrawer, renders heatmap cells, logs backfill, creates linked task, and pauses habit", async () => {
    render(
      <Providers>
        <HabitsPage />
      </Providers>
    );

    // Open drawer by clicking Meditazione card
    fireEvent.click(screen.getByText("Meditazione"));

    expect(
      screen.getByRole("dialog", { name: /dettagli abitudine meditazione/i })
    ).toBeInTheDocument();
    expect(screen.getByText("Apple Salute")).toBeInTheDocument();

    // Heatmap cells rendered
    const missedCell = screen.getByRole("button", {
      name: "Cella 2026-12-18 Mancata",
    });
    fireEvent.click(missedCell);

    // Inline backfill editor
    const valueInput = screen.getByLabelText("Valore per 2026-12-18");
    fireEvent.change(valueInput, { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Salva" }));

    await waitFor(() => {
      expect(mockLogHabit).toHaveBeenCalledWith({
        id: "h-meditate",
        data: { log_date: "2026-12-18", mode: "set", value: 1 },
      });
    });

    // Create linked recurring task
    fireEvent.click(
      screen.getByRole("button", { name: /crea task ricorrente collegato/i })
    );
    await waitFor(() => {
      expect(mockCreateHabitTask).toHaveBeenCalledWith({
        id: "h-meditate",
      });
    });

    // Delete recent log
    fireEvent.click(
      screen.getByRole("button", { name: "Elimina log del 2026-12-19" })
    );
    await waitFor(() => {
      expect(mockDeleteHabitLog).toHaveBeenCalledWith({
        habitId: "h-meditate",
        logId: "log-ah-1",
      });
    });

    // Pause habit
    fireEvent.click(screen.getByRole("button", { name: /metti in pausa/i }));
    await waitFor(() => {
      expect(mockUpdateHabit).toHaveBeenCalledWith({
        id: "h-meditate",
        data: { status: "paused" },
      });
    });
  });
});
