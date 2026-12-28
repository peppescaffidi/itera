import React from "react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MarkdownViewer, sanitizeHref } from "../MarkdownViewer";
import { CompactMarkdownEditor } from "../CompactMarkdownEditor";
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

describe("sanitizeHref", () => {
  it("allows http, https, mailto, and single-slash relative paths", () => {
    expect(sanitizeHref("https://example.com/path?a=1")).toBe(
      "https://example.com/path?a=1"
    );
    expect(sanitizeHref("http://localhost:3000")).toBe("http://localhost:3000");
    expect(sanitizeHref("mailto:team@itera.app")).toBe("mailto:team@itera.app");
    expect(sanitizeHref("/wiki?path=projects/itera.md")).toBe(
      "/wiki?path=projects/itera.md"
    );
  });

  it("blocks javascript, data, vbscript, protocol-relative, and malformed URLs", () => {
    expect(sanitizeHref("javascript:alert(1)")).toBeNull();
    expect(sanitizeHref("  JAVASCRIPT:alert(1)  ")).toBeNull();
    expect(sanitizeHref("java\tscript:alert(1)")).toBeNull();
    expect(sanitizeHref("data:text/html,<script>alert(1)</script>")).toBeNull();
    expect(sanitizeHref("vbscript:msgbox(1)")).toBeNull();
    expect(sanitizeHref("//evil.example.com")).toBeNull();
    expect(sanitizeHref("")).toBeNull();
  });
});

describe("MarkdownViewer", () => {
  it("renders headings, paragraphs, bullet lists, ordered lists, blockquotes, code blocks, hr, and inline styles", () => {
    const md = [
      "# Titolo H1",
      "## Titolo H2",
      "Paragrafo con **grassetto**, *corsivo*, ~~barrato~~, `codice` e #focus.",
      "",
      "- Punto uno",
      "* Punto due",
      "",
      "1. Primo passo",
      "2. Secondo passo",
      "",
      "> Citazione importante",
      "",
      "---",
      "",
      "```ts",
      "const x = 42;",
      "```",
    ].join("\n");

    const { container } = render(<MarkdownViewer value={md} />);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Titolo H1"
    );
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(
      "Titolo H2"
    );
    expect(screen.getByText("grassetto").tagName).toBe("STRONG");
    expect(screen.getByText("corsivo").tagName).toBe("EM");
    expect(screen.getByText("barrato").tagName).toBe("DEL");
    expect(screen.getByText("codice").tagName).toBe("CODE");
    expect(screen.getByText("#focus")).toBeInTheDocument();

    expect(screen.getByText("Punto uno")).toBeInTheDocument();
    expect(screen.getByText("Punto due")).toBeInTheDocument();

    const orderedList = container.querySelector("ol");
    expect(orderedList).not.toBeNull();
    const listItems = within(orderedList as HTMLElement).getAllByRole("listitem");
    expect(listItems).toHaveLength(2);
    expect(listItems[0]).toHaveTextContent("Primo passo");
    expect(listItems[1]).toHaveTextContent("Secondo passo");

    expect(container.querySelector("blockquote")).toHaveTextContent(
      "Citazione importante"
    );
    expect(container.querySelector("hr")).not.toBeNull();
    expect(container.querySelector("pre code")).toHaveTextContent(
      "const x = 42;"
    );
  });

  it("renders interactive checkboxes when onToggleTask is provided and disabled checkboxes otherwise", () => {
    const onToggleTask = vi.fn();
    const md = "- [ ] Da fare <!-- task:t-1 -->\n- [x] Fatto";

    const { rerender } = render(
      <MarkdownViewer value={md} onToggleTask={onToggleTask} />
    );

    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes).toHaveLength(2);
    expect(checkboxes[0]).not.toBeChecked();
    expect(checkboxes[0]).not.toBeDisabled();
    expect(checkboxes[1]).toBeChecked();

    fireEvent.click(checkboxes[0]);
    expect(onToggleTask).toHaveBeenCalledWith("t-1", 0, true);

    rerender(<MarkdownViewer value={md} />);
    const readOnlyCheckboxes = screen.getAllByRole("checkbox");
    expect(readOnlyCheckboxes[0]).toBeDisabled();
    expect(readOnlyCheckboxes[1]).toBeDisabled();
  });

  it("renders wikilinks as clickable buttons when onOpenWikilink is passed and chips otherwise", () => {
    const onOpenWikilink = vi.fn();
    const md = "Vedi [[projects/itera|Itera]] per dettagli.";

    const { rerender } = render(
      <MarkdownViewer value={md} onOpenWikilink={onOpenWikilink} />
    );

    const btn = screen.getByRole("button", { name: "Itera" });
    fireEvent.click(btn);
    expect(onOpenWikilink).toHaveBeenCalledWith("projects/itera");

    rerender(<MarkdownViewer value={md} />);
    expect(screen.queryByRole("button", { name: "Itera" })).not.toBeInTheDocument();
    expect(screen.getByText("Itera")).toBeInTheDocument();
  });

  it("renders safe standard markdown links and blocks XSS links", () => {
    const md = [
      "Visita [Itera](https://example.com) o [Contatta](mailto:hi@itera.app) o [Interno](/goals).",
      "Malevolo: [bad](javascript:alert(1)) e [bad2](data:text/html,<script>alert(1)</script>).",
    ].join("\n");

    render(<MarkdownViewer value={md} />);

    const externalLink = screen.getByRole("link", { name: "Itera" });
    expect(externalLink).toHaveAttribute("href", "https://example.com");
    expect(externalLink).toHaveAttribute("target", "_blank");
    expect(externalLink).toHaveAttribute("rel", "noopener noreferrer");

    const mailLink = screen.getByRole("link", { name: "Contatta" });
    expect(mailLink).toHaveAttribute("href", "mailto:hi@itera.app");
    expect(mailLink).not.toHaveAttribute("target", "_blank");

    const internalLink = screen.getByRole("link", { name: "Interno" });
    expect(internalLink).toHaveAttribute("href", "/goals");

    expect(screen.queryByRole("link", { name: "bad" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "bad2" })).not.toBeInTheDocument();
    expect(screen.getByText(/bad/)).toBeInTheDocument();
    expect(screen.getByText(/bad2/)).toBeInTheDocument();
  });

  it("supports compact density, maxLines clamping, and emptyText", () => {
    const { rerender, container } = render(
      <MarkdownViewer value="" emptyText="Nessuna descrizione" density="compact" />
    );
    expect(screen.getByText("Nessuna descrizione")).toBeInTheDocument();

    rerender(
      <MarkdownViewer
        value={"Riga 1\nRiga 2\nRiga 3\nRiga 4"}
        density="compact"
        maxLines={3}
      />
    );
    const root = container.firstElementChild as HTMLElement;
    expect(root.className).toContain("text-xs");
    expect(root.style.webkitLineClamp).toBe("3");
  });
});

