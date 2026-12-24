import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LeisureAdvisorCard } from "@/components/LeisureAdvisorCard";
import { Providers } from "@/components/Providers";
import { api } from "@/lib/api";
import type { LeisureItemOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      askLeisureAdvisor: vi.fn(),
      createLeisureItem: vi.fn(),
      updateLeisureItem: vi.fn(),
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

const baseCreatedItem: LeisureItemOut = {
  id: "l-new",
  title: "The Bear",
  category: "series",
  status: "to_consume",
  creator: "Christopher Storer",
  url: null,
  energy_level: "medium",
  estimated_minutes: 30,
  progress_note: null,
  rating: null,
  notes: null,
  tags: ["cucina", "drama"],
  area_id: null,
  area_name: null,
  goal_id: null,
  goal_title: null,
  linked_task_id: null,
  linked_task_title: null,
  started_at: null,
  completed_at: null,
  created_at: "2026-12-16T20:00:00Z",
  updated_at: "2026-12-16T20:00:00Z",
};

describe("LeisureAdvisorCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("sends selected filters, categories, mode, and mood note to askLeisureAdvisor", async () => {
    vi.mocked(api.askLeisureAdvisor).mockResolvedValueOnce({
      summary: "Ecco tre idee adatte a una serata rilassante da 45 minuti.",
      recommendations: [
        {
          source: "in_progress",
          leisure_item_id: "l-1",
          title: "Dune",
          category: "book",
          creator: "Frank Herbert",
          reason: "Sei già a metà e si legge benissimo in 45 minuti.",
          suggested_minutes: 45,
          energy_level: "low",
          tags: ["sci-fi"],
        },
        {
          source: "backlog",
          leisure_item_id: "l-2",
          title: "Arrival",
          category: "movie",
          creator: "Denis Villeneuve",
          reason: "Fantascienza contemplativa nella tua lista.",
          suggested_minutes: 116,
          energy_level: "medium",
          tags: ["sci-fi", "cinema"],
        },
        {
          source: "discovery",
          leisure_item_id: null,
          title: "The Bear",
          category: "series",
          creator: "Christopher Storer",
          reason: "Episodi brevi e ritmo coinvolgente.",
          suggested_minutes: 30,
          energy_level: "medium",
          tags: ["drama"],
        },
      ],
      provider: "ollama",
      model: "llama3.2",
      generated_at: "2026-12-16T21:00:00Z",
    });

    const onOpenItem = vi.fn();
    renderWithQuery(<LeisureAdvisorCard onOpenItem={onOpenItem} />);

    fireEvent.click(screen.getByRole("button", { name: "45m" }));
    fireEvent.click(screen.getByRole("button", { name: "Relax" }));
    fireEvent.click(screen.getByRole("button", { name: /Solo dalla mia lista/i }));
    fireEvent.click(screen.getByRole("button", { name: "Libri" }));
    fireEvent.click(screen.getByRole("button", { name: "Film" }));

    const moodInput = screen.getByPlaceholderText(/sono stanco/i);
    fireEvent.change(moodInput, {
      target: { value: "qualcosa di coinvolgente ma leggero" },
    });

    fireEvent.click(screen.getByRole("button", { name: /chiedi all'ai/i }));

    await waitFor(() => {
      expect(api.askLeisureAdvisor).toHaveBeenCalledWith({
        available_minutes: 45,
        energy_level: "low",
        mode: "backlog_only",
        categories: ["book", "movie"],
        mood_note: "qualcosa di coinvolgente ma leggero",
      });
    });

    expect(
      await screen.findByText(
        "Ecco tre idee adatte a una serata rilassante da 45 minuti."
      )
    ).toBeInTheDocument();
    expect(screen.getByText("Dune")).toBeInTheDocument();
    expect(screen.getByText("In corso")).toBeInTheDocument();
    expect(screen.getByText("Dalla tua lista")).toBeInTheDocument();
    expect(screen.getByText("Nuova proposta")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Continua$/i }));
    expect(onOpenItem).toHaveBeenCalledWith("l-1");
  });

  it("handles 1-click backlog start and discovery save / save-and-start actions", async () => {
    vi.mocked(api.askLeisureAdvisor).mockResolvedValueOnce({
      summary: "Proposte rapide per stasera.",
      recommendations: [
        {
          source: "backlog",
          leisure_item_id: "l-2",
          title: "Arrival",
          category: "movie",
          creator: "Denis Villeneuve",
          reason: "Ottimo film dalla tua lista.",
          suggested_minutes: 116,
          energy_level: "low",
          tags: ["sci-fi"],
        },
        {
          source: "discovery",
          leisure_item_id: null,
          title: "The Bear",
          category: "series",
          creator: "Christopher Storer",
          reason: "Episodi da 30 minuti.",
          suggested_minutes: 30,
          energy_level: "medium",
          tags: ["cucina", "drama"],
        },
        {
          source: "discovery",
          leisure_item_id: null,
          title: "Hades",
          category: "game",
          creator: "Supergiant Games",
          reason: "Sessioni veloci e appaganti.",
          suggested_minutes: 25,
          energy_level: "high",
          tags: ["roguelike"],
        },
      ],
      provider: "ollama",
      model: "llama3.2",
      generated_at: "2026-12-16T21:00:00Z",
    });

    vi.mocked(api.updateLeisureItem).mockResolvedValueOnce({
      ...baseCreatedItem,
      id: "l-2",
      title: "Arrival",
      category: "movie",
      status: "in_progress",
    });

    vi.mocked(api.createLeisureItem)
      .mockResolvedValueOnce(baseCreatedItem)
      .mockResolvedValueOnce({
        ...baseCreatedItem,
        id: "l-hades",
        title: "Hades",
        category: "game",
        status: "in_progress",
      });

    renderWithQuery(<LeisureAdvisorCard />);

    fireEvent.click(screen.getByRole("button", { name: /chiedi all'ai/i }));
    await screen.findByText("Arrival");

    fireEvent.click(screen.getByRole("button", { name: /inizia ora/i }));
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith("l-2", {
        status: "in_progress",
      });
    });

    const saveButtons = screen.getAllByRole("button", {
      name: /^Salva in lista$/i,
    });
    fireEvent.click(saveButtons[0]);

    await waitFor(() => {
      expect(api.createLeisureItem).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "The Bear",
          category: "series",
          status: "to_consume",
          creator: "Christopher Storer",
          estimated_minutes: 30,
          energy_level: "medium",
          tags: ["cucina", "drama"],
        })
      );
    });

    expect(await screen.findByText("Salvato in lista")).toBeInTheDocument();

    const saveAndStartButtons = screen.getAllByRole("button", {
      name: /^Salva e inizia$/i,
    });
    fireEvent.click(saveAndStartButtons[0]);

    await waitFor(() => {
      expect(api.createLeisureItem).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Hades",
          category: "game",
          status: "in_progress",
        })
      );
    });

    expect(await screen.findByText("Salvato e iniziato")).toBeInTheDocument();
  });

  it("shows error banner with settings link on failure and supports collapsing", async () => {
    vi.mocked(api.askLeisureAdvisor).mockRejectedValueOnce(
      new Error("Provider AI non configurato")
    );

    renderWithQuery(<LeisureAdvisorCard />);

    fireEvent.click(screen.getByRole("button", { name: /chiedi all'ai/i }));
    expect(
      await screen.findByText("Provider AI non configurato")
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /impostazioni/i })).toHaveAttribute(
      "href",
      "/settings"
    );

    fireEvent.click(
      screen.getByRole("button", { name: /comprimi/i })
    );
    expect(screen.queryByPlaceholderText(/sono stanco/i)).not.toBeInTheDocument();
  });
});
