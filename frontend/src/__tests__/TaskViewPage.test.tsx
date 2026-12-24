import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Providers } from "@/components/Providers";
import { TaskViewPage } from "@/components/TaskViewPage";
import { FocusAdvisorCard } from "@/components/FocusAdvisorCard";
import { api } from "@/lib/api";
import { getTodayISO } from "@/lib/date";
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
    setLngLat() { return this; }
    addTo() { return this; }
    remove() { return this; }
  }
  class MockLngLatBounds {
    extend() { return this; }
    isEmpty() { return true; }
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
      updateTask: vi.fn(),
      parsePreview: vi.fn(),
      quickAddTask: vi.fn(),
      askFocusAdvisor: vi.fn(),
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

function makeTask(overrides: Partial<TaskOut> = {}): TaskOut {
  return {
    id: "t-1",
    title: "Task di test",
    description: null,
    status: "active",
    priority: 2,
    due_date: getTodayISO(),
    due_time: null,
    estimated_minutes: 30,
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

describe("TaskViewPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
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
    vi.mocked(api.askFocusAdvisor).mockResolvedValue({
      summary: "Focus consigliato",
      suggested_tasks: [],
      free_slots: [],
    } as never);
  });

  it("defaults to list view in today mode, preserves FocusAdvisorCard, and does not render CalendarAgendaPanel", async () => {
    const todayTask = makeTask({ id: "t-today", title: "Task di oggi" });
    vi.mocked(api.getTasks).mockResolvedValue([todayTask]);

    renderWithQuery(
      <TaskViewPage
        title="Oggi"
        queryParams={{ view: "today" }}
        mode="today"
        topSlot={<FocusAdvisorCard />}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Task di oggi")).toBeInTheDocument();
    });

    const listaBtn = screen.getByRole("button", { name: /lista/i });
    const calBtn = screen.getByRole("button", { name: /calendario/i });
    expect(listaBtn).toHaveAttribute("aria-pressed", "true");
    expect(calBtn).toHaveAttribute("aria-pressed", "false");

    // FocusAdvisorCard is rendered, CalendarAgendaPanel is not
    expect(screen.queryByTestId("calendar-agenda-panel")).not.toBeInTheDocument();
    expect(screen.queryByTestId("calendar-view-placeholder")).not.toBeInTheDocument();
    expect(screen.getByText(/focus advisor/i)).toBeInTheDocument();
  });

  it("toggles to calendar view and persists selection in localStorage", async () => {
    vi.mocked(api.getTasks).mockResolvedValue([makeTask()]);

    renderWithQuery(
      <TaskViewPage
        title="Oggi"
        queryParams={{ view: "today" }}
        mode="today"
      />
    );

    const calBtn = screen.getByRole("button", { name: /calendario/i });
    fireEvent.click(calBtn);

    expect(screen.getByTestId("timeline-calendar-view")).toBeInTheDocument();
    expect(localStorage.getItem("gtd_view_mode_today")).toBe("calendar");
  });

  it("supports HTML5 DnD in today mode to reschedule an overdue task to today", async () => {
    const overdueTask = makeTask({
      id: "t-overdue",
      title: "Task scaduto",
      due_date: "2020-01-01",
    });
    const todayTask = makeTask({
      id: "t-today",
      title: "Task di oggi",
      due_date: getTodayISO(),
    });
    vi.mocked(api.getTasks).mockResolvedValue([overdueTask, todayTask]);
    vi.mocked(api.updateTask).mockResolvedValue({
      ...overdueTask,
      due_date: getTodayISO(),
    });

    renderWithQuery(
      <TaskViewPage
        title="Oggi"
        queryParams={{ view: "today" }}
        mode="today"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Task scaduto")).toBeInTheDocument();
    });

    const overdueRow = screen.getByText("Task scaduto").closest("[draggable='true']");
    expect(overdueRow).not.toBeNull();

    const dataTransfer = {
      data: {} as Record<string, string>,
      effectAllowed: "move",
      dropEffect: "move",
      setData(k: string, v: string) {
        this.data[k] = v;
      },
      getData(k: string) {
        return this.data[k] || "";
      },
    };

    fireEvent.dragStart(overdueRow!, { dataTransfer });
    const todayZone = screen.getByTestId("drop-zone-today");
    fireEvent.dragOver(todayZone, { dataTransfer });
    fireEvent.drop(todayZone, { dataTransfer });

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith("t-overdue", {
        due_date: getTodayISO(),
      });
    });
  });

  it("supports HTML5 DnD in upcoming mode to move a task to another date group", async () => {
    const t1 = makeTask({
      id: "t-day1",
      title: "Task giorno 1",
      due_date: "2026-12-10",
    });
    const t2 = makeTask({
      id: "t-day2",
      title: "Task giorno 2",
      due_date: "2026-12-11",
    });
    vi.mocked(api.getTasks).mockResolvedValue([t1, t2]);
    vi.mocked(api.updateTask).mockResolvedValue({
      ...t1,
      due_date: "2026-12-11",
    });

    renderWithQuery(
      <TaskViewPage
        title="Prossimi 7 giorni"
        queryParams={{ view: "upcoming" }}
        mode="upcoming"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Task giorno 1")).toBeInTheDocument();
    });

    const row1 = screen.getByText("Task giorno 1").closest("[draggable='true']");
    expect(row1).not.toBeNull();

    const dataTransfer = {
      data: {} as Record<string, string>,
      effectAllowed: "move",
      dropEffect: "move",
      setData(k: string, v: string) {
        this.data[k] = v;
      },
      getData(k: string) {
        return this.data[k] || "";
      },
    };

    fireEvent.dragStart(row1!, { dataTransfer });
    const targetZone = screen.getByTestId("drop-zone-2026-12-11");
    fireEvent.dragOver(targetZone, { dataTransfer });
    fireEvent.drop(targetZone, { dataTransfer });

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith("t-day1", {
        due_date: "2026-12-11",
      });
    });
  });

  it("passes Mon-Sun start_date and end_date to useTasks in upcoming calendar mode and updates on week navigation", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      // Wednesday 2026-12-09 -> Mon 2026-12-07 .. Sun 2026-12-13
      vi.setSystemTime(new Date(2026, 11, 9, 10, 0, 0));
      vi.mocked(api.getTasks).mockResolvedValue([]);

      renderWithQuery(
        <TaskViewPage
          title="Prossimi 7 giorni"
          queryParams={{ view: "upcoming" }}
          mode="upcoming"
        />
      );

      // List mode first: no start_date / end_date
      await waitFor(() => {
        expect(api.getTasks).toHaveBeenCalledWith(
          expect.objectContaining({ view: "upcoming" })
        );
      });
      const firstCallArgs = vi.mocked(api.getTasks).mock.calls[0][0] as Record<
        string,
        unknown
      >;
      expect(firstCallArgs.start_date).toBeUndefined();
      expect(firstCallArgs.end_date).toBeUndefined();

      // Switch to calendar mode -> passes Mon-Sun range
      fireEvent.click(screen.getByRole("button", { name: /calendario/i }));
      await waitFor(() => {
        expect(api.getTasks).toHaveBeenCalledWith(
          expect.objectContaining({
            view: "upcoming",
            start_date: "2026-12-07",
            end_date: "2026-12-13",
          })
        );
      });

      // Navigate to next week -> updates start_date / end_date
      fireEvent.click(screen.getByRole("button", { name: /settimana succ/i }));
      await waitFor(() => {
        expect(api.getTasks).toHaveBeenCalledWith(
          expect.objectContaining({
            view: "upcoming",
            start_date: "2026-12-14",
            end_date: "2026-12-20",
          })
        );
      });
    } finally {
      vi.useRealTimers();
    }
  });

  it("supports 3-way Lista | Calendario | Mappa toggle, hides topSlot/list filters in map mode, and persists localStorage", async () => {
    const locatedTask = makeTask({
      id: "t-map-1",
      title: "Ritira pacco",
      resolved_location: {
        label: "Poste",
        address: "Via Roma 1",
        latitude: 38.09,
        longitude: 14.68,
        radius_meters: 150,
        monogram: "P",
        color: "#ec4899",
        place_id: "pl-1",
        is_saved_place: true,
      },
    });
    vi.mocked(api.getTasks).mockResolvedValue([locatedTask]);

    renderWithQuery(
      <TaskViewPage
        title="Oggi"
        queryParams={{ view: "today" }}
        mode="today"
        topSlot={<FocusAdvisorCard />}
      />
    );

    const mapBtn = screen.getByRole("button", { name: /^mappa$/i });
    expect(mapBtn).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(mapBtn);

    expect(mapBtn).toHaveAttribute("aria-pressed", "true");
    expect(localStorage.getItem("gtd_view_mode_today")).toBe("map");
    expect(screen.getByTestId("mission-map-view")).toBeInTheDocument();
    expect(screen.queryByText(/focus advisor/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/cerca attività/i)).not.toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Poste")).toBeInTheDocument();
    });
  });

  it("restores map view mode from localStorage on upcoming mode", async () => {
    localStorage.setItem("gtd_view_mode_upcoming", "map");
    vi.mocked(api.getTasks).mockResolvedValue([]);

    renderWithQuery(
      <TaskViewPage
        title="Prossimi 7 giorni"
        queryParams={{ view: "upcoming" }}
        mode="upcoming"
      />
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^mappa$/i })).toHaveAttribute(
        "aria-pressed",
        "true"
      );
    });
    expect(screen.getByTestId("mission-map-view")).toBeInTheDocument();
  });

  it("passes project defaultContext from top QuickAddBar in project view", async () => {
    vi.mocked(api.getTasks).mockResolvedValue([]);
    vi.mocked(api.quickAddTask).mockResolvedValueOnce({
      task: {
        id: "t-proj",
        title: "Nuova attività",
        description: null,
        status: "active",
        priority: 4,
        due_date: null,
        due_time: null,
        estimated_minutes: null,
        area_id: "a-1",
        project_id: "p-1",
        area_name: "Home",
        project_name: "AI Governance",
        postpone_count: 0,
        completed_at: null,
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T10:00:00Z",
      },
      warnings: [],
    });

    renderWithQuery(
      <TaskViewPage
        title="AI Governance"
        queryParams={{ project_id: "p-1" }}
      />
    );

    const input = screen.getByLabelText("Quick Add attività");
    fireEvent.change(input, { target: { value: "Nuova attività" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(api.quickAddTask).toHaveBeenCalledWith("Nuova attività", {
        default_project_id: "p-1",
      });
    });
  });
});
