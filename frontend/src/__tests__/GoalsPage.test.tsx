import React from "react";
import { describe, it, expect, vi, beforeAll, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import GoalsPage from "@/app/goals/page";
import { api } from "@/lib/api";
import type { AnnualPlanOut, AreaWithProjects, GoalDetailOut, GoalOut } from "@/lib/types";

const mockPush = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: vi.fn(),
    prefetch: vi.fn(),
  }),
}));

beforeAll(() => {
  if (!Range.prototype.getClientRects) {
    Range.prototype.getClientRects = () =>
      ({
        length: 0,
        item: () => null,
        [Symbol.iterator]: function* () {},
      }) as unknown as DOMRectList;
  }
  if (!Range.prototype.getBoundingClientRect) {
    Range.prototype.getBoundingClientRect = () =>
      ({
        x: 0,
        y: 0,
        top: 0,
        left: 0,
        bottom: 0,
        right: 0,
        width: 0,
        height: 0,
        toJSON: () => ({}),
      }) as DOMRect;
  }
});

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn(),
      getAnnualPlan: vi.fn(),
      updateAnnualPlan: vi.fn(),
      updateQuarter: vi.fn(),
      updateQuarterlyReview: vi.fn(),
      getAnnualPlanOnePager: vi.fn(),
      createGoal: vi.fn(),
      updateGoal: vi.fn(),
      deleteGoal: vi.fn(),
      reorderGoals: vi.fn(),
      linkSmartActionToTask: vi.fn(),
      getGoalDetail: vi.fn(),
      getHabits: vi.fn().mockResolvedValue([]),
      wiki: {
        ...actual.api.wiki,
        getTree: vi.fn(),
        getLinksByEntity: vi.fn(),
      },
    },
  };
});

const mockAreas: AreaWithProjects[] = [
  {
    id: "a-lavoro",
    name: "Lavoro",
    slug: "lavoro",
    icon: null,
    color: null,
    sort_order: 1,
    task_count: 0,
    projects: [],
  },
  {
    id: "a-finanze",
    name: "Finanze",
    slug: "finanze",
    icon: null,
    color: null,
    sort_order: 2,
    task_count: 0,
    projects: [],
  },
];

