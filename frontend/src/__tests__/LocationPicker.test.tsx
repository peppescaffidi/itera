import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  EMPTY_LOCATION_VALUE,
  LocationPicker,
  type LocationPickerValue,
} from "@/components/LocationPicker";
import { PlacesManagerDrawer } from "@/components/PlacesManagerDrawer";
import { TaskDetailDrawer } from "@/components/TaskDetailDrawer";
import { TaskRow } from "@/components/TaskRow";
import { api } from "@/lib/api";
import type { AreaWithProjects, PlaceOut, TaskOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn(),
      getGoals: vi.fn(),
      getPlaces: vi.fn(),
      createPlace: vi.fn(),
      updatePlace: vi.fn(),
      deletePlace: vi.fn(),
      searchLocations: vi.fn(),
      updateTask: vi.fn(),
      deleteTask: vi.fn(),
    },
  };
});

const mockAreas: AreaWithProjects[] = [
  {
    id: "a-lavoro",
    name: "Lavoro",
    slug: "lavoro",
    icon: "briefcase",
    color: "#3b82f6",
    sort_order: 1,
    task_count: 2,
    projects: [],
  },
];

const mockPlaces: PlaceOut[] = [
  {
    id: "pl-comune",
    name: "Comune di Torrenova",
    slug: "comune",
    address: "Piazza Autonomia 1, Torrenova",
    latitude: 38.0912,
    longitude: 14.6821,
    radius_meters: 150,
    monogram: "C",
    color: "#ec4899",
    area_id: "a-lavoro",
    area_name: "Lavoro",
    external_place_id: null,
    is_archived: false,
    open_task_count: 3,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  },
  {
    id: "pl-kiosk",
    name: "Kiosk Ufficio",
    slug: "kiosk",
    address: "Via Roma 10",
    latitude: 38.1,
    longitude: 14.7,
    radius_meters: 200,
    monogram: "Kk",
    color: "#06b6d4",
    area_id: "a-lavoro",
    area_name: "Lavoro",
    external_place_id: null,
    is_archived: false,
    open_task_count: 0,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  },
];

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

function ControlledPicker({
  initial = EMPTY_LOCATION_VALUE,
  onValue,
  onManagePlaces,
}: {
  initial?: LocationPickerValue;
  onValue?: (v: LocationPickerValue) => void;
  onManagePlaces?: () => void;
}) {
  const [value, setValue] = React.useState<LocationPickerValue>(initial);
  return (
    <LocationPicker
      value={value}
      onChange={(next) => {
        setValue(next);
        onValue?.(next);
      }}
      onManagePlaces={onManagePlaces}
    />
  );
}

