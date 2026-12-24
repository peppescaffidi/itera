import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  VisitPromptHost,
  VisitResolutionModal,
} from "@/components/VisitPromptHost";
import { api } from "@/lib/api";
import type { PendingVisitsOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getPendingVisits: vi.fn(),
      resolveVisit: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const mockPending: PendingVisitsOut = {
  total_pending_tasks: 2,
  groups: [
    {
      group_key: "place:pl-comune",
      place_id: "pl-comune",
      location_label: "Comune di Torrenova",
      monogram: "C",
      color: "#ec4899",
      latitude: 38.09,
      longitude: 14.68,
      source: "owntracks",
      arrived_at: new Date().toISOString(),
      departed_at: null,
      dwell_seconds: 720,
      visits: [
        {
          visit_id: "v-1",
          task_id: "t-1",
          task_title: "Protocollo delibera",
          task_status: "active",
          task_priority: 1,
          task_due_date: "2026-12-15",
          area_id: "a-lavoro",
          area_name: "Lavoro",
          project_id: "p-1",
          project_name: "Pratiche",
          goal_id: null,
          goal_title: null,
          arrived_at: new Date().toISOString(),
          departed_at: null,
          dwell_seconds: 720,
          min_distance_meters: 15,
          source: "owntracks",
        },
        {
          visit_id: "v-2",
          task_id: "t-2",
          task_title: "Ritirare modulo firmato",
          task_status: "active",
          task_priority: 3,
          task_due_date: null,
          area_id: "a-lavoro",
          area_name: "Lavoro",
          project_id: null,
          project_name: null,
          goal_id: null,
          goal_title: null,
          arrived_at: new Date().toISOString(),
          departed_at: null,
          dwell_seconds: 720,
          min_distance_meters: 18,
          source: "owntracks",
        },
      ],
    },
  ],
};

describe("VisitPromptHost & VisitResolutionModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getPendingVisits).mockResolvedValue(mockPending);
    vi.mocked(api.resolveVisit).mockResolvedValue({
      visit: {
        id: "v-1",
        task_id: "t-1",
        place_id: "pl-comune",
        location_label: "Comune di Torrenova",
        latitude: 38.09,
        longitude: 14.68,
        source: "owntracks",
        arrived_at: new Date().toISOString(),
        departed_at: null,
        dwell_seconds: 720,
        min_distance_meters: 15,
        status: "completed",
        resolved_at: new Date().toISOString(),
        followup_task_id: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
      completed_task: null,
      followup_task: null,
    });
  });

  it("renders banner with pending count and allows snoozing via Dopo", async () => {
    renderWithQuery(<VisitPromptHost />);

    expect(
      await screen.findByText(/sei stato a/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/comune di torrenova/i)).toBeInTheDocument();
    expect(screen.getByText(/2 attività da confermare/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^dopo$/i }));
    expect(screen.queryByText(/sei stato a/i)).not.toBeInTheDocument();
  });

  it("does not render banner when total_pending_tasks is 0", async () => {
    vi.mocked(api.getPendingVisits).mockResolvedValueOnce({
      groups: [],
      total_pending_tasks: 0,
    });

    renderWithQuery(<VisitPromptHost />);
    await waitFor(() => expect(api.getPendingVisits).toHaveBeenCalled());
    expect(screen.queryByText(/sei stato a/i)).not.toBeInTheDocument();
  });

  it("opens grouped modal and completes a visit with an inline follow-up task", async () => {
    renderWithQuery(<VisitPromptHost />);

    const verifyBtn = await screen.findByRole("button", { name: /verifica/i });
    fireEvent.click(verifyBtn);

    const dialog = await screen.findByRole("dialog", {
      name: /visite rilevate/i,
    });
    expect(dialog).toBeInTheDocument();
    expect(screen.getByText("Protocollo delibera")).toBeInTheDocument();
    expect(screen.getByText("Ritirare modulo firmato")).toBeInTheDocument();

    const yesButtons = screen.getAllByRole("button", { name: /sì, fatta/i });
    fireEvent.click(yesButtons[0]);

    expect(
      screen.getByText(/ottimo! vuoi aggiungere un'attività di follow-up\?/i)
    ).toBeInTheDocument();

    const addFollowupBtn = screen.getByRole("button", {
      name: /completa \+ aggiungi follow-up/i,
    });
    expect(addFollowupBtn).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/titolo follow-up/i), {
      target: { value: "Ricontattare per pubblicazione ufficiale" },
    });
    fireEvent.change(screen.getByLabelText(/scadenza follow-up/i), {
      target: { value: "2026-12-20" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^in attesa$/i }));
    fireEvent.change(screen.getByLabelText(/priorità follow-up/i), {
      target: { value: "2" },
    });
    fireEvent.click(screen.getByLabelText(/mantieni luogo/i));

    expect(addFollowupBtn).toBeEnabled();
    fireEvent.click(addFollowupBtn);

    await waitFor(() => {
      expect(api.resolveVisit).toHaveBeenCalledWith("v-1", {
        action: "complete",
        followup: {
          title: "Ricontattare per pubblicazione ufficiale",
          due_date: "2026-12-20",
          status: "waiting_for",
          priority: 2,
          keep_location: true,
        },
      });
    });
  });

  it("supports complete without follow-up, not_yet, and dismiss actions in VisitResolutionModal", async () => {
    renderWithQuery(
      <VisitResolutionModal
        open={true}
        onClose={vi.fn()}
        groups={mockPending.groups}
      />
    );

    // Complete without follow-up on first visit
    const yesButtons = screen.getAllByRole("button", { name: /sì, fatta/i });
    fireEvent.click(yesButtons[0]);
    fireEvent.click(
      screen.getByRole("button", { name: /completa senza follow-up/i })
    );

    await waitFor(() => {
      expect(api.resolveVisit).toHaveBeenCalledWith("v-1", {
        action: "complete",
      });
    });

    // Non ancora on second visit
    const notYetButtons = screen.getAllByRole("button", {
      name: /non ancora/i,
    });
    fireEvent.click(notYetButtons[1]);
    await waitFor(() => {
      expect(api.resolveVisit).toHaveBeenCalledWith("v-2", {
        action: "not_yet",
      });
    });

    // Ignora on second visit
    const dismissButtons = screen.getAllByRole("button", { name: /ignora/i });
    fireEvent.click(dismissButtons[1]);
    await waitFor(() => {
      expect(api.resolveVisit).toHaveBeenCalledWith("v-2", {
        action: "dismiss",
      });
    });
  });
});