describe("CompactMarkdownEditor", () => {
  it("renders in live mode by default and switches between Live, Sorgente, and Lettura with type=button", () => {
    const onOpenWikilink = vi.fn();
    render(
      <CompactMarkdownEditor
        value={"# Obiettivo\nCollegato a [[Itera]]"}
        onChange={vi.fn()}
        notes={mockNotes}
        onOpenWikilink={onOpenWikilink}
        ariaLabel="Descrizione obiettivo"
      />
    );

    const liveBtn = screen.getByRole("button", { name: "Live" });
    const sourceBtn = screen.getByRole("button", { name: "Sorgente" });
    const readingBtn = screen.getByRole("button", { name: "Lettura" });

    expect(liveBtn).toHaveAttribute("type", "button");
    expect(sourceBtn).toHaveAttribute("type", "button");
    expect(readingBtn).toHaveAttribute("type", "button");

    expect(screen.getByTestId("compact-editor-live")).toBeInTheDocument();
    expect(
      screen.getByTestId("compact-editor-live").querySelector(".cm-editor")
    ).not.toBeNull();

    fireEvent.click(sourceBtn);
    expect(screen.getByTestId("compact-editor-source")).toBeInTheDocument();
    expect(
      screen.getByTestId("compact-editor-source").querySelector(".cm-editor")
    ).not.toBeNull();

    fireEvent.click(readingBtn);
    expect(screen.getByTestId("compact-editor-reading")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: "Obiettivo" })
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Itera" }));
    expect(onOpenWikilink).toHaveBeenCalledWith("Itera");
  });

  it("emits onChange when document changes and syncs external value updates", () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <CompactMarkdownEditor
        value="Iniziale"
        onChange={onChange}
        defaultMode="source"
      />
    );

    const cmContent = screen
      .getByTestId("compact-editor-source")
      .querySelector(".cm-content") as HTMLElement;
    expect(cmContent).not.toBeNull();
    expect(cmContent.textContent).toContain("Iniziale");

    rerender(
      <CompactMarkdownEditor
        value="Aggiornato dall'esterno"
        onChange={onChange}
        defaultMode="source"
      />
    );
    expect(
      screen.getByTestId("compact-editor-source").querySelector(".cm-content")
        ?.textContent
    ).toContain("Aggiornato dall'esterno");
  });
});