describe("LocationPicker, PlacesManagerDrawer & Task Integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue(mockAreas);
    vi.mocked(api.getGoals).mockResolvedValue([]);
    vi.mocked(api.getPlaces).mockResolvedValue(mockPlaces);
  });

  it("selects a saved place and supports inline monogram, radius, and clear", async () => {
    const onValue = vi.fn();
    renderWithQuery(<ControlledPicker onValue={onValue} />);

    const placeBtn = await screen.findByRole("button", {
      name: /comune di torrenova/i,
    });
    fireEvent.click(placeBtn);

    expect(onValue).toHaveBeenLastCalledWith(
      expect.objectContaining({
        place_id: "pl-comune",
        location_monogram: "C",
        location_radius_meters: 150,
      })
    );

    const monogramInput = screen.getByLabelText(/sigla gta/i);
    fireEvent.change(monogramInput, { target: { value: "Ct" } });
    expect(onValue).toHaveBeenLastCalledWith(
      expect.objectContaining({
        place_id: "pl-comune",
        location_monogram: "Ct",
      })
    );

    fireEvent.click(screen.getByRole("button", { name: "300m" }));
    expect(onValue).toHaveBeenLastCalledWith(
      expect.objectContaining({
        location_radius_meters: 300,
      })
    );

    fireEvent.click(screen.getByRole("button", { name: /rimuovi luogo/i }));
    expect(onValue).toHaveBeenLastCalledWith(EMPTY_LOCATION_VALUE);
  });

  it("searches geocoding API and allows ad-hoc use or 1-click save to library", async () => {
    const onValue = vi.fn();
    vi.mocked(api.searchLocations).mockResolvedValue({
      provider: "google_places",
      results: [
        {
          provider: "google_places",
          external_place_id: "gp-123",
          name: "Poste Italiane Torrenova",
          address: "Via Nazionale 44, Torrenova",
          latitude: 38.094,
          longitude: 14.685,
        },
      ],
    });
    vi.mocked(api.createPlace).mockResolvedValueOnce({
      id: "pl-poste",
      name: "Poste Italiane Torrenova",
      slug: "poste-italiane-torrenova",
      address: "Via Nazionale 44, Torrenova",
      latitude: 38.094,
      longitude: 14.685,
      radius_meters: 150,
      monogram: "P",
      color: null,
      area_id: null,
      area_name: null,
      external_place_id: "gp-123",
      is_archived: false,
      open_task_count: 0,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    });

    renderWithQuery(<ControlledPicker onValue={onValue} />);

    fireEvent.click(
      screen.getByRole("button", { name: /cerca indirizzo \/ poi/i })
    );
    const searchInput = screen.getByLabelText(/cerca indirizzo o poi/i);
    fireEvent.change(searchInput, { target: { value: "Poste Torrenova" } });

    await waitFor(() => {
      expect(api.searchLocations).toHaveBeenCalledWith("Poste Torrenova");
    });

    expect(
      await screen.findByText("Poste Italiane Torrenova")
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /usa per questo task/i })
    );
    expect(onValue).toHaveBeenLastCalledWith(
      expect.objectContaining({
        place_id: null,
        location_name: "Poste Italiane Torrenova",
        location_address: "Via Nazionale 44, Torrenova",
        location_lat: 38.094,
        location_lng: 14.685,
      })
    );

    fireEvent.click(
      screen.getByRole("button", { name: /salva in libreria e usa/i })
    );
    await waitFor(() => {
      expect(api.createPlace).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Poste Italiane Torrenova",
          latitude: 38.094,
          longitude: 14.685,
          external_place_id: "gp-123",
        })
      );
    });
    await waitFor(() => {
      expect(onValue).toHaveBeenLastCalledWith(
        expect.objectContaining({
          place_id: "pl-poste",
          location_monogram: "P",
        })
      );
    });
  });

  it("PlacesManagerDrawer lists, creates, edits, and deletes saved places", async () => {
    vi.mocked(api.createPlace).mockResolvedValueOnce({
      ...mockPlaces[0],
      id: "pl-new",
      name: "Farmacia Centrale",
      slug: "farmacia-centrale",
      monogram: "F",
    });
    vi.mocked(api.updatePlace).mockResolvedValueOnce({
      ...mockPlaces[0],
      radius_meters: 250,
    });
    vi.mocked(api.deletePlace).mockResolvedValueOnce(undefined);

    renderWithQuery(
      <PlacesManagerDrawer open={true} onClose={vi.fn()} />
    );

    expect(await screen.findByText("Comune di Torrenova")).toBeInTheDocument();
    expect(screen.getByText(/3 task aperti/i)).toBeInTheDocument();

    // Create new place
    fireEvent.click(screen.getByRole("button", { name: /nuovo luogo/i }));
    fireEvent.change(screen.getByLabelText(/^nome luogo/i), {
      target: { value: "Farmacia Centrale" },
    });
    fireEvent.change(screen.getByLabelText(/latitudine/i), {
      target: { value: "38.095" },
    });
    fireEvent.change(screen.getByLabelText(/longitudine/i), {
      target: { value: "14.689" },
    });
    fireEvent.click(screen.getByRole("button", { name: /salva luogo/i }));

    await waitFor(() => {
      expect(api.createPlace).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Farmacia Centrale",
          latitude: 38.095,
          longitude: 14.689,
        })
      );
    });

    // Edit existing place
    const editButtons = screen.getAllByRole("button", { name: /modifica/i });
    fireEvent.click(editButtons[0]);
    fireEvent.change(screen.getByLabelText(/raggio \(m\)/i), {
      target: { value: "250" },
    });
    fireEvent.click(screen.getByRole("button", { name: /salva luogo/i }));

    await waitFor(() => {
      expect(api.updatePlace).toHaveBeenCalledWith(
        "pl-comune",
        expect.objectContaining({ radius_meters: 250 })
      );
    });

    // Delete place
    const deleteButtons = screen.getAllByRole("button", { name: /elimina/i });
    fireEvent.click(deleteButtons[0]);

    await waitFor(() => {
      expect(api.deletePlace).toHaveBeenCalledWith("pl-comune");
    });
  });

  it("TaskDetailDrawer initializes, updates, and clears location cleanly", async () => {
    const taskWithLoc: TaskOut = {
      id: "t-loc-1",
      title: "Depositare documenti",
      description: null,
      status: "active",
      priority: 2,
      due_date: null,
      due_time: null,
      estimated_minutes: null,
      area_id: "a-lavoro",
      project_id: null,
      goal_id: null,
      area_name: "Lavoro",
      project_name: null,
      place_id: "pl-comune",
      location_name: null,
      location_address: null,
      location_lat: null,
      location_lng: null,
      location_radius_meters: null,
      location_monogram: null,
      place: {
        id: "pl-comune",
        name: "Comune di Torrenova",
        slug: "comune",
        address: "Piazza Autonomia 1, Torrenova",
        latitude: 38.0912,
        longitude: 14.6821,
        radius_meters: 150,
        monogram: "C",
        color: "#ec4899",
        area_id: "a-lavoro",
        area_name: "Lavoro",
      },
      resolved_location: {
        label: "Comune di Torrenova",
        address: "Piazza Autonomia 1, Torrenova",
        latitude: 38.0912,
        longitude: 14.6821,
        radius_meters: 150,
        monogram: "C",
        color: "#ec4899",
        place_id: "pl-comune",
        is_saved_place: true,
      },
      postpone_count: 0,
      completed_at: null,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    };

    vi.mocked(api.updateTask).mockResolvedValue(taskWithLoc);

    renderWithQuery(
      <TaskDetailDrawer task={taskWithLoc} onClose={vi.fn()} />
    );

    expect(await screen.findByText(/gestisci luoghi/i)).toBeInTheDocument();
    const monogramInput = screen.getByLabelText(/sigla gta/i) as HTMLInputElement;
    expect(monogramInput.value).toBe("C");

    // Remove location and save
    fireEvent.click(screen.getByRole("button", { name: /rimuovi luogo/i }));
    fireEvent.submit(
      screen.getByRole("button", { name: /salva modifiche/i }).closest("form")!
    );

    await waitFor(() => {
      expect(api.updateTask).toHaveBeenCalledWith(
        "t-loc-1",
        expect.objectContaining({
          place_id: null,
          location_lat: null,
          location_lng: null,
        })
      );
    });
  });

  it("TaskRow renders subtle location pill when resolved_location is present", () => {
    const taskWithLoc: TaskOut = {
      id: "t-loc-row",
      title: "Ritiro certificato",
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
      resolved_location: {
        label: "Comune di Torrenova",
        address: null,
        latitude: 38.09,
        longitude: 14.68,
        radius_meters: 150,
        monogram: "C",
        color: "#ec4899",
        place_id: "pl-comune",
        is_saved_place: true,
      },
      postpone_count: 0,
      completed_at: null,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    };

    renderWithQuery(<TaskRow task={taskWithLoc} onSelect={vi.fn()} />);
    const pill = screen.getByTestId("task-location-badge");
    expect(pill).toHaveTextContent("C");
    expect(pill).toHaveTextContent("Comune di Torrenova");
  });
});
