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
import { Providers } from "@/components/Providers";
import { MissionMapView } from "@/components/MissionMapView";
import { api } from "@/lib/api";
import { getTodayISO, addDaysISO } from "@/lib/date";
import {
  GTA6_DARK_STYLE_URL,
  MAP_PERSPECTIVE_STORAGE_KEY,
  MAP_STYLE_STORAGE_KEY,
  MAPS_2D_STYLE_URL,
} from "@/lib/map-utils";
import type { AreaWithProjects, PendingVisitsOut, TaskOut } from "@/lib/types";

const mapMocks = vi.hoisted(() => {
  const styleLoadCallbacks: Array<() => void> = [];
  const activeSources = new Map<string, { setData: ReturnType<typeof vi.fn> }>();
  const activeLayers = new Set<string>();
  const sourceSetData = vi.fn();

  return {
    styleLoadCallbacks,
    activeSources,
    activeLayers,
    sourceSetData,
    constructorSpy: vi.fn(),
    setWorkerUrl: vi.fn(),
    fitBounds: vi.fn(),
    flyTo: vi.fn(),
    easeTo: vi.fn(),
    setStyle: vi.fn(() => {
      activeSources.clear();
      activeLayers.clear();
    }),
    addSource: vi.fn((id: string) => {
      activeSources.set(id, { setData: sourceSetData });
    }),
    addLayer: vi.fn((layer: { id: string }) => {
      activeLayers.add(layer.id);
    }),
    getSource: vi.fn((id: string) => activeSources.get(id)),
    getLayer: vi.fn((id: string) =>
      activeLayers.has(id) ? { id } : undefined
    ),
    setPaintProperty: vi.fn(),
    getStyle: vi.fn(() => ({
      layers: [
        { id: "background", type: "background" },
        { id: "water", type: "fill" },
        { id: "park", type: "fill" },
      ],
    })),
    getCanvas: vi.fn(() => ({ style: { cursor: "" } })),
    addControl: vi.fn(),
    remove: vi.fn(),
    off: vi.fn(),
    on: vi.fn((event: string, arg2: unknown) => {
      if (event === "style.load" && typeof arg2 === "function") {
        styleLoadCallbacks.push(arg2 as () => void);
        (arg2 as () => void)();
      }
    }),
    triggerStyleLoad: () => {
      for (const cb of [...styleLoadCallbacks]) {
        cb();
      }
    },
    markerRemove: vi.fn(),
  };
});

vi.mock("maplibre-gl", () => {
  class MockMap {
    constructor(options?: unknown) {
      mapMocks.constructorSpy(options);
    }
    on = mapMocks.on;
    off = mapMocks.off;
    getStyle = mapMocks.getStyle;
    setPaintProperty = mapMocks.setPaintProperty;
    setStyle = mapMocks.setStyle;
    getSource = mapMocks.getSource;
    addSource = mapMocks.addSource;
    getLayer = mapMocks.getLayer;
    addLayer = mapMocks.addLayer;
    getCanvas = mapMocks.getCanvas;
    fitBounds = mapMocks.fitBounds;
    flyTo = mapMocks.flyTo;
    easeTo = mapMocks.easeTo;
    addControl = mapMocks.addControl;
    remove = mapMocks.remove;
  }

  class MockMarker {
    private el: HTMLElement;
    constructor(opts?: { element?: HTMLElement }) {
      this.el = opts?.element ?? document.createElement("div");
    }
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
    remove() {
      mapMocks.markerRemove();
      return this;
    }
    getElement() {
      return this.el;
    }
  }

  class MockLngLatBounds {
    private empty = true;
    extend() {
      this.empty = false;
      return this;
    }
    isEmpty() {
      return this.empty;
    }
  }

  class MockNavigationControl {}

  return {
    default: {
      Map: MockMap,
      Marker: MockMarker,
      LngLatBounds: MockLngLatBounds,
      NavigationControl: MockNavigationControl,
      setWorkerUrl: mapMocks.setWorkerUrl,
    },
    Map: MockMap,
    Marker: MockMarker,
    LngLatBounds: MockLngLatBounds,
    NavigationControl: MockNavigationControl,
    setWorkerUrl: mapMocks.setWorkerUrl,
  };
});

