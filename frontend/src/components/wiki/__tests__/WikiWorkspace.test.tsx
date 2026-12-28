import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { WikiWorkspace } from "../WikiWorkspace";
import type { WikiNoteOut, WikiTreeOut } from "@/lib/types";

const mockReplace = vi.fn();
const mockPush = vi.fn();
let mockSearchParams = new URLSearchParams("path=daily/2026-12-22.md");

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: mockReplace,
    back: vi.fn(),
    prefetch: vi.fn(),
  }),
  useSearchParams: () => mockSearchParams,
  usePathname: () => "/wiki",
  useParams: () => ({}),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getAreas: vi.fn().mockResolvedValue([]),
      getGoals: vi.fn().mockResolvedValue([]),
      getTasks: vi.fn().mockResolvedValue([]),
      completeTask: vi.fn().mockResolvedValue({}),
      updateTask: vi.fn().mockResolvedValue({}),
      wiki: {
        getTree: vi.fn(),
        getDailyToday: vi.fn(),
        getNote: vi.fn(),
        createNote: vi.fn(),
        saveNote: vi.fn(),
        moveNote: vi.fn(),
        deleteNote: vi.fn(),
        createFolder: vi.fn(),
        moveFolder: vi.fn(),
        deleteFolder: vi.fn(),
        addEntityLink: vi.fn(),
        removeEntityLink: vi.fn(),
        getLinksByEntity: vi.fn().mockResolvedValue([]),
      },
    },
  };
});

const mockTree: WikiTreeOut = {
  today_daily_path: "daily/2026-12-22.md",
  tree: [
    {
      name: "daily",
      path: "daily",
      type: "folder",
      children: [
        {
          name: "2026-12-22.md",
          path: "daily/2026-12-22.md",
          type: "file",
          title: "2026-12-22",
          is_daily: true,
          daily_date: "2026-12-22",
          children: [],
        },
      ],
    },
  ],
  notes: [
    {
      path: "daily/2026-12-22.md",
      title: "2026-12-22",
      is_daily: true,
      daily_date: "2026-12-22",
      tags: ["daily"],
      updated_at: "2026-12-22T09:00:00Z",
    },
  ],
};

const mockDailyNote: WikiNoteOut = {
  path: "daily/2026-12-22.md",
  title: "2026-12-22",
  content: "# 2026-12-22\n\n- [ ] Task dal daily <!-- task:t-1 -->\n\nVedi [[Nuova Idea]]",
  etag: "etag-1",
  is_daily: true,
  daily_date: "2026-12-22",
  is_today_daily: true,
  wikilinks: ["Nuova Idea"],
  tags: ["daily"],
  backlinks: [],
  entity_links: [],
  created_at: "2026-12-22T08:00:00Z",
  updated_at: "2026-12-22T09:00:00Z",
};

function renderWorkspace() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <WikiWorkspace />
    </QueryClientProvider>
  );
}

