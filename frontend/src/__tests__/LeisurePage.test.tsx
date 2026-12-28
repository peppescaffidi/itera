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
import LeisurePage from "@/app/leisure/page";
import { Providers } from "@/components/Providers";
import { api } from "@/lib/api";
import type {
  AreaWithProjects,
  GoalOut,
  LeisureCountsOut,
  LeisureItemOut,
  LeisureProfileOut,
} from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn(),
      getGoals: vi.fn(),
      getLeisureItems: vi.fn(),
      getLeisureItem: vi.fn(),
      getLeisureCounts: vi.fn(),
      createLeisureItem: vi.fn(),
      updateLeisureItem: vi.fn(),
      deleteLeisureItem: vi.fn(),
      approveLeisureItem: vi.fn(),
      rejectLeisureItem: vi.fn(),
      promoteLeisureToTask: vi.fn(),
      getLeisureProfile: vi.fn(),
      updateLeisureProfile: vi.fn(),
      askLeisureAdvisor: vi.fn(),
      getPodcastShows: vi.fn(),
      getPodcastIntegrationsStatus: vi.fn(),
      syncSpotifyPodcasts: vi.fn(),
    },
  };
});

const mockAreas: AreaWithProjects[] = [
  {
    id: "a-home",
    name: "Crescita",
    slug: "crescita",
    icon: null,
    color: "#10b981",
    sort_order: 1,
    task_count: 0,
    projects: [],
  },
];

const mockGoals: GoalOut[] = [
  {
    id: "g-read",
    annual_plan_id: "ap-2026",
    quarter_id: null,
    quarter_number: null,
    area_id: "a-home",
    area_name: "Crescita",
    title: "Leggere 12 libri nel 2026",
    description: null,
    expected_outcome: null,
    outcome_notes: null,
    goal_type: "habit",
    priority_order: 1,
    target_value: 12,
    current_value: 4,
    unit: "libri",
    deadline: null,
    smart_actions: [],
    status: "active",
    linked_projects_count: 0,
    linked_tasks_count: 0,
    completed_tasks_count: 0,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const mockCounts: LeisureCountsOut = {
  to_consume: 2,
  in_progress: 1,
  paused: 1,
  completed: 3,
  dropped: 1,
  active_total: 4,
  history_total: 4,
  by_category: {
    book: 2,
    movie: 1,
    series: 0,
    video: 0,
    course: 0,
    podcast: 0,
    game: 0,
  },
  completed_by_category: {
    book: 2,
    movie: 1,
    series: 0,
    video: 0,
    course: 0,
    podcast: 0,
    game: 0,
  },
};

const activeItems: LeisureItemOut[] = [
  {
    id: "l-1",
    title: "Dune",
    category: "book",
    status: "in_progress",
    creator: "Frank Herbert",
    url: "https://example.com/dune",
    energy_level: "medium",
    estimated_minutes: 45,
    progress_note: "Capitolo 12 · Arrakis",
    rating: null,
    notes: "Molto coinvolgente",
    tags: ["sci-fi", "classico"],
    area_id: "a-home",
    area_name: "Crescita",
    goal_id: "g-read",
    goal_title: "Leggere 12 libri nel 2026",
    linked_task_id: null,
    linked_task_title: null,
    started_at: "2026-12-10T20:00:00Z",
    completed_at: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-15T21:00:00Z",
  },
  {
    id: "l-2",
    title: "Arrival",
    category: "movie",
    status: "to_consume",
    creator: "Denis Villeneuve",
    url: null,
    energy_level: "low",
    estimated_minutes: 116,
    progress_note: null,
    rating: null,
    notes: null,
    tags: ["sci-fi"],
    area_id: null,
    area_name: null,
    goal_id: null,
    goal_title: null,
    linked_task_id: null,
    linked_task_title: null,
    started_at: null,
    completed_at: null,
    created_at: "2026-12-05T10:00:00Z",
    updated_at: "2026-12-05T10:00:00Z",
  },
];

const historyItems: LeisureItemOut[] = [
  {
    id: "l-3",
    title: "Project Hail Mary",
    category: "book",
    status: "completed",
    creator: "Andy Weir",
    url: null,
    energy_level: "low",
    estimated_minutes: 30,
    progress_note: "Finito",
    rating: 5,
    notes: "Capolavoro assoluto di fantascienza ottimista.",
    tags: ["sci-fi"],
    area_id: null,
    area_name: null,
    goal_id: null,
    goal_title: null,
    linked_task_id: null,
    linked_task_title: null,
    started_at: "2026-11-01T20:00:00Z",
    completed_at: "2026-11-20T22:00:00Z",
    created_at: "2026-11-01T10:00:00Z",
    updated_at: "2026-11-20T22:00:00Z",
  },
  {
    id: "l-4",
    title: "Serie Abbandonata",
    category: "series",
    status: "dropped",
    creator: null,
    url: null,
    energy_level: "medium",
    estimated_minutes: 50,
    progress_note: "S1E3",
    rating: 2,
    notes: "Ritmo troppo lento.",
    tags: [],
    area_id: null,
    area_name: null,
    goal_id: null,
    goal_title: null,
    linked_task_id: null,
    linked_task_title: null,
    started_at: "2026-11-05T20:00:00Z",
    completed_at: null,
    created_at: "2026-11-05T10:00:00Z",
    updated_at: "2026-11-10T22:00:00Z",
  },
];

const mockProfile: LeisureProfileOut = {
  bio_preferences: "Amo fantascienza intelligente e documentari brevi.",
  favorite_tags: ["sci-fi", "storia"],
  avoid_tags: ["horror"],
};

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <Providers>
        <LeisurePage />
      </Providers>
    </QueryClientProvider>
  );
}