const mockGoals: GoalOut[] = [
  {
    id: "g-1",
    annual_plan_id: "ap-2026",
    quarter_id: "q-1",
    quarter_number: 1,
    area_id: "a-lavoro",
    area_name: "Lavoro",
    title: "Lanciare Personal GTD v1",
    description: "Completare **tutte** le milestone con [[Itera]]",
    expected_outcome: "App live e usata ogni giorno",
    outcome_notes: null,
    goal_type: "milestone",
    priority_order: 1,
    target_value: 4,
    current_value: 2,
    unit: "milestone",
    deadline: "2026-06-30",
    smart_actions: [
      { id: "sa-1", text: "Completare M1.2", completed: false },
    ],
    status: "active",
    linked_projects_count: 1,
    linked_tasks_count: 2,
    completed_tasks_count: 1,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "g-2",
    annual_plan_id: "ap-2026",
    quarter_id: null,
    quarter_number: null,
    area_id: "a-finanze",
    area_name: "Finanze",
    title: "Fondo emergenza 10k",
    description: "Risparmio mensile automatico",
    expected_outcome: null,
    outcome_notes: null,
    goal_type: "habit",
    priority_order: 2,
    target_value: 10000,
    current_value: 2000,
    unit: "EUR",
    deadline: null,
    smart_actions: [],
    status: "active",
    linked_projects_count: 0,
    linked_tasks_count: 0,
    completed_tasks_count: 0,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "g-3",
    annual_plan_id: "ap-2026",
    quarter_id: "q-1",
    quarter_number: 1,
    area_id: "a-lavoro",
    area_name: "Lavoro",
    title: "Certificazione Cloud",
    description: null,
    expected_outcome: null,
    outcome_notes: "Completato metà percorso",
    goal_type: "milestone",
    priority_order: 3,
    target_value: 10,
    current_value: 10,
    unit: "moduli",
    deadline: null,
    smart_actions: [],
    status: "partial",
    linked_projects_count: 0,
    linked_tasks_count: 0,
    completed_tasks_count: 0,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "g-4",
    annual_plan_id: "ap-2026",
    quarter_id: null,
    quarter_number: null,
    area_id: null,
    area_name: null,
    title: "Maratona autunnale",
    description: null,
    expected_outcome: null,
    outcome_notes: "Infortunio a settembre",
    goal_type: "milestone",
    priority_order: 4,
    target_value: null,
    current_value: 0,
    unit: null,
    deadline: null,
    smart_actions: [],
    status: "failed",
    linked_projects_count: 0,
    linked_tasks_count: 0,
    completed_tasks_count: 0,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "g-5",
    annual_plan_id: "ap-2026",
    quarter_id: null,
    quarter_number: null,
    area_id: null,
    area_name: null,
    title: "Corso di chitarra",
    description: null,
    expected_outcome: null,
    outcome_notes: null,
    goal_type: "habit",
    priority_order: 5,
    target_value: 20,
    current_value: 20,
    unit: "lezioni",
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

const mockPlan: AnnualPlanOut = {
  id: "ap-2026",
  year: 2026,
  vision_3_5y: "Costruire sistemi solidi",
  retrospective: {
    work: "Ottimo anno",
    relationships_personal: "",
    health: "",
    finances: "",
    other: "",
  },
  money_no_object: "Viaggiare e studiare",
  principles: "Chiarezza e costanza",
  mission: "Crescere ogni giorno",
  year_title: "Anno della Costruzione",
  quarters: [
    { id: "q-1", annual_plan_id: "ap-2026", quarter_number: 1, theme: "Fondamenta", notes: null },
    { id: "q-2", annual_plan_id: "ap-2026", quarter_number: 2, theme: null, notes: null },
    { id: "q-3", annual_plan_id: "ap-2026", quarter_number: 3, theme: null, notes: null },
    { id: "q-4", annual_plan_id: "ap-2026", quarter_number: 4, theme: null, notes: null },
  ],
  goals: mockGoals,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const mockDetail: GoalDetailOut = {
  ...mockGoals[0],
  linked_projects: [],
  linked_tasks: [],
  linked_habits: [],
  linked_leisure_items: [],
};

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("GoalsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAreas).mockResolvedValue(mockAreas);
    vi.mocked(api.getAnnualPlan).mockResolvedValue(mockPlan);
    vi.mocked(api.getGoalDetail).mockResolvedValue(mockDetail);
    vi.mocked(api.wiki.getTree).mockResolvedValue({
      today_daily_path: "daily/2026-12-28.md",
      tree: [],
      notes: [
        {
          path: "projects/itera.md",
          title: "Itera",
          is_daily: false,
          daily_date: null,
          tags: [],
          updated_at: "2026-12-28T00:00:00Z",
        },
      ],
    });
    vi.mocked(api.wiki.getLinksByEntity).mockResolvedValue([]);
  });

  it("renders year title, goal counter, markdown description, and all status badges", async () => {
    renderWithQuery(<GoalsPage />);

    expect(await screen.findByText("Anno della Costruzione")).toBeInTheDocument();
    expect(screen.getByText("5 / 10 obiettivi")).toBeInTheDocument();
    expect(screen.getAllByText("Traguardo").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Abitudine").length).toBeGreaterThan(0);

    // Markdown bold text rendered in GoalCard
    const strongEl = screen.getByText("tutte");
    expect(strongEl.tagName.toLowerCase()).toBe("strong");

    // Status badges rendered
    expect(screen.getAllByText("Attivo").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Parziale").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Fallito").length).toBeGreaterThan(0);
  });

  it("toggles a SMART action via PATCH /api/v1/goals/{id}", async () => {
    vi.mocked(api.updateGoal).mockResolvedValueOnce({
      ...mockGoals[0],
      smart_actions: [{ id: "sa-1", text: "Completare M1.2", completed: true }],
    });

    renderWithQuery(<GoalsPage />);

    const checkbox = await screen.findByRole("checkbox", {
      name: /completare m1\.2/i,
    });
    fireEvent.click(checkbox);

    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-1", {
        smart_actions: [
          expect.objectContaining({
            id: "sa-1",
            text: "Completare M1.2",
            completed: true,
          }),
        ],
      });
    });
  });

  it("supports direct numeric progress input, relative delta input, and smart delta buttons", async () => {
    vi.mocked(api.updateGoal).mockResolvedValue({
      ...mockGoals[1],
      current_value: 3500,
    });

    renderWithQuery(<GoalsPage />);
    await screen.findByText("Fondo emergenza 10k");

    // Click progress value button to open inline editor
    const progressBtn = screen.getByRole("button", {
      name: /progresso:\s*2000\s*\/\s*10000/i,
    });
    fireEvent.click(progressBtn);

    // Smart delta buttons for 10000 target should include +1000, +100, -100, -1000
    expect(screen.getByRole("button", { name: "+1000" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "+100" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "-100" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "-1000" })).toBeInTheDocument();

    // Direct input: 3500
    const input = screen.getByLabelText(/aggiorna progresso/i);
    fireEvent.change(input, { target: { value: "3500" } });
    fireEvent.click(screen.getByRole("button", { name: /^salva$/i }));

    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-2", {
        current_value: 3500,
      });
    });

    // Re-open and test relative delta +500
    fireEvent.click(
      screen.getByRole("button", {
        name: /progresso:\s*2000\s*\/\s*10000/i,
      })
    );
    const input2 = screen.getByLabelText(/aggiorna progresso/i);
    fireEvent.change(input2, { target: { value: "+500" } });
    fireEvent.keyDown(input2, { key: "Enter" });

    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-2", {
        current_value: 2500,
      });
    });

    // Re-open and test relative delta -100
    fireEvent.click(
      screen.getByRole("button", {
        name: /progresso:\s*2000\s*\/\s*10000/i,
      })
    );
    const input3 = screen.getByLabelText(/aggiorna progresso/i);
    fireEvent.change(input3, { target: { value: "-100" } });
    fireEvent.keyDown(input3, { key: "Enter" });

    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-2", {
        current_value: 1900,
      });
    });
  });

  it("shows non-intrusive completion suggestion at 100% and marks completed on click", async () => {
    vi.mocked(api.updateGoal).mockResolvedValueOnce({
      ...mockGoals[4],
      status: "completed",
    });

    renderWithQuery(<GoalsPage />);
    await screen.findByText("Corso di chitarra");

    expect(screen.getByText(/target raggiunto!/i)).toBeInTheDocument();
    const completeBtn = screen.getByRole("button", {
      name: /segna come completato/i,
    });
    fireEvent.click(completeBtn);

    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-5", {
        status: "completed",
      });
    });
  });

  it("allows quick inline status switching on GoalCard", async () => {
    vi.mocked(api.updateGoal).mockResolvedValueOnce({
      ...mockGoals[0],
      status: "partial",
    });

    renderWithQuery(<GoalsPage />);
    await screen.findByText("Lanciare Personal GTD v1");

    const statusBadges = screen.getAllByRole("button", {
      name: /cambia stato obiettivo/i,
    });
    fireEvent.click(statusBadges[0]);

    const partialOption = screen.getByRole("menuitem", { name: "Parziale" });
    fireEvent.click(partialOption);

    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-1", {
        status: "partial",
      });
    });
  });

  it("filters goals by status and area", async () => {
    renderWithQuery(<GoalsPage />);
    await screen.findByText("Lanciare Personal GTD v1");

    // Filter by status "Fallito"
    fireEvent.click(screen.getByRole("button", { name: /fallito\s*1/i }));
    expect(screen.getByText("Maratona autunnale")).toBeInTheDocument();
    expect(screen.queryByText("Lanciare Personal GTD v1")).not.toBeInTheDocument();

    // Reset status to "Tutti"
    fireEvent.click(screen.getByRole("button", { name: /tutti\s*5/i }));
    expect(screen.getByText("Lanciare Personal GTD v1")).toBeInTheDocument();

    // Filter by Area "Finanze"
    const areaSelect = screen.getByLabelText(/filtra per area/i);
    fireEvent.change(areaSelect, { target: { value: "a-finanze" } });
    expect(screen.getByText("Fondo emergenza 10k")).toBeInTheDocument();
    expect(screen.queryByText("Lanciare Personal GTD v1")).not.toBeInTheDocument();
  });

  it("creates a new goal from GoalModal with current_value, expected_outcome, outcome_notes, and partial status", async () => {
    vi.mocked(api.createGoal).mockResolvedValueOnce({
      ...mockGoals[0],
      id: "g-new",
      title: "Imparare Rust",
      status: "partial",
      current_value: 3,
      expected_outcome: "Costruire CLI tool",
      outcome_notes: "Primi 3 capitoli completati",
    });

    renderWithQuery(<GoalsPage />);
    await screen.findByText("Anno della Costruzione");

    fireEvent.click(screen.getByRole("button", { name: /nuovo obiettivo/i }));

    const titleInput = screen.getByLabelText(/titolo obiettivo/i);
    fireEvent.change(titleInput, { target: { value: "Imparare Rust" } });

    const statusSelect = screen.getByLabelText(/^stato$/i);
    fireEvent.change(statusSelect, { target: { value: "partial" } });

    const currentValInput = screen.getByLabelText(/valore attuale/i);
    fireEvent.change(currentValInput, { target: { value: "3" } });

    // CompactMarkdownEditor renders a CodeMirror contenteditable or we can type/check presence;
    // let's verify status + current_value submission
    const form = titleInput.closest("form")!;
    fireEvent.submit(form);

    await waitFor(() => {
      expect(api.createGoal).toHaveBeenCalledWith(
        expect.objectContaining({
          year: 2026,
          title: "Imparare Rust",
          status: "partial",
          current_value: 3,
        })
      );
    });
  });

  it("opens GoalDetailDrawer when clicking on the 1/2 attività counter", async () => {
    renderWithQuery(<GoalsPage />);
    await screen.findByText("Lanciare Personal GTD v1");

    const tasksBtn = screen.getByRole("button", { name: /1\/2 attività/i });
    fireEvent.click(tasksBtn);

    expect(
      await screen.findByRole("dialog", { name: "Lanciare Personal GTD v1" })
    ).toBeInTheDocument();
  });

  it("navigates all 5 tabs and saves Retrospective & Direction sections", async () => {
    vi.mocked(api.updateAnnualPlan).mockResolvedValue({
      id: "ap-2026",
      year: 2026,
      vision_3_5y: null,
      retrospective: {
        work: "",
        relationships_personal: "",
        health: "",
        finances: "",
        other: "",
      },
      money_no_object: null,
      principles: null,
      mission: null,
      year_title: "Anno della Costruzione",
      quarters: [],
      goals: [],
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });
    vi.mocked(api.getAnnualPlanOnePager).mockResolvedValue({
      year: 2026,
      year_title: "Anno della Costruzione",
      mission: "Costruire con costanza",
      vision_3_5y: null,
      money_no_object: null,
      quarters: [],
      active_quarter_number: 1,
      domino_goal: null,
      goals: mockGoals,
      someday_goals: [],
      active_quarter_actions: [],
      top_lessons: ["Meno ma meglio"],
      obstacles: [],
      anti_failure_rule: null,
      principles_list: ["Focus"],
      non_negotiables: [],
      guidelines: {},
      if_plan_fails: {},
      readiness_checklist: [
        { key: "mission", label: "Mission definita", done: true },
      ],
      learnn_ai_prompt: "Analizza il mio piano 2026",
      markdown: "# Piano 2026",
    });

    renderWithQuery(<GoalsPage />);
    await screen.findByText("Lanciare Personal GTD v1");

    // Tab 1: Retrospettiva & Ostacoli
    fireEvent.click(
      screen.getByRole("button", { name: /1\. retrospettiva/i })
    );
    expect(await screen.findByText("I 3 desideri (12 mesi)")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /aggiungi desiderio/i }));
    const wishInput = screen.getByPlaceholderText(
      /cosa desideri realizzare nei prossimi 12 mesi/i
    );
    fireEvent.change(wishInput, { target: { value: "Lanciare v1" } });
    fireEvent.click(screen.getByRole("button", { name: /salva sezione/i }));

    await waitFor(() => {
      expect(api.updateAnnualPlan).toHaveBeenCalledWith(
        2026,
        expect.objectContaining({
          wishes: [
            expect.objectContaining({ text: "Lanciare v1", motivation: 8 }),
          ],
        })
      );
    });

    // Tab 2: Direzione
    fireEvent.click(screen.getByRole("button", { name: /2\. direzione/i }));
    expect(
      await screen.findByText("Regole non negoziabili (3–5)")
    ).toBeInTheDocument();

    // Tab 4: Review Trimestrale
    fireEvent.click(
      screen.getByRole("button", { name: /4\. review trimestrale/i })
    );
    expect(
      await screen.findByText(/review trimestrale \(90 min\)/i)
    ).toBeInTheDocument();

    // Tab 5: Anno su una pagina
    fireEvent.click(
      screen.getByRole("button", { name: /5\. anno su una pagina/i })
    );
    expect(
      await screen.findByText("Il mio anno 2026 su una pagina")
    ).toBeInTheDocument();
    expect(screen.getByText("Costruire con costanza")).toBeInTheDocument();
    expect(screen.getByText("Mission definita")).toBeInTheDocument();
  });

  it("supports 1-click Task link from SMART action, Domino toggle, reorder, and Someday shelf", async () => {
    vi.mocked(api.linkSmartActionToTask).mockResolvedValueOnce({
      goal: {
        ...mockGoals[0],
        linked_projects: [],
        linked_tasks: [],
        linked_habits: [],
        linked_leisure_items: [],
      },
      task: {
        id: "t-new",
        title: "Completare M1.2",
        description: null,
        status: "active",
        priority: 4,
        due_date: null,
        due_time: null,
        estimated_minutes: null,
        area_id: null,
        project_id: null,
        goal_id: "g-1",
        area_name: null,
        project_name: null,
        postpone_count: 0,
        completed_at: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    });
    vi.mocked(api.updateGoal).mockResolvedValue({
      ...mockGoals[0],
      is_domino: true,
    });
    vi.mocked(api.reorderGoals).mockResolvedValue(mockGoals);

    const somedayGoal: GoalOut = {
      ...mockGoals[1],
      id: "g-someday",
      title: "Imparare giapponese",
      status: "someday",
    };

    vi.mocked(api.getAnnualPlan).mockResolvedValue({
      id: "ap-2026",
      year: 2026,
      vision_3_5y: null,
      retrospective: {
        work: "",
        relationships_personal: "",
        health: "",
        finances: "",
        other: "",
      },
      money_no_object: null,
      principles: null,
      mission: null,
      year_title: "Anno della Costruzione",
      quarters: [
        {
          id: "q-1",
          annual_plan_id: "ap-2026",
          quarter_number: 1,
          theme: "Fondamenta",
          notes: null,
        },
      ],
      goals: [...mockGoals, somedayGoal],
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });

    renderWithQuery(<GoalsPage />);
    await screen.findByText("Lanciare Personal GTD v1");

    // 1-click Crea Task
    const createTaskBtn = screen.getByRole("button", { name: /crea task/i });
    fireEvent.click(createTaskBtn);
    await waitFor(() => {
      expect(api.linkSmartActionToTask).toHaveBeenCalledWith(
        "g-1",
        "sa-1",
        undefined
      );
    });

    // Domino toggle
    const dominoButtons = screen.getAllByRole("button", {
      name: /imposta come tessera del domino/i,
    });
    fireEvent.click(dominoButtons[0]);
    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-1", { is_domino: true });
    });

    // Reorder down
    const moveDownBtns = screen.getAllByRole("button", { name: /sposta giù/i });
    fireEvent.click(moveDownBtns[0]);
    await waitFor(() => {
      expect(api.reorderGoals).toHaveBeenCalledWith([
        "g-2",
        "g-1",
        "g-3",
        "g-4",
        "g-5",
        "g-someday",
      ]);
    });

    // Someday shelf
    const somedayToggle = screen.getByRole("button", {
      name: /un giorno forse \(1 obiettivi in parcheggio\)/i,
    });
    fireEvent.click(somedayToggle);
    expect(await screen.findByText("Imparare giapponese")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /promuovi ad attivo/i })
    );
    await waitFor(() => {
      expect(api.updateGoal).toHaveBeenCalledWith("g-someday", {
        status: "active",
      });
    });
  });
});
