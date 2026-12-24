import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LocationSettingsCard } from "@/components/LocationSettingsCard";
import { api } from "@/lib/api";
import type { LocationSettingsOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getLocationSettings: vi.fn(),
      updateLocationSettings: vi.fn(),
      rotateLocationWebhookToken: vi.fn(),
      importTimelineJson: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const baseSettings: LocationSettingsOut = {
  enabled: true,
  webhook_configured: true,
  webhook_url: "https://api.example.com/api/v1/locations/webhook/owntracks",
  webhook_token_masked: "ownt...abcd",
  min_dwell_seconds: 120,
  default_radius_meters: 150,
  revisit_cooldown_minutes: 120,
  places_provider: "photon",
  last_position: null,
};

describe("LocationSettingsCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getLocationSettings).mockResolvedValue(baseSettings);
  });

  it("displays active geocoding provider badge and saves updated thresholds", async () => {
    vi.mocked(api.updateLocationSettings).mockResolvedValueOnce({
      ...baseSettings,
      enabled: false,
      min_dwell_seconds: 240,
      default_radius_meters: 200,
      revisit_cooldown_minutes: 60,
    });

    renderWithQuery(<LocationSettingsCard />);

    expect(
      await screen.findByText(/openstreetmap fallback/i)
    ).toBeInTheDocument();

    const enabledCheckbox = screen.getByLabelText(
      /abilita rilevamento visite/i
    ) as HTMLInputElement;
    expect(enabledCheckbox.checked).toBe(true);
    fireEvent.click(enabledCheckbox);

    fireEvent.change(screen.getByLabelText(/sosta minima/i), {
      target: { value: "240" },
    });
    fireEvent.change(screen.getByLabelText(/raggio predefinito/i), {
      target: { value: "200" },
    });
    fireEvent.change(screen.getByLabelText(/cooldown rivisita/i), {
      target: { value: "60" },
    });

    fireEvent.click(
      screen.getByRole("button", { name: /salva impostazioni posizione/i })
    );

    await waitFor(() => {
      expect(api.updateLocationSettings).toHaveBeenCalledWith({
        enabled: false,
        min_dwell_seconds: 240,
        default_radius_meters: 200,
        revisit_cooldown_minutes: 60,
      });
    });
  });

  it("shows Google Places API badge when google_places provider is active and rotates token once", async () => {
    vi.mocked(api.getLocationSettings).mockResolvedValueOnce({
      ...baseSettings,
      places_provider: "google_places",
    });
    vi.mocked(api.rotateLocationWebhookToken).mockResolvedValueOnce({
      webhook_token: "secret-new-token-xyz",
      webhook_url: baseSettings.webhook_url,
      settings: {
        ...baseSettings,
        places_provider: "google_places",
        webhook_token_masked: "secr...xyz",
      },
    });

    renderWithQuery(<LocationSettingsCard />);

    expect(
      await screen.findByText(/google places api/i)
    ).toBeInTheDocument();
    expect(screen.getByText("ownt...abcd")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /genera \/ ruota token/i })
    );

    expect(
      await screen.findByText("secret-new-token-xyz")
    ).toBeInTheDocument();
    expect(screen.getByText(/mostrato una sola volta/i)).toBeInTheDocument();
    expect(
      screen.getByText(/configurazione rapida owntracks/i)
    ).toBeInTheDocument();
  });

  it("imports Timeline.json with selected days window and shows summary", async () => {
    const timelinePayload = JSON.stringify({
      semanticSegments: [
        {
          startTime: "2026-12-10T10:00:00Z",
          endTime: "2026-12-10T10:20:00Z",
          visit: { topCandidate: { placeLocation: { latLng: "38.09, 14.68" } } },
        },
      ],
    });
    vi.mocked(api.importTimelineJson).mockResolvedValueOnce({
      segments_scanned: 5,
      visits_matched: 2,
      pending_created: 1,
    });

    renderWithQuery(<LocationSettingsCard />);
    await screen.findByText(/openstreetmap fallback/i);

    fireEvent.change(screen.getByLabelText(/finestra temporale/i), {
      target: { value: "14" },
    });

    const file = new File([timelinePayload], "Timeline.json", {
      type: "application/json",
    });
    const fileInput = screen.getByLabelText(/file timeline\.json/i);
    fireEvent.change(fileInput, { target: { files: [file] } });

    fireEvent.click(
      screen.getByRole("button", { name: /importa timeline/i })
    );

    await waitFor(() => {
      expect(api.importTimelineJson).toHaveBeenCalledWith(timelinePayload, 14);
    });

    const summary = await screen.findByTestId("timeline-import-summary");
    expect(summary).toHaveTextContent("5");
    expect(summary).toHaveTextContent("2");
    expect(summary).toHaveTextContent("1");
  });
});
