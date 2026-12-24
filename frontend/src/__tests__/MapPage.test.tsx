import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  render,
  screen,
  fireEvent,
  waitFor,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import MapPage from "@/app/map/page";
import { Providers } from "@/components/Providers";
import { api } from "@/lib/api";
import type { TaskOut } from "@/lib/types";

vi.mock("maplibre-gl", () => {
  class MockMap {
    on = vi.fn();
    getStyle = vi.fn(() => ({ layers: [] }));
    setPaintProperty = vi.fn();
    getSource = vi.fn();
    addSource = vi.fn();
    getLayer = vi.fn();
    addLayer = vi.fn();
    fitBounds = vi.fn();
    flyTo = vi.fn();
    addControl = vi.fn();
    remove = vi.fn();
  }
  class MockMarker {
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
    remove() {
      return this;
    }
  }
  class MockLngLatBounds {
    extend() {
      return this;
    }
    isEmpty() {
      return true;
    }
  }
  class MockNavigationControl {}
  return {
    default: {
      Map: MockMap,
      Marker: MockMarker,
      LngLatBounds: MockLngLatBounds,
      NavigationControl: MockNavigationControl,
    },
    Map: MockMap,
    Marker: MockMarker,
    LngLatBounds: MockLngLatBounds,
    NavigationControl: MockNavigationControl,
  };
});

vi.mock("maplibre-gl/dist/maplibre-gl.css", () => ({}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getTasks: vi.fn(),
      getAreas: vi.fn(),
      getPlaces: vi.fn(),
      getGoals: vi.fn(),
      getPendingVisits: vi.fn(),
      getLocationSettings: vi.fn(),
    },
  };
});

function renderWithApp(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <Providers>{ui}</Providers>
    </QueryClientProvider>
  );
}

function makeTask(overrides: Partial<TaskOut> = {}): TaskOut {
  return {
    id: "t-1",
    title: "Task test",
    description: null,
    status: "active",
    priority: 3,
    due_date: null,
    due_time: null,
    estimated_minutes: null,
    area_id: null,
    project_id: null,
    goal_id: null,
    area_name: null,
    project_name: null,
    postpone_count: 0,
    completed_at: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

describe("/map page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue([]);
    vi.mocked(api.getPlaces).mockResolvedValue([]);
    vi.mocked(api.getGoals).mockResolvedValue([]);
    vi.mocked(api.getPendingVisits).mockResolvedValue({
      groups: [],
      total_pending_tasks: 0,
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
  });

  it("loads all open tasks (including undated), excludes done tasks, renders timeframe filter, and opens TaskDetailDrawer", async () => {
    vi.mocked(api.getTasks).mockResolvedValue([
      makeTask({
        id: "t-undated",
        title: "Comprare lampadine",
        due_date: null,
        resolved_location: {
          label: "Ferramenta",
          address: "Via Corso 5",
          latitude: 38.09,
          longitude: 14.68,
          radius_meters: 150,
          monogram: "F",
          color: "#06b6d4",
          place_id: "pl-ferr",
          is_saved_place: true,
        },
      }),
      makeTask({
        id: "t-done",
        title: "Già fatto",
        status: "done",
        resolved_location: {
          label: "Banca",
          address: null,
          latitude: 38.11,
          longitude: 14.7,
          radius_meters: 150,
          monogram: "B",
          color: "#ec4899",
          place_id: "pl-banca",
          is_saved_place: true,
        },
      }),
    ]);

    renderWithApp(<MapPage />);

    await waitFor(() => {
      expect(api.getTasks).toHaveBeenCalledWith({ view: "all" });
    });

    const zoneDock = await screen.findByRole("region", {
      name: /zone missione/i,
    });
    expect(
      within(zoneDock).getByRole("button", { name: /ferramenta/i })
    ).toBeInTheDocument();
    expect(
      within(zoneDock).queryByRole("button", { name: /banca/i })
    ).not.toBeInTheDocument();

    expect(
      screen.getByRole("group", { name: /filtra per periodo/i })
    ).toBeInTheDocument();

    fireEvent.click(
      within(zoneDock).getByRole("button", { name: /ferramenta/i })
    );
    fireEvent.click(screen.getByRole("button", { name: /dettagli/i }));

    expect(
      await screen.findByRole("dialog", { name: /dettagli attività/i })
    ).toBeInTheDocument();
  });
});
