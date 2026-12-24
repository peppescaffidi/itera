import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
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
    mockSearchParams = new URLSearchParams("path=daily/2026-12-22.md");
    vi.mocked(api.wiki.getTree).mockResolvedValue(mockTree);
    vi.mocked(api.wiki.getNote).mockResolvedValue(mockDailyNote);
    vi.mocked(api.wiki.getDailyToday).mockResolvedValue(mockDailyNote);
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
});
