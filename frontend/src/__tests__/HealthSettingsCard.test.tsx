import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HealthSettingsCard } from "@/components/HealthSettingsCard";
import { Providers } from "@/components/Providers";
import { api } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/settings",
  useParams: () => ({}),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getHealthSettings: vi.fn(),
      updateHealthSettings: vi.fn(),
    },
  };
});

function renderCard() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <Providers>
        <HealthSettingsCard />
      </Providers>
    </QueryClientProvider>
  );
}

describe("HealthSettingsCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows friendly iOS hint when never synced", async () => {
    vi.mocked(api.getHealthSettings).mockResolvedValue({
      enabled: true,
      min_workout_minutes: 15,
      excluded_workout_types: ["walking"],
      auto_complete_linked_tasks: true,
      backfill_days: 14,
      last_synced_at: null,
      last_device_name: null,
      last_sleep_count: 0,
      last_workout_count: 0,
    });

    renderCard();

    expect(
      await screen.findByText(/collega apple salute dall'app itera su iphone/i)
    ).toBeInTheDocument();
    expect(screen.getByText("In attesa di sync")).toBeInTheDocument();
  });

  it("shows synced status, toggles settings & excluded workout chips, and saves", async () => {
    vi.mocked(api.getHealthSettings).mockResolvedValue({
      enabled: true,
      min_workout_minutes: 20,
      excluded_workout_types: ["walking"],
      auto_complete_linked_tasks: true,
      backfill_days: 14,
      last_synced_at: "2026-12-19T08:30:00Z",
      last_device_name: "iPhone di Giuseppe",
      last_sleep_count: 14,
      last_workout_count: 5,
    });
    vi.mocked(api.updateHealthSettings).mockResolvedValue({
      enabled: false,
      min_workout_minutes: 30,
      excluded_workout_types: ["walking", "yoga"],
      auto_complete_linked_tasks: false,
      backfill_days: 21,
      last_synced_at: "2026-12-19T08:30:00Z",
      last_device_name: "iPhone di Giuseppe",
      last_sleep_count: 14,
      last_workout_count: 5,
    });

    renderCard();

    expect(await screen.findByText("Sincronizzato")).toBeInTheDocument();
    expect(
      screen.getByText(/dispositivo: iphone di giuseppe/i)
    ).toBeInTheDocument();

    const enabledToggle = screen.getByLabelText(
      /sincronizzazione apple salute attiva/i
    );
    fireEvent.click(enabledToggle);

    const minWorkoutInput = screen.getByLabelText(
      /durata minima allenamento/i
    );
    fireEvent.change(minWorkoutInput, { target: { value: "30" } });

    const backfillInput = screen.getByLabelText(
      /finestra backfill iniziale/i
    );
    fireEvent.change(backfillInput, { target: { value: "21" } });

    const autoCompleteToggle = screen.getByLabelText(
      /completa automaticamente i task di oggi/i
    );
    fireEvent.click(autoCompleteToggle);

    const yogaChip = screen.getByRole("button", { name: "Yoga" });
    expect(yogaChip).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(yogaChip);
    expect(yogaChip).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(
      screen.getByRole("button", { name: /salva impostazioni apple salute/i })
    );

    await waitFor(() => {
      expect(api.updateHealthSettings).toHaveBeenCalledWith({
        enabled: false,
        min_workout_minutes: 30,
        backfill_days: 21,
        auto_complete_linked_tasks: false,
        excluded_workout_types: ["walking", "yoga"],
      });
    });
  });
});