vi.mock("maplibre-gl/dist/maplibre-gl.css", () => ({}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getPendingVisits: vi.fn(),
      getLocationSettings: vi.fn(),
      getPlaces: vi.fn(),
      completeTask: vi.fn(),
      createTask: vi.fn(),
      resolveVisit: vi.fn(),
      checkinLocation: vi.fn(),
      importTimelineJson: vi.fn(),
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

const AREAS: AreaWithProjects[] = [
  {
    id: "a-lavoro",
    name: "Lavoro",
    slug: "lavoro",
    icon: null,
    color: "#3b82f6",
    sort_order: 1,
    task_count: 2,
    projects: [],
  },
  {
    id: "a-home",
    name: "Casa",
    slug: "home",
    icon: null,
    color: "#10b981",
    sort_order: 2,
    task_count: 1,
    projects: [],
  },
];

function makeTask(overrides: Partial<TaskOut> = {}): TaskOut {
  return {
    id: "t-1",
    title: "Task di test",
    description: null,
    status: "active",
    priority: 3,
    due_date: getTodayISO(),
    due_time: null,
    estimated_minutes: 20,
    area_id: "a-lavoro",
    project_id: null,
    goal_id: null,
    area_name: "Lavoro",
    project_name: null,
    postpone_count: 0,
    completed_at: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

const TASKS: TaskOut[] = [
  makeTask({
    id: "t-comune-1",
    title: "Protocollo delibera",
    description: "Portare copia firmata allo sportello 2",
    priority: 1,
    due_date: getTodayISO(),
    due_time: "10:30:00",
    area_id: "a-lavoro",
    project_id: "p-pratiche",
    goal_id: "g-1",
    place_id: "pl-comune",
    resolved_location: {
      label: "Comune di Torrenova",
      address: "Via Nazionale 12, Torrenova",
      latitude: 38.091,
      longitude: 14.681,
      radius_meters: 150,
      monogram: "C",
      color: "#ec4899",
      place_id: "pl-comune",
      is_saved_place: true,
    },
  }),
  makeTask({
    id: "t-comune-2",
    title: "Ritira modulo",
    priority: 3,
    due_date: addDaysISO(3),
    area_id: "a-lavoro",
    place_id: "pl-comune",
    resolved_location: {
      label: "Comune di Torrenova",
      address: "Via Nazionale 12, Torrenova",
      latitude: 38.091,
      longitude: 14.681,
      radius_meters: 200,
      monogram: "C",
      color: "#ec4899",
      place_id: "pl-comune",
      is_saved_place: true,
    },
  }),
  makeTask({
    id: "t-farmacia",
    title: "Ritirare ricetta",
    priority: 2,
    due_date: null,
    area_id: "a-home",
    area_name: "Casa",
    resolved_location: {
      label: "Farmacia Centrale",
      address: "Piazza Garibaldi 4",
      latitude: 38.12,
      longitude: 14.72,
      radius_meters: 100,
      monogram: "F",
      color: "#10b981",
      place_id: null,
      is_saved_place: false,
    },
  }),
  makeTask({
    id: "t-unlocated",
    title: "Telefonare a commercialista",
    priority: 2,
    due_date: getTodayISO(),
    area_id: "a-lavoro",
    resolved_location: null,
  }),
];

const PENDING_VISITS: PendingVisitsOut = {
  total_pending_tasks: 1,
  groups: [
    {
      group_key: "place:pl-comune",
      place_id: "pl-comune",
      location_label: "Comune di Torrenova",
      monogram: "C",
      color: "#ec4899",
      latitude: 38.091,
      longitude: 14.681,
      source: "owntracks",
      arrived_at: "2026-12-14T10:00:00Z",
      departed_at: null,
      dwell_seconds: 480,
      visits: [
        {
          visit_id: "v-comune-1",
          task_id: "t-comune-1",
          task_title: "Protocollo delibera",
          task_status: "active",
          task_priority: 1,
          task_due_date: getTodayISO(),
          area_id: "a-lavoro",
          area_name: "Lavoro",
          project_id: "p-pratiche",
          project_name: "Pratiche",
          goal_id: "g-1",
          goal_title: null,
          arrived_at: "2026-12-14T10:00:00Z",
          departed_at: null,
          dwell_seconds: 480,
          min_distance_meters: 12,
          source: "owntracks",
        },
      ],
    },
  ],
};

describe("MissionMapView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    mapMocks.styleLoadCallbacks.length = 0;
    mapMocks.activeSources.clear();
    mapMocks.activeLayers.clear();
    vi.mocked(api.getPendingVisits).mockResolvedValue(PENDING_VISITS);
    vi.mocked(api.getLocationSettings).mockResolvedValue({
      enabled: true,
      webhook_configured: true,
      webhook_url: "http://localhost:8000/api/v1/locations/webhook/owntracks",
      webhook_token_masked: "tok***123",
      min_dwell_seconds: 120,
      default_radius_meters: 150,
      revisit_cooldown_minutes: 120,
      places_provider: "photon",
      last_position: {
        latitude: 38.09,
        longitude: 14.68,
        accuracy_meters: 15,
        recorded_at: "2026-12-14T10:05:00Z",
        source: "owntracks",
      },
    });
    vi.mocked(api.getPlaces).mockResolvedValue([]);
    vi.mocked(api.completeTask).mockResolvedValue(
      makeTask({ id: "t-farmacia", status: "done" })
    );
    vi.mocked(api.createTask).mockResolvedValue(
      makeTask({ id: "t-followup", title: "Follow-up test" })
    );
    vi.mocked(api.resolveVisit).mockResolvedValue({
      visit: {
        id: "v-comune-1",
        task_id: "t-comune-1",
        place_id: "pl-comune",
        location_label: "Comune di Torrenova",
        latitude: 38.091,
        longitude: 14.681,
        source: "owntracks",
        arrived_at: "2026-12-14T10:00:00Z",
        departed_at: null,
        dwell_seconds: 480,
        min_distance_meters: 12,
        status: "completed",
        resolved_at: "2026-12-14T10:15:00Z",
        followup_task_id: null,
        created_at: "2026-12-14T10:00:00Z",
        updated_at: "2026-12-14T10:15:00Z",
      },
      completed_task: null,
      followup_task: null,
    });
  });

  it("renders wide GTA viewport, groups clusters, shows distance, and opens Mission Brief Card with Naviga link", async () => {
    const onSelectTask = vi.fn();
    renderWithApp(
      <MissionMapView
        tasks={TASKS}
        areas={AREAS}
        onSelectTask={onSelectTask}
        scopeLabel="Tutte le missioni"
      />
    );

    const wrapper = screen.getByTestId("mission-map-view");
    expect(wrapper).toHaveAttribute("data-calendar-wide", "true");
    expect(screen.getByText("Tutte le missioni")).toBeInTheDocument();
    expect(screen.getByText(/2 zone · 3 missioni/i)).toBeInTheDocument();

    const zoneDock = screen.getByRole("region", { name: /zone missione/i });
    const comuneBtn = within(zoneDock).getByRole("button", {
      name: /comune di torrenova/i,
    });
    expect(comuneBtn).toBeInTheDocument();

    // Distance from last_position (38.09, 14.68) to (38.091, 14.681) ~141 m
    await waitFor(() => {
      expect(within(comuneBtn).getByText(/\d+\s*m/i)).toBeInTheDocument();
    });

    fireEvent.click(comuneBtn);

    const briefCard = screen.getByRole("region", {
      name: /mission brief comune di torrenova/i,
    });
    expect(briefCard).toBeInTheDocument();
    expect(within(briefCard).getByText("Via Nazionale 12, Torrenova")).toBeInTheDocument();
    expect(within(briefCard).getByText("Protocollo delibera")).toBeInTheDocument();
    expect(within(briefCard).getByText("Ritira modulo")).toBeInTheDocument();
    expect(within(briefCard).getByText("200 m")).toBeInTheDocument();

    const navLinks = within(briefCard).getAllByRole("link", {
      name: /naviga/i,
    });
    expect(navLinks[0]).toHaveAttribute(
      "href",
      "https://www.google.com/maps/dir/?api=1&destination=38.091,14.681"
    );
    expect(navLinks[0]).toHaveAttribute("target", "_blank");

    const detailButtons = within(briefCard).getAllByRole("button", {
      name: /dettagli/i,
    });
    fireEvent.click(detailButtons[0]);
    expect(onSelectTask).toHaveBeenCalledWith(
      expect.objectContaining({ id: "t-comune-1" })
    );
  });

  it("completes task with pending visit via resolveVisit and regular task with inline follow-up via completeTask + createTask", async () => {
    renderWithApp(
      <MissionMapView
        tasks={TASKS}
        areas={AREAS}
        onSelectTask={vi.fn()}
        scopeLabel="Tutte le missioni"
      />
    );

    const zoneDock = screen.getByRole("region", { name: /zone missione/i });

    // 1) Task WITH pending visit -> resolveVisit
    await screen.findByText(/1 visita da confermare/i);
    fireEvent.click(
      within(zoneDock).getByRole("button", { name: /comune di torrenova/i })
    );
    const briefComune = screen.getByRole("region", {
      name: /mission brief comune di torrenova/i,
    });
    expect(within(briefComune).getByText(/visita rilevata/i)).toBeInTheDocument();
    const completeBtns = within(briefComune).getAllByRole("button", {
      name: /^completa$/i,
    });
    fireEvent.click(completeBtns[0]);
    fireEvent.click(
      within(briefComune).getByRole("button", {
        name: /completa senza follow-up/i,
      })
    );

    await waitFor(() => {
      expect(api.resolveVisit).toHaveBeenCalledWith("v-comune-1", {
        action: "complete",
      });
    });
    expect(api.completeTask).not.toHaveBeenCalled();

    // 2) Task WITHOUT pending visit -> completeTask + inline follow-up createTask
    fireEvent.click(
      within(zoneDock).getByRole("button", { name: /farmacia centrale/i })
    );
    const briefFarmacia = screen.getByRole("region", {
      name: /mission brief farmacia centrale/i,
    });
    fireEvent.click(
      within(briefFarmacia).getByRole("button", { name: /^completa$/i })
    );
    fireEvent.change(
      within(briefFarmacia).getByLabelText(/titolo follow-up/i),
      {
        target: { value: "Iniziare terapia" },
      }
    );
    fireEvent.click(
      within(briefFarmacia).getByRole("button", {
        name: /completa \+ aggiungi follow-up/i,
      })
    );

    await waitFor(() => {
      expect(api.completeTask).toHaveBeenCalledWith("t-farmacia");
      expect(api.createTask).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Iniziare terapia",
          area_id: "a-home",
        })
      );
    });
  });

  it("filters by Area, Priority, Timeframe (when enabled), and Solo visite pendenti", async () => {
    renderWithApp(
      <MissionMapView
        tasks={TASKS}
        areas={AREAS}
        onSelectTask={vi.fn()}
        showTimeframeFilter
      />
    );

    const zoneDock = screen.getByRole("region", { name: /zone missione/i });
    expect(
      within(zoneDock).getByRole("button", { name: /comune di torrenova/i })
    ).toBeInTheDocument();
    expect(
      within(zoneDock).getByRole("button", { name: /farmacia centrale/i })
    ).toBeInTheDocument();

    // Filter by Area Casa -> only Farmacia Centrale remains
    const areaGroup = screen.getByRole("group", { name: /filtra per area/i });
    fireEvent.click(within(areaGroup).getByRole("button", { name: /area casa/i }));
    expect(
      within(zoneDock).queryByRole("button", { name: /comune di torrenova/i })
    ).not.toBeInTheDocument();
    expect(
      within(zoneDock).getByRole("button", { name: /farmacia centrale/i })
    ).toBeInTheDocument();

    // Reset Area to Tutte
    fireEvent.click(
      within(areaGroup).getByRole("button", { name: /tutte le aree/i })
    );

    // Filter by Priority P1 -> only Comune di Torrenova remains
    const prioGroup = screen.getByRole("group", {
      name: /filtra per priorità/i,
    });
    fireEvent.click(within(prioGroup).getByRole("button", { name: "P1" }));
    expect(
      within(zoneDock).getByRole("button", { name: /comune di torrenova/i })
    ).toBeInTheDocument();
    expect(
      within(zoneDock).queryByRole("button", { name: /farmacia centrale/i })
    ).not.toBeInTheDocument();

    // Reset Priority
    fireEvent.click(within(prioGroup).getByRole("button", { name: /tutte/i }));

    // Filter by Timeframe "Senza data" -> only Farmacia Centrale has due_date: null
    const timeframeGroup = screen.getByRole("group", {
      name: /filtra per periodo/i,
    });
    fireEvent.click(
      within(timeframeGroup).getByRole("button", { name: /senza data/i })
    );
    expect(
      within(zoneDock).queryByRole("button", { name: /comune di torrenova/i })
    ).not.toBeInTheDocument();
    expect(
      within(zoneDock).getByRole("button", { name: /farmacia centrale/i })
    ).toBeInTheDocument();

    // Reset Timeframe and toggle Solo visite pendenti
    fireEvent.click(
      within(timeframeGroup).getByRole("button", { name: /tutte/i })
    );
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /solo visite pendenti/i })
      ).toBeInTheDocument();
    });
    fireEvent.click(
      screen.getByRole("button", { name: /solo visite pendenti/i })
    );
    expect(
      within(zoneDock).getByRole("button", { name: /comune di torrenova/i })
    ).toBeInTheDocument();
    expect(
      within(zoneDock).queryByRole("button", { name: /farmacia centrale/i })
    ).not.toBeInTheDocument();
  });

  it("opens unlocated tasks slide panel, VisitResolutionModal, PlacesManagerDrawer, and performs browser checkin", async () => {
    const onSelectTask = vi.fn();
    vi.mocked(api.checkinLocation).mockResolvedValue({
      last_position: {
        latitude: 38.091,
        longitude: 14.681,
        accuracy_meters: 12,
        recorded_at: "2026-12-14T10:10:00Z",
        source: "browser_checkin",
      },
      matched_count: 1,
      pending_visits: [],
    });

    const getCurrentPosition = vi.fn((success: PositionCallback) => {
      success({
        coords: {
          latitude: 38.091,
          longitude: 14.681,
          accuracy: 12,
          altitude: null,
          altitudeAccuracy: null,
          heading: null,
          speed: null,
          toJSON: () => ({}),
        },
        timestamp: Date.now(),
        toJSON: () => ({}),
      });
    });
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition },
    });

    renderWithApp(
      <MissionMapView
        tasks={TASKS}
        areas={AREAS}
        onSelectTask={onSelectTask}
      />
    );

    // Unlocated tasks panel
    const unlocatedBtn = screen.getByRole("button", {
      name: /1 senza luogo/i,
    });
    fireEvent.click(unlocatedBtn);
    const unlocatedTaskBtn = screen.getByRole("button", {
      name: /telefonare a commercialista/i,
    });
    fireEvent.click(unlocatedTaskBtn);
    expect(onSelectTask).toHaveBeenCalledWith(
      expect.objectContaining({ id: "t-unlocated" })
    );

    // Pending visits modal
    const pendingBtn = await screen.findByRole("button", {
      name: /1 visita da confermare/i,
    });
    fireEvent.click(pendingBtn);
    expect(
      await screen.findByRole("dialog", { name: /visite rilevate/i })
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /chiudi modale visite/i })
    );

    // Verifica posizione check-in
    fireEvent.click(
      screen.getByRole("button", { name: /verifica posizione/i })
    );
    await waitFor(() => {
      expect(api.checkinLocation).toHaveBeenCalledWith({
        latitude: 38.091,
        longitude: 14.681,
        accuracy_meters: 12,
      });
    });
    expect(await screen.findByText(/1 visite rilevate/i)).toBeInTheDocument();

    // Places drawer
    fireEvent.click(screen.getByRole("button", { name: /^luoghi$/i }));
    expect(
      await screen.findByRole("dialog", { name: /libreria luoghi/i })
    ).toBeInTheDocument();
  });

  it("imports Timeline JSON from quick upload button in top tactical bar", async () => {
    vi.mocked(api.importTimelineJson).mockResolvedValue({
      segments_scanned: 5,
      visits_matched: 2,
      pending_created: 1,
    });

    renderWithApp(
      <MissionMapView tasks={TASKS} areas={AREAS} onSelectTask={vi.fn()} />
    );

    const fileInput = screen.getByLabelText(
      /importa timeline json/i
    ) as HTMLInputElement;
    const file = new File([JSON.stringify({ semanticSegments: [] })], "Timeline.json", {
      type: "application/json",
    });
    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      expect(api.importTimelineJson).toHaveBeenCalledWith(
        JSON.stringify({ semanticSegments: [] }),
        7
      );
    });
  });

  it("recenters map bounds on Ricentra and displays warning toast on geolocation denial", async () => {
    const getCurrentPosition = vi.fn(
      (_success: PositionCallback, error?: PositionErrorCallback | null) => {
        error?.({
          code: 1,
          message: "Permission denied",
          PERMISSION_DENIED: 1,
          POSITION_UNAVAILABLE: 2,
          TIMEOUT: 3,
        });
      }
    );
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition },
    });

    renderWithApp(
      <MissionMapView tasks={TASKS} areas={AREAS} onSelectTask={vi.fn()} />
    );

    await waitFor(() => {
      expect(mapMocks.fitBounds).toHaveBeenCalled();
    });

    mapMocks.fitBounds.mockClear();
    fireEvent.click(screen.getByRole("button", { name: /ricentra/i }));
    expect(mapMocks.fitBounds).toHaveBeenCalledTimes(1);

    fireEvent.click(
      screen.getByRole("button", { name: /verifica posizione/i })
    );
    expect(
      await screen.findByText(/permesso posizione negato dal browser/i)
    ).toBeInTheDocument();
  });

  it("defaults to Maps 2D style and flat 2D perspective on initialization", async () => {
    renderWithApp(
      <MissionMapView tasks={TASKS} areas={AREAS} onSelectTask={vi.fn()} />
    );

    const mapsBtn = screen.getByTestId("map-style-maps");
    const gta6Btn = screen.getByTestId("map-style-gta6");
    const perspectiveBtn = screen.getByTestId("map-perspective-toggle");

    expect(mapsBtn).toHaveAttribute("aria-pressed", "true");
    expect(gta6Btn).toHaveAttribute("aria-pressed", "false");
    expect(perspectiveBtn).toHaveAttribute("aria-pressed", "false");
    expect(perspectiveBtn).toHaveTextContent(/2d/i);

    await waitFor(() => {
      expect(mapMocks.setWorkerUrl).toHaveBeenCalledWith(
        "/maplibre-gl-worker.js"
      );
      expect(mapMocks.constructorSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          style: MAPS_2D_STYLE_URL,
          pitch: 0,
          bearing: 0,
        })
      );
    });

    await waitFor(() => {
      expect(mapMocks.fitBounds).toHaveBeenCalledWith(
        expect.anything(),
        expect.objectContaining({
          pitch: 0,
          bearing: 0,
        })
      );
    });
  });

  it("switches to GTA 6 style, persists preference, re-populates zones on style.load, and avoids duplicate layer listeners", async () => {
    renderWithApp(
      <MissionMapView tasks={TASKS} areas={AREAS} onSelectTask={vi.fn()} />
    );

    await waitFor(() => {
      expect(mapMocks.sourceSetData).toHaveBeenCalledTimes(1);
    });
    expect(mapMocks.addSource).toHaveBeenCalledTimes(1);

    const clickRegistrationsBefore = mapMocks.on.mock.calls.filter(
      ([event, layer]) => event === "click" && layer === "mission-zones-fill"
    ).length;
    expect(clickRegistrationsBefore).toBe(1);

    mapMocks.sourceSetData.mockClear();
    mapMocks.addSource.mockClear();
    mapMocks.addLayer.mockClear();
    mapMocks.setPaintProperty.mockClear();

    fireEvent.click(screen.getByTestId("map-style-gta6"));

    expect(localStorage.getItem(MAP_STYLE_STORAGE_KEY)).toBe("gta6");
    expect(screen.getByTestId("map-style-gta6")).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(screen.getByTestId("map-style-maps")).toHaveAttribute(
      "aria-pressed",
      "false"
    );
    expect(mapMocks.setStyle).toHaveBeenCalledWith(GTA6_DARK_STYLE_URL);

    // Simulate MapLibre emitting style.load after loading GTA6 dark style
    mapMocks.triggerStyleLoad();

    await waitFor(() => {
      expect(mapMocks.sourceSetData).toHaveBeenCalledTimes(1);
    });
    expect(mapMocks.addSource).toHaveBeenCalledWith(
      "mission-zones",
      expect.objectContaining({ type: "geojson" })
    );
    expect(mapMocks.addLayer).toHaveBeenCalledWith(
      expect.objectContaining({ id: "mission-zones-fill" })
    );
    expect(mapMocks.addLayer).toHaveBeenCalledWith(
      expect.objectContaining({ id: "mission-zones-line" })
    );
    expect(mapMocks.setPaintProperty).toHaveBeenCalledWith(
      "water",
      "fill-color",
      "#0b1026"
    );
    expect(mapMocks.sourceSetData).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "FeatureCollection",
        features: expect.arrayContaining([
          expect.objectContaining({
            properties: expect.objectContaining({ key: "place:pl-comune" }),
          }),
        ]),
      })
    );

    const clickRegistrationsAfter = mapMocks.on.mock.calls.filter(
      ([event, layer]) => event === "click" && layer === "mission-zones-fill"
    ).length;
    expect(clickRegistrationsAfter).toBe(1);

    // Switching back to Maps 2D
    fireEvent.click(screen.getByTestId("map-style-maps"));
    expect(localStorage.getItem(MAP_STYLE_STORAGE_KEY)).toBe("maps");
    expect(mapMocks.setStyle).toHaveBeenCalledWith(MAPS_2D_STYLE_URL);
  });

  it("toggles 2D and 3D camera perspective via easeTo, persists localStorage, and preserves tilt on Recenter", async () => {
    renderWithApp(
      <MissionMapView tasks={TASKS} areas={AREAS} onSelectTask={vi.fn()} />
    );

    await waitFor(() => {
      expect(mapMocks.fitBounds).toHaveBeenCalled();
    });

    const toggleBtn = screen.getByTestId("map-perspective-toggle");
    fireEvent.click(toggleBtn);

    expect(mapMocks.easeTo).toHaveBeenCalledWith({
      pitch: 48,
      bearing: -15,
      duration: 450,
    });
    expect(localStorage.getItem(MAP_PERSPECTIVE_STORAGE_KEY)).toBe("3d");
    expect(toggleBtn).toHaveAttribute("aria-pressed", "true");
    expect(toggleBtn).toHaveTextContent(/3d/i);

    mapMocks.fitBounds.mockClear();
    fireEvent.click(screen.getByRole("button", { name: /ricentra/i }));
    expect(mapMocks.fitBounds).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        pitch: 48,
        bearing: -15,
      })
    );

    fireEvent.click(toggleBtn);
    expect(mapMocks.easeTo).toHaveBeenCalledWith({
      pitch: 0,
      bearing: 0,
      duration: 450,
    });
    expect(localStorage.getItem(MAP_PERSPECTIVE_STORAGE_KEY)).toBe("2d");
    expect(toggleBtn).toHaveAttribute("aria-pressed", "false");
    expect(toggleBtn).toHaveTextContent(/2d/i);

    mapMocks.fitBounds.mockClear();
    fireEvent.click(screen.getByRole("button", { name: /ricentra/i }));
    expect(mapMocks.fitBounds).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        pitch: 0,
        bearing: 0,
      })
    );
  });

  it("restores persisted localStorage style and perspective preferences on mount", async () => {
    localStorage.setItem(MAP_STYLE_STORAGE_KEY, "gta6");
    localStorage.setItem(MAP_PERSPECTIVE_STORAGE_KEY, "3d");

    renderWithApp(
      <MissionMapView tasks={TASKS} areas={AREAS} onSelectTask={vi.fn()} />
    );

    expect(screen.getByTestId("map-style-gta6")).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(screen.getByTestId("map-style-maps")).toHaveAttribute(
      "aria-pressed",
      "false"
    );
    expect(screen.getByTestId("map-perspective-toggle")).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(screen.getByTestId("map-perspective-toggle")).toHaveTextContent(
      /3d/i
    );

    await waitFor(() => {
      expect(mapMocks.constructorSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          style: GTA6_DARK_STYLE_URL,
          pitch: 48,
          bearing: -15,
        })
      );
    });

    await waitFor(() => {
      expect(mapMocks.fitBounds).toHaveBeenCalledWith(
        expect.anything(),
        expect.objectContaining({
          pitch: 48,
          bearing: -15,
        })
      );
    });
    expect(mapMocks.setPaintProperty).toHaveBeenCalledWith(
      "water",
      "fill-color",
      "#0b1026"
    );
  });
});
