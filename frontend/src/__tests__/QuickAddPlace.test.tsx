import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { QuickAddBar } from "@/components/QuickAddBar";
import { QuickAddModal } from "@/components/QuickAddModal";
import { Providers } from "@/components/Providers";
import { api } from "@/lib/api";
import type { AreaWithProjects, PlaceOut } from "@/lib/types";

const mockAreas: AreaWithProjects[] = [
  {
    id: "a-lavoro",
    name: "Lavoro",
    slug: "lavoro",
    icon: "briefcase",
    color: "#3b82f6",
    sort_order: 1,
    task_count: 1,
    projects: [],
  },
];

const mockPlaces: PlaceOut[] = [
  {
    id: "pl-comune",
    name: "Comune di Torrenova",
    slug: "comune",
    address: "Piazza Autonomia, Torrenova",
    latitude: 38.09,
    longitude: 14.68,
    radius_meters: 150,
    monogram: "C",
    color: "#ec4899",
    area_id: "a-lavoro",
    area_name: "Lavoro",
    external_place_id: null,
    is_archived: false,
    open_task_count: 2,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  },
  {
    id: "pl-kiosk",
    name: "Kiosk Ufficio",
    slug: "kiosk",
    address: "Via Roma 12",
    latitude: 38.1,
    longitude: 14.7,
    radius_meters: 100,
    monogram: "K",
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

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn(),
      getPlaces: vi.fn(),
      parsePreview: vi.fn(),
      quickAddTask: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("QuickAddBar @luogo support", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue(mockAreas);
    vi.mocked(api.getPlaces).mockResolvedValue(mockPlaces);
    vi.mocked(api.parsePreview).mockResolvedValue({
      title: "Depositare pratica",
      priority: 4,
      due_date: null,
      due_time: null,
      estimated_minutes: null,
      status: "active",
      area_id: "a-lavoro",
      area_name: "Lavoro",
      project_id: null,
      project_name: null,
      place_id: "pl-comune",
      place_name: "Comune di Torrenova",
      place_monogram: "C",
      warnings: [],
    });
  });

  it("shows @ autocomplete with saved places and reserved statuses, filters, and inserts @slug on Enter", async () => {
    renderWithQuery(<QuickAddBar />);

    await waitFor(() => expect(api.getPlaces).toHaveBeenCalled());

    const input = screen.getByPlaceholderText(/aggiungi attività/i);
    fireEvent.change(input, { target: { value: "Depositare pratica @" } });

    const listbox = await screen.findByRole("listbox", {
      name: /suggerimenti luoghi e stati/i,
    });
    expect(listbox).toBeInTheDocument();
    expect(within(listbox).getByText("Comune di Torrenova")).toBeInTheDocument();
    expect(within(listbox).getByText("Kiosk Ufficio")).toBeInTheDocument();
    expect(within(listbox).getByText("@attesa")).toBeInTheDocument();
    expect(within(listbox).getByText("@someday")).toBeInTheDocument();

    fireEvent.change(input, { target: { value: "Depositare pratica @com" } });
    expect(within(listbox).getByText("Comune di Torrenova")).toBeInTheDocument();
    expect(within(listbox).queryByText("Kiosk Ufficio")).not.toBeInTheDocument();
    expect(within(listbox).queryByText("@attesa")).not.toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });
    expect((input as HTMLInputElement).value).toBe(
      "Depositare pratica @comune "
    );
  });

  it("allows selecting reserved @attesa shortcut from @ dropdown", async () => {
    renderWithQuery(<QuickAddBar />);
    await waitFor(() => expect(api.getPlaces).toHaveBeenCalled());

    const input = screen.getByPlaceholderText(/aggiungi attività/i);
    fireEvent.change(input, { target: { value: "Risposta ufficio @att" } });

    const option = await screen.findByText("@attesa");
    fireEvent.mouseDown(option.closest("[role='option']")!);

    expect((input as HTMLInputElement).value).toBe("Risposta ufficio @attesa ");
  });

  it("renders crisp location preview chip with monogram and place name", async () => {
    renderWithQuery(<QuickAddBar />);
    await waitFor(() => expect(api.getPlaces).toHaveBeenCalled());

    const input = screen.getByPlaceholderText(/aggiungi attività/i);
    fireEvent.change(input, {
      target: { value: "Depositare pratica @comune" },
    });

    const chip = await screen.findByTestId("quick-add-place-chip");
    expect(chip).toHaveTextContent("C");
    expect(chip).toHaveTextContent("Comune di Torrenova");
  });

  it("QuickAddModal syntax hint includes @luogo", () => {
    render(
      <Providers>
        <QuickAddModal />
      </Providers>
    );
    fireEvent.keyDown(window, { key: "q" });
    expect(screen.getByText("@luogo")).toBeInTheDocument();
  });
});
