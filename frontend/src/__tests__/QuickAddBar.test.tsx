import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { QuickAddBar } from "@/components/QuickAddBar";
import { api } from "@/lib/api";
import type { AreaWithProjects } from "@/lib/types";

const mockAreas: AreaWithProjects[] = [
  {
    id: "a-home",
    name: "Home",
    slug: "home",
    icon: "home",
    color: "#10b981",
    sort_order: 1,
    task_count: 2,
    projects: [
      {
        id: "p-regali",
        area_id: "a-home",
        parent_id: null,
        goal_id: null,
        name: "Regali",
        color: "#f59e0b",
        is_archived: false,
        sort_order: 1,
        task_count: 1,
        subprojects: [],
      },
    ],
  },
  {
    id: "a-lavoro",
    name: "Lavoro",
    slug: "lavoro",
    icon: "briefcase",
    color: "#3b82f6",
    sort_order: 2,
    task_count: 3,
    projects: [],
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

describe("QuickAddBar", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue(mockAreas);
    vi.mocked(api.getPlaces).mockResolvedValue([]);
    vi.mocked(api.parsePreview).mockResolvedValue({
      title: "Comprare regalo",
      priority: 1,
      due_date: "2026-12-03",
      due_time: null,
      estimated_minutes: 30,
      status: "active",
      area_id: "a-home",
      area_name: "Home",
      project_id: "p-regali",
      project_name: "Regali",
      warnings: [],
    });
  });

  it("shows # autocomplete dropdown, filters options, and inserts selected tag on Enter", async () => {
    renderWithQuery(<QuickAddBar />);

    await waitFor(() => expect(api.getAreas).toHaveBeenCalled());

    const input = screen.getByPlaceholderText(/aggiungi attività/i);
    fireEvent.change(input, { target: { value: "Comprare #Reg" } });

    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });

    expect(screen.getByText("#Home/Regali")).toBeInTheDocument();
    expect(screen.queryByText("#Lavoro")).not.toBeInTheDocument();

    fireEvent.keyDown(input, { key: "Enter" });

    expect((input as HTMLInputElement).value).toBe("Comprare #Home/Regali ");
  });

  it("renders live parse preview chips from parsePreview API", async () => {
    renderWithQuery(<QuickAddBar />);
    const input = screen.getByPlaceholderText(/aggiungi attività/i);

    fireEvent.change(input, {
      target: { value: "Comprare regalo #Home/Regali !!1 domani ~30m" },
    });

    await waitFor(() => {
      expect(api.parsePreview).toHaveBeenCalledWith(
        "Comprare regalo #Home/Regali !!1 domani ~30m"
      );
    });

    expect(await screen.findByText("P1")).toBeInTheDocument();
    expect(screen.getByText("~30m")).toBeInTheDocument();
    expect(screen.getByText(/Home.*Regali/)).toBeInTheDocument();
  });

  it("submits quick-add, clears input, and triggers onSuccess", async () => {
    const onSuccess = vi.fn();
    vi.mocked(api.quickAddTask).mockResolvedValueOnce({
      task: {
        id: "t1",
        title: "Comprare regalo",
        description: null,
        status: "inbox",
        priority: 4,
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
        created_at: "2026-12-02T00:00:00Z",
        updated_at: "2026-12-02T00:00:00Z",
      },
      warnings: ["Tag sconosciuto"],
    });

    renderWithQuery(<QuickAddBar onSuccess={onSuccess} />);
    const input = screen.getByPlaceholderText(/aggiungi attività/i);

    fireEvent.change(input, { target: { value: "Comprare regalo #xyz" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(api.quickAddTask).toHaveBeenCalledWith("Comprare regalo #xyz");
    });

    await waitFor(() => {
      expect((input as HTMLInputElement).value).toBe("");
      expect(onSuccess).toHaveBeenCalled();
    });
  });

  it("renders recurrence preview chip when parsePreview returns recurrence_rule", async () => {
    vi.mocked(api.parsePreview).mockResolvedValueOnce({
      title: "Riunione team",
      priority: 4,
      due_date: null,
      due_time: null,
      estimated_minutes: null,
      status: "active",
      area_id: null,
      area_name: null,
      project_id: null,
      project_name: null,
      recurrence_rule: {
        frequency: "weekly",
        interval: 1,
        weekdays: [0],
        label: "Ogni lunedì",
      },
      warnings: [],
    });

    renderWithQuery(<QuickAddBar />);
    const input = screen.getByPlaceholderText(/aggiungi attività/i);

    fireEvent.change(input, { target: { value: "Riunione team ogni lunedì" } });

    expect(await screen.findByText("Ogni lunedì")).toBeInTheDocument();
  });

  it("keeps # autocomplete open after space for multi-word projects and forwards defaultContext", async () => {
    const multiWordAreas = [
      {
        id: "a-lavoro",
        name: "Lavoro",
        slug: "lavoro",
        color: "#6366f1",
        sort_order: 1,
        projects: [
          {
            id: "p-ai-gov",
            name: "AI Governance",
            area_id: "a-lavoro",
            parent_id: null,
            color: null,
            is_archived: false,
            subprojects: [],
          },
        ],
      },
    ];
    vi.mocked(api.getAreas).mockResolvedValueOnce(multiWordAreas);
    vi.mocked(api.quickAddTask).mockResolvedValueOnce({
      task: {
        id: "t-2",
        title: "Task contestuale",
        description: null,
        status: "waiting_for",
        priority: 4,
        due_date: null,
        due_time: null,
        estimated_minutes: null,
        area_id: null,
        project_id: null,
        area_name: null,
        project_name: null,
        postpone_count: 0,
        completed_at: null,
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T10:00:00Z",
      },
      warnings: [],
    });

    renderWithQuery(
      <QuickAddBar defaultContext={{ default_status: "waiting_for" }} />
    );

    const input = screen.getByPlaceholderText(/aggiungi attività/i);
    await waitFor(() => {
      expect(api.getAreas).toHaveBeenCalled();
    });

    fireEvent.change(input, { target: { value: "Implementare #AI Gov" } });
    expect(await screen.findByText("#Lavoro/AI Governance")).toBeInTheDocument();

    fireEvent.change(input, { target: { value: "Task contestuale" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(api.quickAddTask).toHaveBeenCalledWith("Task contestuale", {
        default_status: "waiting_for",
      });
    });
  });
});
