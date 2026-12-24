import React from "react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { WikiMarkdownEditor } from "../WikiMarkdownEditor";
import {
  parseCalendarLine,
  resolveWikilinkTarget,
  stripTaskComment,
} from "../obsidianLivePreview";
import type { WikiNoteSummaryOut } from "@/lib/types";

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

const mockNotes: WikiNoteSummaryOut[] = [
  {
    path: "projects/itera.md",
    title: "Itera",
    is_daily: false,
    daily_date: null,
    tags: ["dev"],
    updated_at: "2026-12-22T10:00:00Z",
  },
];

describe("obsidianLivePreview helpers", () => {
  it("parses calendar lines with time range and all-day labels", () => {
    expect(parseCalendarLine("09:30–10:30 Standup Team")).toEqual({
      timeBadge: "09:30–10:30",
      title: "Standup Team",
    });
    expect(parseCalendarLine("Tutto il giorno Compleanno Marco")).toEqual({
      timeBadge: "Tutto il giorno",
      title: "Compleanno Marco",
    });
  });

  it("strips task HTML comment metadata cleanly", () => {
    expect(stripTaskComment("Comprare il latte <!-- task:abc-123 -->")).toBe(
      "Comprare il latte"
    );
  });

  it("resolves wikilinks by stem, path, or title case-insensitively", () => {
    expect(resolveWikilinkTarget("itera", mockNotes)?.path).toBe(
      "projects/itera.md"
    );
    expect(resolveWikilinkTarget("projects/itera", mockNotes)?.path).toBe(
      "projects/itera.md"
    );
    expect(resolveWikilinkTarget("missing-note", mockNotes)).toBeNull();
  });
});

describe("WikiMarkdownEditor", () => {
  it("renders Reading Mode with hidden task comments, calendar badge, wikilinks, tags, and clickable checkboxes", () => {
    const onOpenWikilink = vi.fn();
    const onToggleTask = vi.fn();
    const md = [
      "# Daily 2026-12-22",
      "- 📅 09:30–10:30 Sync progetto",
      "- [ ] Scrivere test <!-- task:uuid-1234 -->",
      "Collegato a [[Itera]] #produttivita",
    ].join("\n");

    render(
      <WikiMarkdownEditor
        notePath="daily/2026-12-22.md"
        value={md}
        mode="reading"
        notes={mockNotes}
        onChange={vi.fn()}
        onSaveNow={vi.fn()}
        onOpenWikilink={onOpenWikilink}
        onToggleTask={onToggleTask}
      />
    );

    expect(screen.getByText("Daily 2026-12-22")).toBeInTheDocument();
    expect(screen.getByText("09:30–10:30")).toBeInTheDocument();
    expect(screen.getByText("Sync progetto")).toBeInTheDocument();
    expect(screen.getByText("Scrivere test")).toBeInTheDocument();
    expect(screen.queryByText(/uuid-1234/)).not.toBeInTheDocument();
    expect(screen.getByText("#produttivita")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Itera" }));
    expect(onOpenWikilink).toHaveBeenCalledWith("Itera");

    fireEvent.click(screen.getByRole("checkbox"));
    expect(onToggleTask).toHaveBeenCalledWith("uuid-1234", 2, true);
  });

  it("mounts CodeMirror 6 in Live Preview and Source modes", () => {
    const { rerender } = render(
      <WikiMarkdownEditor
        notePath="test.md"
        value="# Titolo\n\nTesto"
        mode="live"
        notes={mockNotes}
        onChange={vi.fn()}
        onSaveNow={vi.fn()}
        onOpenWikilink={vi.fn()}
        onToggleTask={vi.fn()}
      />
    );

    expect(screen.getByTestId("wiki-editor-live")).toBeInTheDocument();
    expect(
      screen.getByTestId("wiki-editor-live").querySelector(".cm-editor")
    ).not.toBeNull();

    rerender(
      <WikiMarkdownEditor
        notePath="test.md"
        value="# Titolo\n\nTesto"
        mode="source"
        notes={mockNotes}
        onChange={vi.fn()}
        onSaveNow={vi.fn()}
        onOpenWikilink={vi.fn()}
        onToggleTask={vi.fn()}
      />
    );

    expect(screen.getByTestId("wiki-editor-source")).toBeInTheDocument();
  });
});
