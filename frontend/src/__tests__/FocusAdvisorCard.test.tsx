import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { FocusAdvisorCard } from "@/components/FocusAdvisorCard";
import { api } from "@/lib/api";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      askFocusAdvisor: vi.fn(),
      completeTask: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("FocusAdvisorCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("requests focus advisor recommendations and renders Top 3 with complete action", async () => {
    vi.mocked(api.askFocusAdvisor).mockResolvedValueOnce({
      summary: "Hai 30 minuti liberi prima della prossima call.",
      recommendations: [
        {
          task_id: "t-1",
          title: "Inviare report Q1",
          reason: "Alta priorità e durata compatibile con lo slot.",
          suggested_minutes: 25,
        },
      ],
      provider: "ollama",
      model: "llama3.2",
      generated_at: "2026-12-02T10:00:00Z",
    });

    renderWithQuery(<FocusAdvisorCard />);

    fireEvent.click(screen.getByRole("button", { name: "30m" }));
    fireEvent.click(screen.getByRole("button", { name: "Bassa" }));
    fireEvent.click(screen.getByRole("button", { name: /chiedi all'ai/i }));

    await waitFor(() => {
      expect(api.askFocusAdvisor).toHaveBeenCalledWith(
        expect.objectContaining({
          available_minutes: 30,
          energy_level: "low",
        })
      );
    });

    expect(
      await screen.findByText("Inviare report Q1")
    ).toBeInTheDocument();
    expect(
      screen.getByText("Alta priorità e durata compatibile con lo slot.")
    ).toBeInTheDocument();
    expect(screen.getByText("~25m")).toBeInTheDocument();
  });
});
