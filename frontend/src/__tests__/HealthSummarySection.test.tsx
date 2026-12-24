import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HealthSummarySection } from "@/components/HealthSummarySection";
import { api } from "@/lib/api";

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
    ...rest
  }: {
    children: React.ReactNode;
    href: string;
  }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getHealthSummary: vi.fn(),
    },
  };
});

function renderSection() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <HealthSummarySection />
    </QueryClientProvider>
  );
}

describe("HealthSummarySection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders compact banner with settings link when never synced", async () => {
    vi.mocked(api.getHealthSummary).mockResolvedValue({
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
    });

    renderSection();

    expect(
      await screen.findByText(/collega l'app itera su ios/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /impostazioni/i })).toHaveAttribute(
      "href",
      "/settings"
    );
  });

  it("renders sleep target status, 7-day strip, and workout badges when synced", async () => {
    vi.mocked(api.getHealthSummary).mockResolvedValue({
      enabled: true,
      last_synced_at: "2026-12-19T08:30:00Z",
      last_device_name: "iPhone di Giuseppe",
      days: 14,
      sleep_target_hours: 7.5,
      sleep_habit_id: "h-sleep",
      sleep_avg_hours: 7.4,
      sleep_nights_passed: 5,
      sleep_nights_total: 7,
      latest_sleep: {
        id: "s-1",
        sleep_date: "2026-12-19",
        total_sleep_minutes: 462,
        total_sleep_hours: 7.7,
        in_bed_minutes: 485,
        awake_minutes: 23,
        rem_minutes: 95,
        core_minutes: 260,
        deep_minutes: 107,
        bedtime_at: "2026-12-18T23:15:00Z",
        wake_at: "2026-12-19T07:00:00Z",
        source_name: "Apple Watch",
        external_id: "sleep-1",
        meets_target: true,
        synced_at: "2026-12-19T08:30:00Z",
      },
      recent_sleep: [
        {
          id: "s-0",
          sleep_date: "2026-12-18",
          total_sleep_minutes: 400,
          total_sleep_hours: 6.7,
          in_bed_minutes: null,
          awake_minutes: null,
          rem_minutes: null,
          core_minutes: null,
          deep_minutes: null,
          bedtime_at: null,
          wake_at: null,
          source_name: null,
          external_id: "sleep-0",
          meets_target: false,
          synced_at: "2026-12-18T08:30:00Z",
        },
        {
          id: "s-1",
          sleep_date: "2026-12-19",
          total_sleep_minutes: 462,
          total_sleep_hours: 7.7,
          in_bed_minutes: 485,
          awake_minutes: 23,
          rem_minutes: 95,
          core_minutes: 260,
          deep_minutes: 107,
          bedtime_at: "2026-12-18T23:15:00Z",
          wake_at: "2026-12-19T07:00:00Z",
          source_name: "Apple Watch",
          external_id: "sleep-1",
          meets_target: true,
          synced_at: "2026-12-19T08:30:00Z",
        },
      ],
      workouts_total_count: 3,
      workouts_counted_count: 2,
      workouts_total_minutes: 115,
      recent_workouts: [
        {
          id: "w-1",
          external_id: "ext-1",
          workout_date: "2026-12-19",
          activity_type: "running",
          activity_name: "Corsa",
          started_at: "2026-12-19T07:30:00Z",
          ended_at: "2026-12-19T08:15:00Z",
          duration_minutes: 45,
          active_energy_kcal: 420,
          distance_meters: 7500,
          avg_heart_rate: 155,
          is_indoor: false,
          source_name: "Apple Watch",
          counts_for_habits: true,
          matched_task_id: "t-run",
          matched_task_title: "Corsa mattutina",
          synced_at: "2026-12-19T08:30:00Z",
        },
        {
          id: "w-2",
          external_id: "ext-2",
          workout_date: "2026-12-18",
          activity_type: "strength_training",
          activity_name: "Pesi",
          started_at: "2026-12-18T18:00:00Z",
          ended_at: "2026-12-18T18:50:00Z",
          duration_minutes: 50,
          active_energy_kcal: 310,
          distance_meters: null,
          avg_heart_rate: 132,
          is_indoor: true,
          source_name: "Apple Watch",
          counts_for_habits: true,
          matched_task_id: null,
          matched_task_title: null,
          synced_at: "2026-12-18T19:00:00Z",
        },
        {
          id: "w-3",
          external_id: "ext-3",
          workout_date: "2026-12-17",
          activity_type: "walking",
          activity_name: "Camminata",
          started_at: "2026-12-17T13:00:00Z",
          ended_at: "2026-12-17T13:20:00Z",
          duration_minutes: 20,
          active_energy_kcal: 90,
          distance_meters: 1500,
          avg_heart_rate: 98,
          is_indoor: false,
          source_name: "iPhone",
          counts_for_habits: false,
          matched_task_id: null,
          matched_task_title: null,
          synced_at: "2026-12-17T14:00:00Z",
        },
      ],
    });

    renderSection();

    expect(
      await screen.findByText(/apple salute — sonno & allenamenti/i)
    ).toBeInTheDocument();
    expect(screen.getByText("7.7 h")).toBeInTheDocument();
    expect(screen.getByText(/target raggiunto/i)).toBeInTheDocument();
    expect(screen.getByText("7.4 h")).toBeInTheDocument();
    expect(
      screen.getByLabelText("Andamento sonno ultimi 7 giorni")
    ).toBeInTheDocument();

    // Workouts
    expect(screen.getByText("Corsa")).toBeInTheDocument();
    expect(screen.getByText("Task: Corsa mattutina")).toBeInTheDocument();
    expect(screen.getByText("Pesi")).toBeInTheDocument();
    expect(screen.getByText("Conteggiato")).toBeInTheDocument();
    expect(screen.getByText("Camminata")).toBeInTheDocument();
    expect(screen.getByText("Escluso")).toBeInTheDocument();
  });
});
