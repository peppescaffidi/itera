import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AiChatSidebar } from "@/components/AiChatSidebar";
import { Providers, useAiChat } from "@/components/Providers";
import { api } from "@/lib/api";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAISettings: vi.fn(),
      getAIChatHistory: vi.fn(),
      sendAIChatMessage: vi.fn(),
      clearAIChatHistory: vi.fn(),
      generateGoalCoachDraft: vi.fn(),
      updateAnnualPlan: vi.fn(),
      getAreas: vi.fn().mockResolvedValue([]),
      getAnnualPlan: vi.fn().mockResolvedValue({
        id: "ap-2026",
        year: 2026,
        vision_3_5y: null,
        retrospective: {},
        money_no_object: null,
        principles: null,
        mission: null,
        year_title: null,
        quarters: [],
        goals: [],
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      }),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("AiChatSidebar", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAISettings).mockResolvedValue({
      provider: "ollama",
      model: "llama3.2",
      base_url: "http://host.docker.internal:11434/v1",
      has_api_key: false,
      api_key_masked: null,
      temperature: 0.3,
      timezone: "Europe/Rome",
      work_start_hour: 8,
      work_end_hour: 20,
    });
    vi.mocked(api.getAIChatHistory).mockResolvedValue([
      {
        id: "m1",
        session_id: "default",
        context_type: "chat",
        role: "assistant",
        content: "Ciao! Come posso aiutarti oggi?",
        created_at: "2026-12-02T10:00:00Z",
      },
    ]);
  });

  it("renders chat history, provider badge, and sends a message", async () => {
    vi.mocked(api.sendAIChatMessage).mockResolvedValueOnce({
      user_message: {
        id: "m2",
        session_id: "default",
        context_type: "chat",
        role: "user",
        content: "Cosa faccio adesso?",
        created_at: "2026-12-02T10:01:00Z",
      },
      assistant_message: {
        id: "m3",
        session_id: "default",
        context_type: "chat",
        role: "assistant",
        content: "Ti consiglio di iniziare dal task P1.",
        created_at: "2026-12-02T10:01:02Z",
      },
      provider: "ollama",
      model: "llama3.2",
    });

    renderWithQuery(<AiChatSidebar open onClose={vi.fn()} />);

    expect(
      await screen.findByText("Ciao! Come posso aiutarti oggi?")
    ).toBeInTheDocument();
    expect(screen.getByText(/ollama · llama3\.2/i)).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/chiedi all'assistente/i);
    fireEvent.change(input, { target: { value: "Cosa faccio adesso?" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(api.sendAIChatMessage).toHaveBeenCalledWith(
        "Cosa faccio adesso?",
        "default"
      );
    });
  });

  it("clears chat history when Pulisci chat is clicked", async () => {
    vi.mocked(api.clearAIChatHistory).mockResolvedValueOnce(undefined);
    renderWithQuery(<AiChatSidebar open onClose={vi.fn()} />);

    const clearBtn = await screen.findByRole("button", {
      name: /pulisci chat/i,
    });
    fireEvent.click(clearBtn);

    await waitFor(() => {
      expect(api.clearAIChatHistory).toHaveBeenCalledWith("default");
    });
  });

  it("includes evening leisure quick prompt when chat history is empty", async () => {
    vi.mocked(api.getAIChatHistory).mockResolvedValueOnce([]);
    vi.mocked(api.sendAIChatMessage).mockResolvedValueOnce({
      user_message: {
        id: "m4",
        session_id: "default",
        context_type: "chat",
        role: "user",
        content: "Cosa posso fare stasera? Consigliami qualcosa per rilassarmi",
        created_at: "2026-12-16T21:00:00Z",
      },
      assistant_message: {
        id: "m5",
        session_id: "default",
        context_type: "chat",
        role: "assistant",
        content: "Puoi leggere un capitolo del tuo libro.",
        created_at: "2026-12-16T21:00:02Z",
      },
      provider: "ollama",
      model: "llama3.2",
    });

    renderWithQuery(<AiChatSidebar open onClose={vi.fn()} />);

    const leisurePromptBtn = await screen.findByRole("button", {
      name: "Cosa posso fare stasera? Consigliami qualcosa per rilassarmi",
    });
    fireEvent.click(leisurePromptBtn);

    await waitFor(() => {
      expect(api.sendAIChatMessage).toHaveBeenCalledWith(
        "Cosa posso fare stasera? Consigliami qualcosa per rilassarmi",
        "default"
      );
    });
  });

  it("supports coaching mode with isolated session_id, draft generation, and apply to fields", async () => {
    vi.mocked(api.generateGoalCoachDraft).mockResolvedValueOnce({
      coaching_mode: "step3_direction",
      summary: "Ho sintetizzato la tua mission 2026.",
      annual_plan_patch: {
        year_title: "Anno della Chiarezza",
        mission: "Costruire prodotti semplici e utili.",
      },
    });
    vi.mocked(api.updateAnnualPlan).mockResolvedValueOnce({
      id: "ap-2026",
      year: 2026,
      vision_3_5y: null,
      retrospective: {},
      money_no_object: null,
      principles: null,
      mission: "Costruire prodotti semplici e utili.",
      year_title: "Anno della Chiarezza",
      quarters: [],
      goals: [],
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });

    function CoachingHarness() {
      const { isOpen, closeChat, openCoachingChat } = useAiChat();
      return (
        <>
          <button
            type="button"
            onClick={() =>
              openCoachingChat({
                mode: "step3_direction",
                year: 2026,
                title: "Passo 3: Direzione",
              })
            }
          >
            Apri Coach
          </button>
          <AiChatSidebar open={isOpen} onClose={closeChat} />
        </>
      );
    }

    render(
      <Providers>
        <CoachingHarness />
      </Providers>
    );

    fireEvent.click(screen.getByRole("button", { name: "Apri Coach" }));

    expect(
      await screen.findByText(/coach ai · passo 3: direzione/i)
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Ciao! Come posso aiutarti oggi?")
    ).toBeInTheDocument();

    const draftBtn = screen.getByRole("button", { name: /genera bozza/i });
    fireEvent.click(draftBtn);

    expect(
      await screen.findByText("Ho sintetizzato la tua mission 2026.")
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /applica bozza ai campi/i })
    );

    await waitFor(() => {
      expect(api.updateAnnualPlan).toHaveBeenCalledWith(2026, {
        year_title: "Anno della Chiarezza",
        mission: "Costruire prodotti semplici e utili.",
      });
    });
  });
});