describe("WikiWorkspace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    mockSearchParams = new URLSearchParams("path=daily/2026-12-22.md");
    vi.mocked(api.wiki.getTree).mockResolvedValue(mockTree);
    vi.mocked(api.wiki.getNote).mockResolvedValue(mockDailyNote);
    vi.mocked(api.wiki.getDailyToday).mockResolvedValue(mockDailyNote);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders full-bleed data-wiki-wide layout with toolbar and inspector", async () => {
    const { container } = renderWorkspace();
    expect(container.querySelector('[data-wiki-wide="true"]')).not.toBeNull();

    expect(await screen.findByText("Daily Note")).toBeInTheDocument();
    expect(screen.getByText("#daily")).toBeInTheDocument();
    expect(screen.getByTestId("wiki-save-status")).toHaveTextContent("Salvato");
  });

  it("creates and opens missing note when clicking unresolved [[wikilink]] in Reading mode", async () => {
    const createdNote: WikiNoteOut = {
      ...mockDailyNote,
      path: "nuova-idea.md",
      title: "Nuova Idea",
      content: "# Nuova Idea\n\n",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      etag: "etag-new",
    };
    vi.mocked(api.wiki.createNote).mockResolvedValueOnce(createdNote);

    renderWorkspace();
    await screen.findByText("Daily Note");

    fireEvent.click(screen.getByRole("button", { name: "Reading" }));
    fireEvent.click(screen.getByRole("button", { name: "Nuova Idea" }));

    await waitFor(() => {
      expect(api.wiki.createNote).toHaveBeenCalledWith({
        path: "nuova-idea.md",
        content: "# Nuova Idea\n\n",
      });
    });
    expect(mockReplace).toHaveBeenCalledWith("/wiki?path=nuova-idea.md");
  });

  it("shows 409 conflict banner and allows reloading server version", async () => {
    vi.mocked(api.wiki.saveNote).mockRejectedValueOnce(
      new ApiError("Conflict", 409)
    );

    renderWorkspace();
    await screen.findByText("Daily Note");

    fireEvent.click(screen.getByRole("button", { name: "Salva nota" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Conflitto rilevato/i
    );
    expect(
      screen.getByRole("button", { name: "Ricarica versione server" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Sovrascrivi comunque" })
    ).toBeInTheDocument();
  });

  it("saves today's daily note atomically without double-calling api.completeTask when toggling a task checkbox", async () => {
    vi.mocked(api.wiki.saveNote).mockResolvedValueOnce({
      ...mockDailyNote,
      content:
        "# 2026-12-22\n\n- [x] Task dal daily <!-- task:t-1 -->\n\nVedi [[Nuova Idea]]",
      etag: "etag-2",
      toggled_task_ids: ["t-1"],
    });

    renderWorkspace();
    await screen.findByText("Daily Note");

    fireEvent.click(screen.getByRole("button", { name: "Reading" }));
    const checkbox = screen.getByRole("checkbox");
    fireEvent.click(checkbox);

    await waitFor(() => {
      expect(api.wiki.saveNote).toHaveBeenCalledWith(
        expect.objectContaining({
          path: "daily/2026-12-22.md",
          content: expect.stringContaining("- [x] Task dal daily <!-- task:t-1 -->"),
          expected_etag: null,
        })
      );
    });
    expect(api.completeTask).not.toHaveBeenCalled();
  });

  it("completes linked task via api.completeTask when checking task checkbox in a non-daily note", async () => {
    const projectNote: WikiNoteOut = {
      ...mockDailyNote,
      path: "projects/alpha.md",
      title: "Alpha",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      content: "# Alpha\n\n- [ ] Task progetto <!-- task:t-2 -->",
    };
    mockSearchParams = new URLSearchParams("path=projects/alpha.md");
    vi.mocked(api.wiki.getNote).mockResolvedValueOnce(projectNote);
    vi.mocked(api.wiki.saveNote).mockResolvedValueOnce({
      ...projectNote,
      content: "# Alpha\n\n- [x] Task progetto <!-- task:t-2 -->",
      etag: "etag-3",
    });

    renderWorkspace();
    await screen.findByText("alpha");

    fireEvent.click(screen.getByRole("button", { name: "Reading" }));
    const checkbox = screen.getByRole("checkbox");
    fireEvent.click(checkbox);

    await waitFor(() => {
      expect(api.completeTask).toHaveBeenCalledWith("t-2");
    });
    await waitFor(() => {
      expect(api.wiki.saveNote).toHaveBeenCalled();
    });
  });

  it("persists autosave toggle preference in localStorage and defaults to enabled", async () => {
    renderWorkspace();
    await screen.findByText("Daily Note");

    const toggle = screen.getByTestId("wiki-autosave-toggle");
    expect(toggle).toHaveAttribute("role", "switch");
    expect(toggle).toHaveAttribute("aria-checked", "true");

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "false");
    expect(localStorage.getItem("wiki_autosave_enabled")).toBe("false");

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "true");
    expect(localStorage.getItem("wiki_autosave_enabled")).toBe("true");
  });

  it("restores disabled autosave preference from localStorage on mount", async () => {
    localStorage.setItem("wiki_autosave_enabled", "false");
    renderWorkspace();
    await screen.findByText("Daily Note");

    expect(screen.getByTestId("wiki-autosave-toggle")).toHaveAttribute(
      "aria-checked",
      "false"
    );
  });

  it("waits 5s of inactivity before autosaving when enabled, and resets debounce on new edits", async () => {
    const plainNote: WikiNoteOut = {
      ...mockDailyNote,
      path: "notes/todo.md",
      title: "Todo",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      content: "# Todo\n\n- [ ] Voce uno\n- [ ] Voce due",
    };
    mockSearchParams = new URLSearchParams("path=notes/todo.md");
    vi.mocked(api.wiki.getNote).mockResolvedValueOnce(plainNote);
    vi.mocked(api.wiki.saveNote).mockResolvedValue({
      ...plainNote,
      etag: "etag-saved",
    });

    renderWorkspace();
    await screen.findByText("todo");

    fireEvent.click(screen.getByRole("button", { name: "Reading" }));
    const checkboxes = screen.getAllByRole("checkbox");

    vi.useFakeTimers();

    // First edit at t=0
    fireEvent.click(checkboxes[0]);
    expect(screen.getByTestId("wiki-save-status")).toHaveTextContent(
      "Modifiche non salvate"
    );

    // At 4.9s, autosave must not have fired yet
    await vi.advanceTimersByTimeAsync(4900);
    expect(api.wiki.saveNote).not.toHaveBeenCalled();

    // Second edit at 4.9s resets the 5s inactivity timer
    fireEvent.click(checkboxes[1]);
    await vi.advanceTimersByTimeAsync(4900);
    expect(api.wiki.saveNote).not.toHaveBeenCalled();

    // Completing 5s from the last edit triggers autosave
    await vi.advanceTimersByTimeAsync(100);
    expect(api.wiki.saveNote).toHaveBeenCalledTimes(1);
    expect(api.wiki.saveNote).toHaveBeenCalledWith(
      expect.objectContaining({
        path: "notes/todo.md",
        content: expect.stringContaining("- [x] Voce uno"),
      })
    );
  });

  it("cancels pending autosave when toggled off and saves immediately when re-enabled with dirty edits", async () => {
    const plainNote: WikiNoteOut = {
      ...mockDailyNote,
      path: "notes/draft.md",
      title: "Draft",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      content: "# Draft\n\n- [ ] Punto locale",
    };
    mockSearchParams = new URLSearchParams("path=notes/draft.md");
    vi.mocked(api.wiki.getNote).mockResolvedValueOnce(plainNote);
    vi.mocked(api.wiki.saveNote).mockResolvedValueOnce({
      ...plainNote,
      content: "# Draft\n\n- [x] Punto locale",
      etag: "etag-2",
    });

    renderWorkspace();
    await screen.findByText("draft");

    fireEvent.click(screen.getByRole("button", { name: "Reading" }));
    const toggle = screen.getByTestId("wiki-autosave-toggle");

    vi.useFakeTimers();

    // Edit while autosave is enabled, then disable before 5s
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "false");

    await vi.advanceTimersByTimeAsync(6000);
    expect(api.wiki.saveNote).not.toHaveBeenCalled();
    expect(screen.getByTestId("wiki-save-status")).toHaveTextContent(
      "Modifiche non salvate"
    );

    // Re-enabling autosave saves pending dirty edits immediately
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "true");
    await vi.advanceTimersByTimeAsync(0);
    expect(api.wiki.saveNote).toHaveBeenCalledTimes(1);
  });

  it("prompts for confirmation when navigating with unsaved edits and supports cancel, discard, and save-and-continue", async () => {
    const noteA: WikiNoteOut = {
      ...mockDailyNote,
      path: "notes/a.md",
      title: "Nota A",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      content: "# Nota A\n\n- [ ] Voce locale\n\nVedi [[Nota B]]",
    };
    const noteB: WikiNoteOut = {
      ...mockDailyNote,
      path: "notes/b.md",
      title: "Nota B",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      content: "# Nota B\n\nContenuto B",
      etag: "etag-b",
    };
    const treeWithTwoNotes: WikiTreeOut = {
      today_daily_path: "daily/2026-12-22.md",
      tree: [
        {
          name: "notes",
          path: "notes",
          type: "folder",
          children: [
            {
              name: "a.md",
              path: "notes/a.md",
              type: "file",
              title: "Nota A",
              is_daily: false,
              daily_date: null,
              children: [],
            },
            {
              name: "b.md",
              path: "notes/b.md",
              type: "file",
              title: "Nota B",
              is_daily: false,
              daily_date: null,
              children: [],
            },
          ],
        },
      ],
      notes: [
        {
          path: "notes/a.md",
          title: "Nota A",
          is_daily: false,
          daily_date: null,
          tags: [],
          updated_at: "2026-12-22T09:00:00Z",
        },
        {
          path: "notes/b.md",
          title: "Nota B",
          is_daily: false,
          daily_date: null,
          tags: [],
          updated_at: "2026-12-22T09:00:00Z",
        },
      ],
    };

    localStorage.setItem("wiki_autosave_enabled", "false");
    mockSearchParams = new URLSearchParams("path=notes/a.md");
    vi.mocked(api.wiki.getTree).mockResolvedValue(treeWithTwoNotes);
    vi.mocked(api.wiki.getNote).mockImplementation(async (p) =>
      p === "notes/b.md" ? noteB : noteA
    );
    vi.mocked(api.wiki.saveNote).mockResolvedValueOnce({
      ...noteA,
      content: "# Nota A\n\n- [x] Voce locale\n\nVedi [[Nota B]]",
      etag: "etag-a2",
    });

    renderWorkspace();
    await screen.findByText("a");

    fireEvent.click(screen.getByRole("button", { name: "Reading" }));
    fireEvent.click(screen.getByRole("checkbox"));
    expect(screen.getByTestId("wiki-save-status")).toHaveTextContent(
      "Modifiche non salvate"
    );

    // beforeunload warns when dirty
    const unloadEvent = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unloadEvent);
    expect(unloadEvent.defaultPrevented).toBe(true);

    // Clicking wikilink to Nota B opens unsaved confirmation dialog
    fireEvent.click(screen.getByRole("button", { name: "Nota B" }));
    expect(
      screen.getByRole("dialog", { name: "Modifiche non salvate" })
    ).toBeInTheDocument();

    // Cancel keeps current note
    fireEvent.click(screen.getByRole("button", { name: "Annulla" }));
    expect(
      screen.queryByRole("dialog", { name: "Modifiche non salvate" })
    ).not.toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();

    // Save and continue saves Note A then navigates to Note B
    fireEvent.click(screen.getByRole("button", { name: "Nota B" }));
    fireEvent.click(screen.getByRole("button", { name: "Salva e continua" }));

    await waitFor(() => {
      expect(api.wiki.saveNote).toHaveBeenCalledWith(
        expect.objectContaining({
          path: "notes/a.md",
          content: expect.stringContaining("- [x] Voce locale"),
        })
      );
    });
    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith("/wiki?path=notes%2Fb.md");
    });
  });

  it("discards unsaved edits when choosing Scarta modifiche", async () => {
    const noteA: WikiNoteOut = {
      ...mockDailyNote,
      path: "notes/a.md",
      title: "Nota A",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      content: "# Nota A\n\n- [ ] Voce locale\n\nVedi [[Nuova Nota]]",
    };
    const createdNote: WikiNoteOut = {
      ...mockDailyNote,
      path: "nuova-nota.md",
      title: "Nuova Nota",
      is_daily: false,
      daily_date: null,
      is_today_daily: false,
      content: "# Nuova Nota\n\n",
      etag: "etag-new",
    };

    localStorage.setItem("wiki_autosave_enabled", "false");
    mockSearchParams = new URLSearchParams("path=notes/a.md");
    vi.mocked(api.wiki.getNote).mockResolvedValueOnce(noteA);
    vi.mocked(api.wiki.createNote).mockResolvedValueOnce(createdNote);

    renderWorkspace();
    await screen.findByText("a");

    fireEvent.click(screen.getByRole("button", { name: "Reading" }));
    fireEvent.click(screen.getByRole("checkbox"));

    fireEvent.click(screen.getByRole("button", { name: "Nuova Nota" }));
    expect(
      screen.getByRole("dialog", { name: "Modifiche non salvate" })
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Scarta modifiche" }));

    await waitFor(() => {
      expect(api.wiki.createNote).toHaveBeenCalledWith({
        path: "nuova-nota.md",
        content: "# Nuova Nota\n\n",
      });
    });
    expect(api.wiki.saveNote).not.toHaveBeenCalled();
  });
});
