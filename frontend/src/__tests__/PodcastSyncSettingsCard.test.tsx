import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { PodcastSyncSettingsCard } from "@/components/PodcastSyncSettingsCard";
import { Providers } from "@/components/Providers";
import { api } from "@/lib/api";
import type { PodcastIntegrationsStatusOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getPodcastIntegrationsStatus: vi.fn(),
      updatePodcastSyncSettings: vi.fn(),
      rotateApplePodcastsToken: vi.fn(),
      startSpotifyOAuth: vi.fn(),
      syncSpotifyPodcasts: vi.fn(),
      disconnectSpotify: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <Providers>{ui}</Providers>
    </QueryClientProvider>
  );
}

const connectedStatus: PodcastIntegrationsStatusOut = {
  apple_podcasts: {
    enabled: true,
    webhook_configured: true,
    webhook_url: "https://api.example.com/api/v1/integrations/podcasts/apple/sync",
    webhook_token_masked: "apw_...7890",
    last_synced_at: "2026-12-16T18:30:00Z",
    last_counts: {
      created: 4,
      updated: 2,
      skipped: 9,
      filtered_out: 1,
    },
    client_hostname: "MacBook-Pro-Giuseppe.local",
  },
  spotify: {
    configured: true,
    connected: true,
    display_name: "Giuseppe",
    email: "giuseppe@example.com",
    scopes: ["user-library-read", "user-read-playback-position", "user-read-recently-played"],
    music_ready: true,
    last_synced_at: "2026-12-16T19:00:00Z",
    last_sync_status: "ok",
    last_sync_error: null,
  },
  filters: {
    lookback_days: 180,
    min_played_seconds: 180,
    min_played_pct: 15,
  },
};

