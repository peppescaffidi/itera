import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import SettingsPage from "@/app/settings/page";
import { api } from "@/lib/api";

const mockReplace = vi.fn();
let mockSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: mockReplace }),
  usePathname: () => "/settings",
  useParams: () => ({}),
  useSearchParams: () => mockSearchParams,
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAISettings: vi.fn(),
      updateAISettings: vi.fn(),
      testAISettings: vi.fn(),
      getCalendarStatus: vi.fn(),
      startCalendarOAuth: vi.fn(),
      syncCalendar: vi.fn(),
      disconnectCalendar: vi.fn(),
      updateSelectedCalendars: vi.fn(),
      getLocationSettings: vi.fn(),
      getMcpSettings: vi.fn(),
      getPodcastIntegrationsStatus: vi.fn(),
      getHealthSettings: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("SettingsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSearchParams = new URLSearchParams();
    vi.mocked(api.getAISettings).mockResolvedValue({
      provider: "openrouter",
      model: "google/gemini-2.5-flash",
      base_url: "https://openrouter.ai/api/v1",
      has_api_key: true,
      api_key_masked: "sk-...9999",
      temperature: 0.3,
      timezone: "Europe/Rome",
      work_start_hour: 8,
      work_end_hour: 20,
    });
    vi.mocked(api.getCalendarStatus).mockResolvedValue({
      configured: false,
      connected: false,
      email: null,
      selected_calendar_ids: [],
      available_calendars: [],
      last_synced_at: null,
    });
    vi.mocked(api.getLocationSettings).mockResolvedValue({
      enabled: true,
      webhook_configured: false,
      webhook_url: "http://localhost:8000/api/v1/locations/webhook/owntracks",
      webhook_token_masked: "",
      min_dwell_seconds: 120,
      default_radius_meters: 150,
      revisit_cooldown_minutes: 120,
      places_provider: "photon",
      last_position: null,
    });
    vi.mocked(api.getMcpSettings).mockResolvedValue({
      mcp_url: "http://localhost:8000/mcp",
      enabled: true,
      read_only: false,
      personal_tokens: [],
      oauth_clients: [],
    });
    vi.mocked(api.getPodcastIntegrationsStatus).mockResolvedValue({
      apple_podcasts: {
        enabled: true,
        webhook_configured: false,
        webhook_url:
          "http://localhost:8000/api/v1/integrations/podcasts/apple/sync",
        webhook_token_masked: "",
        last_synced_at: null,
        last_counts: null,
        client_hostname: null,
      },
      spotify: {
        configured: false,
        connected: false,
        display_name: null,
        email: null,
        scopes: [],
        music_ready: false,
        last_synced_at: null,
        last_sync_status: null,
        last_sync_error: null,
      },
      filters: {
        lookback_days: 180,
        min_played_seconds: 180,
        min_played_pct: 15,
      },
    });
    vi.mocked(api.getHealthSettings).mockResolvedValue({
      enabled: true,
      min_workout_minutes: 15,
      excluded_workout_types: ["walking", "yoga"],
      auto_complete_linked_tasks: true,
      backfill_days: 14,
      last_synced_at: null,
      last_device_name: null,
      last_sleep_count: 0,
      last_workout_count: 0,
    });
  });

  it("applies provider presets, tests connection, and saves without overwriting API key when empty", async () => {
    vi.mocked(api.testAISettings).mockResolvedValueOnce({
      ok: true,
      provider: "ollama",
      model: "llama3.2",
      message: "Connessione riuscita",
      latency_ms: 42,
    });
    vi.mocked(api.updateAISettings).mockResolvedValueOnce({
      provider: "ollama",
      model: "llama3.2",
      base_url: "http://host.docker.internal:11434/v1",
      has_api_key: true,
      api_key_masked: "sk-...9999",
      temperature: 0.3,
      timezone: "Europe/Rome",
      work_start_hour: 8,
      work_end_hour: 20,
    });

    renderWithQuery(<SettingsPage />);

    expect(await screen.findByText(/sk-\.\.\.9999/)).toBeInTheDocument();

    const providerSelect = screen.getByLabelText(/provider ai/i);
    fireEvent.change(providerSelect, { target: { value: "ollama" } });

    const baseUrlInput = screen.getByLabelText(/base url/i) as HTMLInputElement;
    expect(baseUrlInput.value).toBe("http://host.docker.internal:11434/v1");

    fireEvent.click(screen.getByRole("button", { name: /testa connessione/i }));
    expect(
      await screen.findByText(/connessione riuscita.*42\s*ms/i)
    ).toBeInTheDocument();

    fireEvent.submit(providerSelect.closest("form")!);

    await waitFor(() => {
      expect(api.updateAISettings).toHaveBeenCalledWith(
        expect.objectContaining({
          provider: "ollama",
          model: "llama3.2",
          api_key: undefined,
          clear_api_key: false,
        })
      );
    });
  });

  it("shows configuration instructions when Google Calendar is not configured", async () => {
    renderWithQuery(<SettingsPage />);

    expect(
      await screen.findByText(/GOOGLE_CLIENT_ID/i)
    ).toBeInTheDocument();
  });

  it("renders Card 3 for Mappa, OwnTracks & Google Spostamenti", async () => {
    renderWithQuery(<SettingsPage />);

    expect(
      await screen.findByRole("heading", {
        name: /mappa, owntracks & google spostamenti/i,
      })
    ).toBeInTheDocument();
  });

  it("renders PodcastSyncSettingsCard and handles ?spotify=connected and ?spotify=error query params with URL cleanup", async () => {
    mockSearchParams = new URLSearchParams("spotify=connected");
    const { unmount } = renderWithQuery(<SettingsPage />);

    expect(
      await screen.findByRole("heading", {
        name: /integrazioni podcast/i,
      })
    ).toBeInTheDocument();
    expect(
      await screen.findByText(/spotify collegato con successo/i)
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith("/settings");
    });
    unmount();

    mockReplace.mockClear();
    mockSearchParams = new URLSearchParams("spotify=error&reason=access_denied");
    renderWithQuery(<SettingsPage />);

    expect(
      await screen.findByText(/errore collegamento spotify.*access_denied/i)
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith("/settings");
    });
  });
});
