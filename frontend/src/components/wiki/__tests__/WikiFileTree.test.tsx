import React from "react";
import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import {
  validateAndNormalizeNoteName,
  WikiFileTree,
} from "../WikiFileTree";
import type { WikiTreeNodeOut } from "@/lib/types";

const mockTree: WikiTreeNodeOut[] = [
  {
    name: "notes",
    path: "notes",
    type: "folder",
    children: [
      {
        name: "architettura.md",
        path: "notes/architettura.md",
        type: "file",
        title: "Architettura",
        children: [],
      },
    ],
  },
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
  {
    name: "home.md",
    path: "home.md",
    type: "file",
    title: "Home",
    children: [],
  },
];

function makeProps(overrides: Partial<React.ComponentProps<typeof WikiFileTree>> = {}) {
  return {
    tree: mockTree,
    todayDailyPath: "daily/2026-12-22.md",
    selectedPath: "daily/2026-12-22.md",
    onSelectNote: vi.fn(),
    onOpenTodayDaily: vi.fn(),
    onCreateNote: vi.fn().mockResolvedValue(undefined),
    onCreateFolder: vi.fn().mockResolvedValue(undefined),
    onRenameNote: vi.fn().mockResolvedValue(undefined),
    onRenameFolder: vi.fn().mockResolvedValue(undefined),
    onDeleteNote: vi.fn().mockResolvedValue(undefined),
    onDeleteFolder: vi.fn().mockResolvedValue(undefined),
    onMoveNote: vi.fn().mockResolvedValue(undefined),
    onMoveFolder: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
}

describe("validateAndNormalizeNoteName", () => {
  it("auto-appends .md when no extension is provided", () => {
    expect(validateAndNormalizeNoteName("Appunti")).toEqual({
      value: "Appunti.md",
      error: null,
    });
  });

  it("accepts .md files", () => {
    expect(validateAndNormalizeNoteName("guida.md")).toEqual({
      value: "guida.md",
      error: null,
    });
  });

  it("rejects non-.md extensions", () => {
    expect(validateAndNormalizeNoteName("documento.txt").error).toMatch(/\.md/i);
    expect(validateAndNormalizeNoteName("file.pdf").error).toMatch(/\.md/i);
  });
});

describe("WikiFileTree", () => {
  it("pins daily/ folder at the top and hides rename/delete on root daily", () => {
    render(<WikiFileTree {...makeProps()} />);

    const dailyLabel = screen.getByText("Daily Notes");
    const notesLabel = screen.getByText("notes");
    expect(
      dailyLabel.compareDocumentPosition(notesLabel) &
        Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();

    expect(screen.queryByLabelText("Rinomina daily")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Elimina daily")).not.toBeInTheDocument();
  });

  it("validates .md extension when creating a new note", async () => {
    const onCreateNote = vi.fn().mockResolvedValue(undefined);
    render(<WikiFileTree {...makeProps({ onCreateNote })} />);

    fireEvent.click(screen.getByLabelText("Nuova nota"));
    const input = screen.getByLabelText("Nome nuova nota");

    fireEvent.change(input, { target: { value: "bad.txt" } });
    fireEvent.submit(input.closest("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent(".md");
    expect(onCreateNote).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: "idea-nuova" } });
    fireEvent.submit(input.closest("form")!);
    await waitFor(() => {
      expect(onCreateNote).toHaveBeenCalledWith("idea-nuova.md");
    });
  });

  it("supports inline delete confirmation for notes", async () => {
    const onDeleteNote = vi.fn().mockResolvedValue(undefined);
    render(<WikiFileTree {...makeProps({ onDeleteNote })} />);

    fireEvent.click(screen.getByLabelText("Elimina home.md"));
    const dialog = screen.getByRole("dialog", { name: "Conferma eliminazione" });
    expect(dialog).toHaveTextContent("home.md");

    fireEvent.click(screen.getByRole("button", { name: "Elimina" }));
    await waitFor(() => {
      expect(onDeleteNote).toHaveBeenCalledWith("home.md");
    });
  });

  it("moves a note when dragged and dropped onto a folder", async () => {
    const onMoveNote = vi.fn().mockResolvedValue(undefined);
    const { container } = render(<WikiFileTree {...makeProps({ onMoveNote })} />);

    const homeNode = container.querySelector('[data-file-path="home.md"]')!;
    const notesFolder = container.querySelector('[data-folder-path="notes"]')!;

    const dataStore: Record<string, string> = {};
    const dt = {
      effectAllowed: "move",
      setData: (k: string, v: string) => {
        dataStore[k] = v;
      },
      getData: (k: string) => dataStore[k] ?? "",
    };

    fireEvent.dragStart(homeNode, { dataTransfer: dt });
    fireEvent.dragOver(notesFolder, { dataTransfer: dt });
    fireEvent.drop(notesFolder, { dataTransfer: dt });

    await waitFor(() => {
      expect(onMoveNote).toHaveBeenCalledWith("home.md", "notes/home.md");
    });
  });
});