describe("PodcastSyncSettingsCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getPodcastIntegrationsStatus).mockResolvedValue(
      connectedStatus
    );
  });

  it("renders Spotify connected state with music_ready badge, syncs manually, and disconnects", async () => {
    vi.mocked(api.syncSpotifyPodcasts).mockResolvedValueOnce({
      synced: true,
      skipped_fresh: false,
      connected: true,
      created: 3,
      updated: 1,
      skipped: 5,
      filtered_out: 0,
      shows_scanned: 4,
      last_synced_at: "2026-12-16T20:00:00Z",
      error: null,
    });
    vi.mocked(api.disconnectSpotify).mockResolvedValueOnce(undefined);

    renderWithQuery(<PodcastSyncSettingsCard />);

    expect(await screen.findByText("Connesso")).toBeInTheDocument();
    expect(screen.getByText(/Connesso come Giuseppe/)).toBeInTheDocument();
    expect(screen.getByText(/giuseppe@example\.com/)).toBeInTheDocument();
    expect(screen.getByText(/Pronto per Musica/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /sincronizza ora/i }));
    await waitFor(() => {
      expect(api.syncSpotifyPodcasts).toHaveBeenCalledWith(false);
    });
    expect(
      await screen.findByText(/3 creati.*1 aggiornati/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /disconnetti/i }));
    await waitFor(() => {
      expect(api.disconnectSpotify).toHaveBeenCalledTimes(1);
    });
  });

  it("renders Spotify disconnected and unconfigured states and starts OAuth", async () => {
    vi.mocked(api.getPodcastIntegrationsStatus).mockResolvedValueOnce({
      ...connectedStatus,
      spotify: {
        ...connectedStatus.spotify,
        configured: true,
        connected: false,
        display_name: null,
        email: null,
        music_ready: false,
        last_synced_at: null,
      },
    });
    vi.mocked(api.startSpotifyOAuth).mockResolvedValueOnce({
      auth_url: "https://accounts.spotify.com/authorize?client_id=test",
    });

    const originalLocation = window.location;
    const assignMock = { href: "" };
    Object.defineProperty(window, "location", {
      configurable: true,
      value: assignMock,
    });

    try {
      renderWithQuery(<PodcastSyncSettingsCard />);

      expect(await screen.findByText("Non connesso")).toBeInTheDocument();
      expect(screen.queryByText(/Pronto per Musica/i)).not.toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: /collega spotify/i }));
      await waitFor(() => {
        expect(api.startSpotifyOAuth).toHaveBeenCalledTimes(1);
      });
      expect(assignMock.href).toBe(
        "https://accounts.spotify.com/authorize?client_id=test"
      );
    } finally {
      Object.defineProperty(window, "location", {
        configurable: true,
        value: originalLocation,
      });
    }
  });

  it("renders Spotify unconfigured state and last_sync_error alert when present", async () => {
    vi.mocked(api.getPodcastIntegrationsStatus).mockResolvedValueOnce({
      ...connectedStatus,
      spotify: {
        ...connectedStatus.spotify,
        configured: false,
        connected: false,
        music_ready: false,
      },
    });

    const { unmount } = renderWithQuery(<PodcastSyncSettingsCard />);
    expect(await screen.findByText("Non configurato")).toBeInTheDocument();
    expect(screen.getByText(/SPOTIFY_CLIENT_ID/i)).toBeInTheDocument();
    unmount();

    vi.mocked(api.getPodcastIntegrationsStatus).mockResolvedValueOnce({
      ...connectedStatus,
      spotify: {
        ...connectedStatus.spotify,
        last_sync_status: "error",
        last_sync_error: "Token Spotify scaduto",
      },
    });

    renderWithQuery(<PodcastSyncSettingsCard />);
    expect(await screen.findByText(/Token Spotify scaduto/i)).toBeInTheDocument();
  });

  it("rotates Apple Podcasts token, reveals plaintext token once with config.env snippet, and shows last sync telemetry", async () => {
    vi.mocked(api.rotateApplePodcastsToken).mockResolvedValueOnce({
      token: "apple-secret-token-999",
      token_masked: "appl...999",
      webhook_url:
        "https://api.example.com/api/v1/integrations/podcasts/apple/sync",
    });

    renderWithQuery(<PodcastSyncSettingsCard />);

    expect(await screen.findByText("apw_...7890")).toBeInTheDocument();
    expect(
      screen.getByText(/MacBook-Pro-Giuseppe\.local/)
    ).toBeInTheDocument();
    expect(screen.getByText(/4 creati/i)).toBeInTheDocument();
    expect(screen.getByText(/2 aggiornati/i)).toBeInTheDocument();
    expect(screen.getByText(/9 saltati/i)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /genera \/ ruota token/i })
    );

    expect(
      await screen.findByText("apple-secret-token-999")
    ).toBeInTheDocument();
    expect(screen.getByText(/mostrato una sola volta/i)).toBeInTheDocument();
    expect(
      screen.getByText(
        /ITERA_SYNC_URL=https:\/\/api\.example\.com\/api\/v1\/integrations\/podcasts\/apple\/sync/
      )
    ).toBeInTheDocument();
    expect(
      screen.getByText(/ITERA_PODCAST_WEBHOOK_TOKEN=apple-secret-token-999/)
    ).toBeInTheDocument();
  });

  it("toggles Apple Podcasts sync and saves shared anti-noise filter settings", async () => {
    vi.mocked(api.updatePodcastSyncSettings).mockResolvedValue({
      ...connectedStatus,
      apple_podcasts: {
        ...connectedStatus.apple_podcasts,
        enabled: false,
      },
      filters: {
        lookback_days: 365,
        min_played_seconds: 300,
        min_played_pct: 25,
      },
    });

    renderWithQuery(<PodcastSyncSettingsCard />);

    const toggle = (await screen.findByLabelText(
      /abilita sync apple podcasts/i
    )) as HTMLInputElement;
    expect(toggle.checked).toBe(true);
    fireEvent.click(toggle);

    fireEvent.change(screen.getByLabelText(/finestra temporale/i), {
      target: { value: "365" },
    });
    fireEvent.change(screen.getByLabelText(/ascolto minimo \(minuti\)/i), {
      target: { value: "5" },
    });
    fireEvent.change(screen.getByLabelText(/percentuale minima/i), {
      target: { value: "25" },
    });

    fireEvent.click(
      screen.getByRole("button", { name: /salva impostazioni/i })
    );

    await waitFor(() => {
      expect(api.updatePodcastSyncSettings).toHaveBeenCalledWith({
        apple_podcasts_enabled: false,
        lookback_days: 365,
        min_played_seconds: 300,
        min_played_pct: 25,
      });
    });
  });
});