describe("LeisurePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue(mockAreas);
    vi.mocked(api.getGoals).mockResolvedValue(mockGoals);
    vi.mocked(api.getLeisureCounts).mockResolvedValue(mockCounts);
    vi.mocked(api.getLeisureProfile).mockResolvedValue(mockProfile);
    vi.mocked(api.getPodcastShows).mockResolvedValue([]);
    vi.mocked(api.getPodcastIntegrationsStatus).mockResolvedValue({
      apple_podcasts: {
        enabled: true,
        webhook_configured: false,
        webhook_url: "http://localhost:8000/api/v1/integrations/podcasts/apple/sync",
        webhook_token_masked: "",
        last_synced_at: null,
        last_counts: null,
        client_hostname: null,
      },
      spotify: {
        configured: false,
        connected: false,
        display_name: null,
        email: null,
        scopes: [],
        music_ready: false,
        last_synced_at: null,
        last_sync_status: null,
        last_sync_error: null,
      },
      filters: {
        lookback_days: 180,
        min_played_seconds: 180,
        min_played_pct: 15,
      },
    });
    vi.mocked(api.syncSpotifyPodcasts).mockResolvedValue({
      synced: false,
      skipped_fresh: true,
      connected: false,
      created: 0,
      updated: 0,
      skipped: 0,
      filtered_out: 0,
      shows_scanned: 0,
      last_synced_at: null,
      error: null,
    });
    vi.mocked(api.getLeisureItems).mockImplementation(async (params) => {
      if (params?.view === "suggested") return [];
      if (params?.view === "history") return historyItems;
      return activeItems;
    });
  });

  it("renders header stats, active sections (in_progress & to_consume), and switches to Storico tab", async () => {
    renderPage();

    expect(
      await screen.findByRole("heading", { name: "Tempo libero" })
    ).toBeInTheDocument();
    expect(await screen.findByText("Dune")).toBeInTheDocument();
    expect(screen.getByText("Capitolo 12 · Arrakis")).toBeInTheDocument();
    expect(screen.getByText("Arrival")).toBeInTheDocument();

    const statsRegion = screen.getByLabelText("Statistiche tempo libero");
    expect(statsRegion).toHaveTextContent("In corso");
    expect(statsRegion).toHaveTextContent("1");
    expect(statsRegion).toHaveTextContent("Da iniziare");
    expect(statsRegion).toHaveTextContent("2");
    expect(statsRegion).toHaveTextContent("Completati");
    expect(statsRegion).toHaveTextContent("3");

    fireEvent.click(screen.getByRole("tab", { name: /storico/i }));

    await waitFor(() => {
      expect(api.getLeisureItems).toHaveBeenCalledWith(
        expect.objectContaining({ view: "history" })
      );
    });

    expect(await screen.findByText("Project Hail Mary")).toBeInTheDocument();
    expect(screen.getByText("Serie Abbandonata")).toBeInTheDocument();
    expect(screen.getByText("Completato")).toBeInTheDocument();
    expect(screen.getByText("Abbandonato")).toBeInTheDocument();
    expect(screen.getByText("5/5")).toBeInTheDocument();
    expect(
      screen.getByText("Capolavoro assoluto di fantascienza ottimista.")
    ).toBeInTheDocument();
  });

  it("applies category, energy, and search filters to getLeisureItems", async () => {
    renderPage();
    await screen.findByText("Dune");

    const filterBar = screen.getByRole("region", {
      name: "Filtri tempo libero",
    });
    fireEvent.click(within(filterBar).getByRole("button", { name: /film/i }));

    await waitFor(() => {
      expect(api.getLeisureItems).toHaveBeenCalledWith(
        expect.objectContaining({
          view: "active",
          category: "movie",
        })
      );
    });

    fireEvent.click(within(filterBar).getByRole("button", { name: /relax/i }));
    await waitFor(() => {
      expect(api.getLeisureItems).toHaveBeenCalledWith(
        expect.objectContaining({
          view: "active",
          category: "movie",
          energy_level: "low",
        })
      );
    });

    const searchInput = screen.getByLabelText("Cerca nel tempo libero");
    fireEvent.change(searchInput, { target: { value: "arrival" } });
    await waitFor(() => {
      expect(api.getLeisureItems).toHaveBeenCalledWith(
        expect.objectContaining({
          view: "active",
          category: "movie",
          energy_level: "low",
          q: "arrival",
        })
      );
    });
  });

  it("creates an item via QuickAddLeisureBar and transitions status via quick buttons", async () => {
    vi.mocked(api.createLeisureItem).mockResolvedValueOnce({
      ...activeItems[1],
      id: "l-new",
      title: "Blade Runner 2049",
      category: "movie",
      energy_level: "low",
    });
    vi.mocked(api.updateLeisureItem).mockResolvedValue({
      ...activeItems[1],
      status: "in_progress",
    });

    renderPage();
    await screen.findByText("Dune");

    const quickAddForm = screen.getByRole("form", {
      name: "Aggiunta rapida tempo libero",
    });
    fireEvent.change(within(quickAddForm).getByLabelText("Categoria"), {
      target: { value: "movie" },
    });
    fireEvent.click(
      within(quickAddForm).getByRole("button", { name: "Relax" })
    );
    const titleInput = within(quickAddForm).getByLabelText(
      "Titolo tempo libero"
    );
    fireEvent.change(titleInput, { target: { value: "Blade Runner 2049" } });
    fireEvent.submit(quickAddForm);

    await waitFor(() => {
      expect(api.createLeisureItem).toHaveBeenCalledWith({
        title: "Blade Runner 2049",
        category: "movie",
        energy_level: "low",
      });
    });

    const toConsumeSection = screen.getByRole("region", {
      name: "Da iniziare",
    });
    fireEvent.click(
      within(toConsumeSection).getByRole("button", { name: /inizia/i })
    );
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith("l-2", {
        status: "in_progress",
      });
    });

    const inProgressSection = screen.getByRole("region", {
      name: "In corso",
    });
    fireEvent.click(
      within(inProgressSection).getByRole("button", { name: /completa/i })
    );
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith("l-1", {
        status: "completed",
      });
    });
  });

  it("edits rating, progress note, tags, promotes to GTD task, and deletes inside LeisureDetailDrawer", async () => {
    vi.mocked(api.updateLeisureItem).mockResolvedValueOnce({
      ...activeItems[0],
      rating: 4,
      progress_note: "Capitolo 15",
      tags: ["sci-fi", "classico", "epico"],
    });
    vi.mocked(api.promoteLeisureToTask).mockResolvedValueOnce({
      item: {
        ...activeItems[0],
        linked_task_id: "t-500",
        linked_task_title: "Finire Dune",
      },
      task: {
        id: "t-500",
        title: "Finire Dune",
        description: null,
        status: "active",
        priority: 3,
        due_date: null,
        due_time: null,
        estimated_minutes: 45,
        area_id: "a-home",
        project_id: null,
        goal_id: "g-read",
        area_name: "Crescita",
        project_name: null,
        postpone_count: 0,
        completed_at: null,
        created_at: "2026-12-16T21:00:00Z",
        updated_at: "2026-12-16T21:00:00Z",
      },
    });
    vi.mocked(api.deleteLeisureItem).mockResolvedValueOnce(undefined);

    renderPage();
    fireEvent.click(await screen.findByText("Dune"));

    const drawer = await screen.findByRole("dialog", {
      name: "Dettagli tempo libero",
    });

    expect(
      within(drawer).getByRole("link", { name: /apri link esterno/i })
    ).toHaveAttribute("href", "https://example.com/dune");

    fireEvent.click(within(drawer).getByRole("button", { name: "4 stelle" }));
    fireEvent.change(within(drawer).getByLabelText("Nota di avanzamento"), {
      target: { value: "Capitolo 15" },
    });

    const newTagInput = within(drawer).getByLabelText("Nuovo tag");
    fireEvent.change(newTagInput, { target: { value: "epico" } });
    fireEvent.click(
      within(drawer).getByRole("button", { name: "Aggiungi tag" })
    );
    expect(within(drawer).getByText("#epico")).toBeInTheDocument();

    fireEvent.click(
      within(drawer).getByRole("button", { name: /promuovi a task gtd/i })
    );
    await waitFor(() => {
      expect(api.promoteLeisureToTask).toHaveBeenCalledWith("l-1", undefined);
    });
    expect(
      await within(drawer).findByText(/Task GTD collegato: Finire Dune/i)
    ).toBeInTheDocument();

    fireEvent.click(
      within(drawer).getByRole("button", { name: /salva modifiche/i })
    );
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith(
        "l-1",
        expect.objectContaining({
          rating: 4,
          progress_note: "Capitolo 15",
          tags: ["sci-fi", "classico", "epico"],
        })
      );
    });

    // Reopen and delete
    fireEvent.click(await screen.findByText("Arrival"));
    const secondDrawer = await screen.findByRole("dialog", {
      name: "Dettagli tempo libero",
    });
    expect(
      within(secondDrawer).queryByRole("link", { name: /apri link esterno/i })
    ).not.toBeInTheDocument();

    fireEvent.click(
      within(secondDrawer).getByRole("button", { name: /elimina/i })
    );
    await waitFor(() => {
      expect(api.deleteLeisureItem).toHaveBeenCalledWith("l-2");
    });
  });

  it("edits taste profile in LeisureProfileModal and opens drawer on Continue from AI advisor", async () => {
    vi.mocked(api.updateLeisureProfile).mockResolvedValueOnce({
      bio_preferences: "Preferisco gialli nordici e saggi brevi.",
      favorite_tags: ["gialli", "saggi"],
      avoid_tags: ["horror", "splatter"],
    });
    vi.mocked(api.askLeisureAdvisor).mockResolvedValueOnce({
      summary: "Riprendi la tua lettura.",
      recommendations: [
        {
          source: "in_progress",
          leisure_item_id: "l-1",
          title: "Dune",
          category: "book",
          creator: "Frank Herbert",
          reason: "Sei al capitolo 12.",
          suggested_minutes: 30,
          energy_level: "medium",
          tags: ["sci-fi"],
        },
      ],
      provider: "ollama",
      model: "llama3.2",
      generated_at: "2026-12-16T21:00:00Z",
    });

    renderPage();
    await screen.findByText("Dune");

    fireEvent.click(screen.getByRole("button", { name: /i miei gusti/i }));
    const modal = await screen.findByRole("dialog", {
      name: /i miei gusti/i,
    });

    await waitFor(() => {
      expect(
        (within(modal).getByLabelText(/preferenze/i) as HTMLTextAreaElement)
          .value
      ).toContain("Amo fantascienza");
    });

    fireEvent.change(within(modal).getByLabelText(/preferenze/i), {
      target: { value: "Preferisco gialli nordici e saggi brevi." },
    });
    fireEvent.change(within(modal).getByLabelText(/tag preferiti/i), {
      target: { value: "gialli, saggi" },
    });
    fireEvent.change(within(modal).getByLabelText(/tag da evitare/i), {
      target: { value: "horror, splatter" },
    });
    fireEvent.submit(
      within(modal).getByRole("button", { name: /salva/i }).closest("form")!
    );

    await waitFor(() => {
      expect(api.updateLeisureProfile).toHaveBeenCalledWith({
        bio_preferences: "Preferisco gialli nordici e saggi brevi.",
        favorite_tags: ["gialli", "saggi"],
        avoid_tags: ["horror", "splatter"],
      });
    });

    // AI advisor Continue opens drawer for l-1
    fireEvent.click(screen.getByRole("button", { name: /chiedi all'ai/i }));
    const continueBtn = await screen.findByRole("button", {
      name: /^Continua$/i,
    });
    fireEvent.click(continueBtn);

    const drawer = await screen.findByRole("dialog", {
      name: "Dettagli tempo libero",
    });
    expect(
      (within(drawer).getByLabelText("Titolo") as HTMLInputElement).value
    ).toBe("Dune");

    // Clear star rating after setting it and verify unsafe URL is not rendered as external link
    fireEvent.click(within(drawer).getByRole("button", { name: "5 stelle" }));
    expect(within(drawer).getByText("5/5")).toBeInTheDocument();
    fireEvent.click(within(drawer).getByRole("button", { name: /rimuovi voto/i }));
    expect(within(drawer).queryByText("5/5")).not.toBeInTheDocument();

    fireEvent.change(within(drawer).getByLabelText("Link / URL"), {
      target: { value: "javascript:alert(1)" },
    });
    expect(
      within(drawer).queryByRole("link", { name: /apri link esterno/i })
    ).not.toBeInTheDocument();

    // Remove an existing tag chip
    fireEvent.click(
      within(drawer).getByRole("button", { name: /rimuovi tag classico/i })
    );
    expect(within(drawer).queryByText("#classico")).not.toBeInTheDocument();

    fireEvent.click(within(drawer).getByRole("button", { name: /chiudi pannello/i }));

    // Header Aggiungi button focuses quick-add input
    const headerAddBtn = screen.getAllByRole("button", { name: "Aggiungi" })[0];
    fireEvent.click(headerAddBtn);
    expect(
      screen.getByLabelText("Titolo tempo libero")
    ).toHaveFocus();
  });

  it("handles LeisureProfileModal load error safely and fetches missing item via getLeisureItem on Continue", async () => {
    vi.mocked(api.getLeisureProfile).mockRejectedValue(
      new Error("Network down")
    );
    vi.mocked(api.askLeisureAdvisor).mockResolvedValueOnce({
      summary: "Continua un elemento filtrato.",
      recommendations: [
        {
          source: "in_progress",
          leisure_item_id: "l-hidden",
          title: "Hidden Course",
          category: "course",
          creator: "MIT",
          reason: "Perfetto per stasera.",
          suggested_minutes: 30,
          energy_level: "medium",
          tags: ["ai"],
        },
      ],
      provider: "mock",
      model: "mock-1",
      generated_at: "2026-12-16T21:00:00Z",
    });
    vi.mocked(api.getLeisureItem).mockResolvedValueOnce({
      ...activeItems[0],
      id: "l-hidden",
      title: "Hidden Course",
      category: "course",
      tags: ["ai"],
    });

    renderPage();
    await screen.findByText("Dune");

    // Open profile modal while failing -> shows error banner & no Save button
    fireEvent.click(screen.getByRole("button", { name: /i miei gusti/i }));
    const modal = await screen.findByRole("dialog", { name: /i miei gusti/i });
    expect(
      await within(modal).findByText(
        /Impossibile caricare il profilo gusti/i,
        {},
        { timeout: 3000 }
      )
    ).toBeInTheDocument();
    expect(
      within(modal).queryByRole("button", { name: /salva gusti/i })
    ).not.toBeInTheDocument();
    fireEvent.click(within(modal).getByRole("button", { name: /chiudi modale/i }));

    // Advisor Continue fetches via getLeisureItem when item is not in current list
    fireEvent.click(screen.getByRole("button", { name: /chiedi all'ai/i }));
    const continueBtn = await screen.findByRole("button", {
      name: /^Continua$/i,
    });
    fireEvent.click(continueBtn);

    await waitFor(() => {
      expect(api.getLeisureItem).toHaveBeenCalledWith("l-hidden");
    });
    const drawer = await screen.findByRole("dialog", {
      name: "Dettagli tempo libero",
    });
    await waitFor(() => {
      expect(
        (within(drawer).getByLabelText("Titolo") as HTMLInputElement).value
      ).toBe("Hidden Course");
    });

    // Adding a tag with leading # normalizes it without double ##
    const tagInput = within(drawer).getByLabelText("Nuovo tag");
    fireEvent.change(tagInput, { target: { value: " #Deep  Learning " } });
    fireEvent.click(
      within(drawer).getByRole("button", { name: "Aggiungi tag" })
    );
    expect(within(drawer).getByText("#deep learning")).toBeInTheDocument();
    expect(within(drawer).queryByText("##deep learning")).not.toBeInTheDocument();
  });

  it("supports paused status section, quick pause/resume actions, drawer status option, and AI advisor resume", async () => {
    const pausedItem: LeisureItemOut = {
      ...activeItems[0],
      id: "l-paused",
      title: "The Silmarillion",
      status: "paused",
      progress_note: "Capitolo 8",
    };
    vi.mocked(api.getLeisureItems).mockImplementation(async (params) => {
      if (params?.view === "suggested") return [];
      if (params?.view === "history") return historyItems;
      return [...activeItems, pausedItem];
    });
    vi.mocked(api.updateLeisureItem).mockImplementation(async (id, data) => ({
      ...(id === "l-paused" ? pausedItem : activeItems[0]),
      status: data.status ?? "in_progress",
    }));
    vi.mocked(api.askLeisureAdvisor).mockResolvedValueOnce({
      summary: "Potresti riprendere la tua lettura in pausa.",
      recommendations: [
        {
          source: "paused",
          leisure_item_id: "l-paused",
          title: "The Silmarillion",
          category: "book",
          creator: "Tolkien",
          reason: "Eri arrivato al capitolo 8.",
          suggested_minutes: 30,
          energy_level: "medium",
          tags: ["fantasy"],
        },
      ],
      provider: "mock",
      model: "mock-1",
      generated_at: "2026-12-16T21:00:00Z",
    });

    renderPage();

    // Header stats include In pausa
    const statsRegion = await screen.findByLabelText("Statistiche tempo libero");
    expect(statsRegion).toHaveTextContent("In pausa");

    // In pausa section renders paused item with progress note & Riprendi button
    const pausedSection = await screen.findByRole("region", {
      name: "In pausa",
    });
    expect(within(pausedSection).getByText("The Silmarillion")).toBeInTheDocument();
    expect(within(pausedSection).getByText("Capitolo 8")).toBeInTheDocument();

    fireEvent.click(
      within(pausedSection).getByRole("button", { name: /^Riprendi$/i })
    );
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith("l-paused", {
        status: "in_progress",
      });
    });

    // Quick Pausa button on in_progress item moves it to paused
    const inProgressSection = screen.getByRole("region", { name: "In corso" });
    fireEvent.click(
      within(inProgressSection).getByRole("button", { name: /^Pausa$/i })
    );
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith("l-1", {
        status: "paused",
      });
    });

    // Detail drawer offers "In pausa" status option
    fireEvent.click(within(pausedSection).getByText("The Silmarillion"));
    const drawer = await screen.findByRole("dialog", {
      name: "Dettagli tempo libero",
    });
    const statusSelect = within(drawer).getByLabelText("Stato") as HTMLSelectElement;
    expect(statusSelect.value).toBe("paused");
    expect(
      within(statusSelect).getByRole("option", { name: "In pausa" })
    ).toBeInTheDocument();
    fireEvent.click(within(drawer).getByRole("button", { name: /chiudi pannello/i }));

    // AI advisor shows "In pausa" badge and "Riprendi" button for paused recommendation
    fireEvent.click(screen.getByRole("button", { name: /chiedi all'ai/i }));
    const advisorSection = screen
      .getByRole("heading", { name: "Cosa faccio stasera?" })
      .closest("section")!;
    expect(await within(advisorSection).findByText("In pausa")).toBeInTheDocument();
    fireEvent.click(
      within(advisorSection).getByRole("button", { name: /^Riprendi$/i })
    );
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith("l-paused", {
        status: "in_progress",
      });
    });
  });

  it("renders suggested AI proposals and supports one-click Approva and Scarta", async () => {
    const suggested: LeisureItemOut[] = [
      {
        id: "l-sug-1",
        title: "Hyperion",
        category: "book",
        status: "suggested",
        creator: "Dan Simmons",
        url: null,
        energy_level: "medium",
        estimated_minutes: 600,
        progress_note: null,
        rating: null,
        notes: "Consigliato in base a Dune.",
        tags: ["sci-fi"],
        area_id: null,
        area_name: null,
        goal_id: null,
        goal_title: null,
        linked_task_id: null,
        linked_task_title: null,
        started_at: null,
        completed_at: null,
        created_at: "2026-12-16T10:00:00Z",
        updated_at: "2026-12-16T10:00:00Z",
      },
      {
        id: "l-sug-2",
        title: "Foundation",
        category: "book",
        status: "suggested",
        creator: "Isaac Asimov",
        url: null,
        energy_level: "medium",
        estimated_minutes: null,
        progress_note: null,
        rating: null,
        notes: "Classico della fantascienza.",
        tags: ["sci-fi"],
        area_id: null,
        area_name: null,
        goal_id: null,
        goal_title: null,
        linked_task_id: null,
        linked_task_title: null,
        started_at: null,
        completed_at: null,
        created_at: "2026-12-16T10:05:00Z",
        updated_at: "2026-12-16T10:05:00Z",
      },
    ];

    vi.mocked(api.getLeisureCounts).mockResolvedValue({
      ...mockCounts,
      suggested: 2,
    });
    vi.mocked(api.getLeisureItems).mockImplementation(async (params) => {
      if (params?.view === "suggested") return suggested;
      if (params?.view === "history") return historyItems;
      return activeItems;
    });
    vi.mocked(api.approveLeisureItem).mockResolvedValue({
      ...suggested[0],
      status: "to_consume",
    });
    vi.mocked(api.rejectLeisureItem).mockResolvedValue({
      ...suggested[1],
      status: "rejected",
    });

    renderPage();

    const suggestedSection = await screen.findByRole("region", {
      name: "Proposte da approvare",
    });
    expect(within(suggestedSection).getByText("Hyperion")).toBeInTheDocument();
    expect(within(suggestedSection).getByText("Foundation")).toBeInTheDocument();

    // Clicking a suggested item opens LeisureDetailDrawer with "Da approvare" selected
    fireEvent.click(within(suggestedSection).getByText("Hyperion"));
    const drawer = await screen.findByRole("dialog", {
      name: "Dettagli tempo libero",
    });
    await waitFor(() => {
      expect(
        (within(drawer).getByLabelText("Stato") as HTMLSelectElement).value
      ).toBe("suggested");
    });
    fireEvent.click(within(drawer).getByRole("button", { name: /chiudi pannello/i }));

    const approveBtns = within(suggestedSection).getAllByRole("button", {
      name: /approva/i,
    });
    fireEvent.click(approveBtns[0]);
    await waitFor(() => {
      expect(api.approveLeisureItem).toHaveBeenCalledWith("l-sug-1");
    });

    const rejectBtns = within(suggestedSection).getAllByRole("button", {
      name: /scarta/i,
    });
    fireEvent.click(rejectBtns[1]);
    await waitFor(() => {
      expect(api.rejectLeisureItem).toHaveBeenCalledWith("l-sug-2");
    });
  });

  it("renders podcast show_title, source badges, podcast toolbar with show filter, grouped view, QuickAdd show_title, and drawer metadata", async () => {
    const podcastItems: LeisureItemOut[] = [
      {
        ...activeItems[0],
        id: "p-1",
        title: "Ep. 42 — Il futuro dell'AI",
        category: "podcast",
        status: "in_progress",
        creator: "Fedez & Mr. Marra",
        show_title: "Pulp Podcast",
        source: "apple_podcasts",
        progress_note: "35:10 / 60:00",
        tags: ["tech"],
      },
      {
        ...activeItems[1],
        id: "p-2",
        title: "Ep. 101 — Storia della Musica",
        category: "podcast",
        status: "to_consume",
        creator: "Daniele Tinti",
        show_title: "Tintoria",
        source: "spotify",
        tags: ["comedy"],
      },
    ];

    vi.mocked(api.getLeisureItems).mockImplementation(async (params) => {
      if (params?.view === "suggested") return [];
      if (params?.category === "podcast") {
        if (params.show_title) {
          return podcastItems.filter((p) => p.show_title === params.show_title);
        }
        return podcastItems;
      }
      return activeItems;
    });
    vi.mocked(api.getPodcastShows).mockResolvedValue([
      {
        show_title: "Pulp Podcast",
        creator: "Fedez & Mr. Marra",
        in_progress_count: 1,
        completed_count: 0,
        to_consume_count: 0,
        total_count: 1,
        last_activity_at: "2026-12-16T18:00:00Z",
        sources: ["apple_podcasts"],
      },
      {
        show_title: "Tintoria",
        creator: "Daniele Tinti",
        in_progress_count: 0,
        completed_count: 0,
        to_consume_count: 1,
        total_count: 1,
        last_activity_at: "2026-12-15T18:00:00Z",
        sources: ["spotify"],
      },
    ]);
    vi.mocked(api.getPodcastIntegrationsStatus).mockResolvedValue({
      apple_podcasts: {
        enabled: true,
        webhook_configured: true,
        webhook_url: "http://localhost:8000/api/v1/integrations/podcasts/apple/sync",
        webhook_token_masked: "apw_...1111",
        last_synced_at: null,
        last_counts: null,
        client_hostname: null,
      },
      spotify: {
        configured: true,
        connected: true,
        display_name: "Giuseppe",
        email: "g@example.com",
        scopes: [],
        music_ready: true,
        last_synced_at: "2026-12-16T18:00:00Z",
        last_sync_status: "ok",
        last_sync_error: null,
      },
      filters: {
        lookback_days: 180,
        min_played_seconds: 180,
        min_played_pct: 15,
      },
    });
    vi.mocked(api.createLeisureItem).mockResolvedValueOnce({
      ...podcastItems[0],
      id: "p-new",
      title: "Episodio Speciale",
      show_title: "Pulp Podcast",
      source: "manual",
    });
    vi.mocked(api.updateLeisureItem).mockResolvedValueOnce({
      ...podcastItems[0],
      show_title: "Pulp Podcast Live",
    });

    renderPage();
    await screen.findByText("Dune");

    // Silent lazy sync on mount
    await waitFor(() => {
      expect(api.syncSpotifyPodcasts).toHaveBeenCalledWith(true);
    });

    // Select Podcast category -> podcast toolbar appears
    const filterBar = screen.getByRole("region", {
      name: "Filtri tempo libero",
    });
    fireEvent.click(within(filterBar).getByRole("button", { name: /podcast/i }));

    expect(
      await screen.findByText("Ep. 42 — Il futuro dell'AI")
    ).toBeInTheDocument();
    expect(screen.getByText("Ep. 101 — Storia della Musica")).toBeInTheDocument();
    expect(screen.getByText("Apple Podcasts")).toBeInTheDocument();
    expect(screen.getByText("Spotify")).toBeInTheDocument();

    const podcastToolbar = screen.getByRole("region", {
      name: /strumenti podcast/i,
    });
    expect(
      await within(podcastToolbar).findByRole("button", {
        name: /sincronizza spotify/i,
      })
    ).toBeInTheDocument();

    // Filter by show_title via dropdown
    const showSelect = within(podcastToolbar).getByLabelText(
      /filtra per podcast/i
    );
    fireEvent.change(showSelect, { target: { value: "Pulp Podcast" } });

    await waitFor(() => {
      expect(api.getLeisureItems).toHaveBeenCalledWith(
        expect.objectContaining({
          view: "active",
          category: "podcast",
          show_title: "Pulp Podcast",
        })
      );
    });
    expect(
      screen.queryByText("Ep. 101 — Storia della Musica")
    ).not.toBeInTheDocument();

    // Reset filter to all podcasts & switch to grouped view
    fireEvent.change(showSelect, { target: { value: "" } });
    expect(
      await screen.findByText("Ep. 101 — Storia della Musica")
    ).toBeInTheDocument();

    fireEvent.click(
      within(podcastToolbar).getByRole("button", {
        name: /raggruppati per podcast/i,
      })
    );
    const groupedRegion = await screen.findByRole("region", {
      name: /podcast raggruppati per show/i,
    });
    const pulpShowToggle = within(groupedRegion).getByRole("button", {
      name: /Pulp Podcast/i,
    });
    expect(pulpShowToggle).toHaveAttribute("aria-expanded", "true");
    expect(
      within(groupedRegion).getByRole("button", { name: /Tintoria/i })
    ).toBeInTheDocument();
    expect(
      within(groupedRegion).getByText("Ep. 42 — Il futuro dell'AI")
    ).toBeInTheDocument();

    // Collapsing and re-expanding a show card works
    fireEvent.click(pulpShowToggle);
    expect(pulpShowToggle).toHaveAttribute("aria-expanded", "false");
    expect(
      within(groupedRegion).queryByText("Ep. 42 — Il futuro dell'AI")
    ).not.toBeInTheDocument();
    fireEvent.click(pulpShowToggle);
    expect(pulpShowToggle).toHaveAttribute("aria-expanded", "true");

    // Manual Spotify sync button in podcast toolbar works
    vi.mocked(api.syncSpotifyPodcasts).mockResolvedValueOnce({
      synced: true,
      skipped_fresh: false,
      connected: true,
      created: 1,
      updated: 2,
      skipped: 0,
      filtered_out: 0,
      shows_scanned: 2,
      last_synced_at: "2026-12-16T20:00:00Z",
      error: null,
    });
    fireEvent.click(
      within(podcastToolbar).getByRole("button", {
        name: /sincronizza spotify/i,
      })
    );
    await waitFor(() => {
      expect(api.syncSpotifyPodcasts).toHaveBeenCalledWith(false);
    });

    // Open episode in drawer -> shows source badge & editable Podcast / Show field
    fireEvent.click(
      within(groupedRegion).getByText("Ep. 42 — Il futuro dell'AI")
    );
    const drawer = await screen.findByRole("dialog", {
      name: "Dettagli tempo libero",
    });
    expect(within(drawer).getByText("Apple Podcasts")).toBeInTheDocument();
    const showInput = within(drawer).getByLabelText(
      /podcast \/ show/i
    ) as HTMLInputElement;
    expect(showInput.value).toBe("Pulp Podcast");
    fireEvent.change(showInput, { target: { value: "Pulp Podcast Live" } });
    fireEvent.click(
      within(drawer).getByRole("button", { name: /salva modifiche/i })
    );
    await waitFor(() => {
      expect(api.updateLeisureItem).toHaveBeenCalledWith(
        "p-1",
        expect.objectContaining({ show_title: "Pulp Podcast Live" })
      );
    });

    // QuickAddLeisureBar shows optional Podcast / Show input when category=podcast
    const quickAddForm = screen.getByRole("form", {
      name: "Aggiunta rapida tempo libero",
    });
    fireEvent.change(within(quickAddForm).getByLabelText("Categoria"), {
      target: { value: "podcast" },
    });
    const quickShowInput = within(quickAddForm).getByLabelText(
      /podcast \/ show/i
    );
    fireEvent.change(quickShowInput, { target: { value: "Pulp Podcast" } });
    fireEvent.change(
      within(quickAddForm).getByLabelText("Titolo tempo libero"),
      { target: { value: "Episodio Speciale" } }
    );
    fireEvent.submit(quickAddForm);
    await waitFor(() => {
      expect(api.createLeisureItem).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Episodio Speciale",
          category: "podcast",
          show_title: "Pulp Podcast",
        })
      );
    });
  });

  it("handles silent lazy Spotify sync failure on mount without breaking or showing error toast", async () => {
    vi.mocked(api.syncSpotifyPodcasts).mockRejectedValueOnce(
      new Error("Spotify non connesso")
    );

    renderPage();

    expect(await screen.findByText("Dune")).toBeInTheDocument();
    await waitFor(() => {
      expect(api.syncSpotifyPodcasts).toHaveBeenCalledWith(true);
    });
    expect(screen.queryByText(/Spotify non connesso/i)).not.toBeInTheDocument();
  });
});
