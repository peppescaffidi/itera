import {
  autocompletion,
  type CompletionContext,
  type CompletionResult,
} from "@codemirror/autocomplete";
import { syntaxTree } from "@codemirror/language";
import type { Extension, Range } from "@codemirror/state";
import {
  Decoration,
  type DecorationSet,
  EditorView,
  ViewPlugin,
  type ViewUpdate,
  WidgetType,
} from "@codemirror/view";
import type { WikiNoteSummaryOut } from "@/lib/types";

export const TASK_COMMENT_REGEX = /<!--\s*task:([a-zA-Z0-9-]+)\s*-->/g;
export const SINGLE_TASK_COMMENT_REGEX = /<!--\s*task:([a-zA-Z0-9-]+)\s*-->/;
export const CHECKBOX_LINE_REGEX = /^(\s*[-*]\s+)\[([ xX])\](\s+)/;
export const CALENDAR_LINE_REGEX = /^(\s*[-*]\s+)📅\s*(.*)$/;
export const WIKILINK_REGEX = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g;
export const TAG_REGEX = /(^|[\s(])#([a-zA-ZÀ-ÿ0-9_/-]+)\b/g;

export interface ParsedCalendarLine {
  timeBadge: string | null;
  title: string;
}

export function extractTaskId(line: string): string | null {
  const m = SINGLE_TASK_COMMENT_REGEX.exec(line);
  return m ? m[1] : null;
}

export function stripTaskComment(line: string): string {
  return line.replace(TASK_COMMENT_REGEX, "").replace(/\s+$/, "");
}

export function parseCalendarLine(rawRest: string): ParsedCalendarLine {
  const trimmed = rawRest.trim();

  // Matches e.g. "09:30–10:30 Evento", "09:30-10:30 Evento", "**09:30–10:30** Evento"
  const timeMatch = trimmed.match(
    /^\*{0,2}(\d{1,2}:\d{2}\s*[–-]\s*\d{1,2}:\d{2})\*{0,2}\s+(.*)$/
  );
  if (timeMatch) {
    return {
      timeBadge: timeMatch[1].replace(/\s+/g, ""),
      title: timeMatch[2].trim(),
    };
  }

  // Matches single time e.g. "09:30 Standup"
  const singleTimeMatch = trimmed.match(/^\*{0,2}(\d{1,2}:\d{2})\*{0,2}\s+(.*)$/);
  if (singleTimeMatch) {
    return {
      timeBadge: singleTimeMatch[1],
      title: singleTimeMatch[2].trim(),
    };
  }

  // Matches "Tutto il giorno ..." or "(Tutto il giorno) ..." or "All day ..."
  const allDayMatch = trimmed.match(
    /^(?:\*{0,2}\(?([Tt]utto il giorno|[Aa]ll[- ]day)\)?\*{0,2})\s*[-–:]?\s*(.*)$/
  );
  if (allDayMatch) {
    return {
      timeBadge: "Tutto il giorno",
      title: allDayMatch[2].trim() || trimmed,
    };
  }

  return { timeBadge: null, title: trimmed };
}

export function slugifyNoteName(name: string): string {
  return name
    .trim()
    .toLowerCase()
    .replace(/\.md$/i, "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9/_\-\s]/g, "")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^[-/]+|[-/]+$/g, "");
}

export function stripMdExtension(path: string): string {
  return path.replace(/\.md$/i, "");
}

export function resolveWikilinkTarget(
  target: string,
  notes: WikiNoteSummaryOut[]
): WikiNoteSummaryOut | null {
  const clean = stripMdExtension(target.trim()).toLowerCase();
  if (!clean) return null;

  // 1. Exact path match (without .md)
  const exact = notes.find(
    (n) => stripMdExtension(n.path).toLowerCase() === clean
  );
  if (exact) return exact;

  // 2. Filename stem match
  const byStem = notes.find((n) => {
    const stem = stripMdExtension(n.path.split("/").pop() ?? "").toLowerCase();
    return stem === clean;
  });
  if (byStem) return byStem;

  // 3. Title match
  const byTitle = notes.find((n) => n.title.trim().toLowerCase() === clean);
  return byTitle ?? null;
}

class CheckboxWidget extends WidgetType {
  constructor(
    readonly checked: boolean,
    readonly pos: number,
    readonly taskId: string | null,
    readonly onToggleTask?: (
      taskId: string,
      lineIndex: number,
      nextChecked: boolean
    ) => void
  ) {
    super();
  }

  eq(other: CheckboxWidget) {
    return (
      other.checked === this.checked &&
      other.pos === this.pos &&
      other.taskId === this.taskId
    );
  }

  toDOM(view: EditorView) {
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = this.checked;
    input.className = "cm-wiki-checkbox";
    input.setAttribute(
      "aria-label",
      this.checked ? "Segna come da fare" : "Segna come completata"
    );

    input.addEventListener("mousedown", (e) => {
      e.preventDefault();
      e.stopPropagation();
    });

    input.addEventListener("change", () => {
      const nextChecked = !this.checked;
      // Update doc text immediately for responsive visual feedback
      const line = view.state.doc.lineAt(this.pos);
      const match = CHECKBOX_LINE_REGEX.exec(line.text);
      if (match) {
        const bracketFrom = line.from + match[1].length + 1;
        const bracketTo = bracketFrom + 1;
        view.dispatch({
          changes: {
            from: bracketFrom,
            to: bracketTo,
            insert: nextChecked ? "x" : " ",
          },
        });
      }
      if (this.taskId && this.onToggleTask) {
        this.onToggleTask(this.taskId, line.number - 1, nextChecked);
      }
    });

    return input;
  }

  ignoreEvent() {
    return true;
  }
}

class CalendarBadgeWidget extends WidgetType {
  constructor(readonly timeBadge: string | null) {
    super();
  }

  eq(other: CalendarBadgeWidget) {
    return other.timeBadge === this.timeBadge;
  }

  toDOM() {
    const wrap = document.createElement("span");
    wrap.className = "cm-wiki-calendar-prefix";

    // Inline Lucide Calendar SVG icon
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "14");
    svg.setAttribute("height", "14");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("class", "cm-wiki-calendar-icon");
    svg.innerHTML =
      '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>';
    wrap.appendChild(svg);

    if (this.timeBadge) {
      const badge = document.createElement("span");
      badge.className = "cm-wiki-calendar-time";
      badge.textContent = this.timeBadge;
      wrap.appendChild(badge);
    }

    return wrap;
  }

  ignoreEvent() {
    return false;
  }
}

class WikilinkWidget extends WidgetType {
  constructor(
    readonly target: string,
    readonly label: string,
    readonly onOpenWikilink?: (target: string) => void
  ) {
    super();
  }

  eq(other: WikilinkWidget) {
    return other.target === this.target && other.label === this.label;
  }

  toDOM() {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "cm-wiki-link";
    btn.textContent = this.label;
    btn.title = `Apri [[${this.target}]]`;
    btn.addEventListener("mousedown", (e) => {
      e.preventDefault();
      e.stopPropagation();
    });
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      this.onOpenWikilink?.(this.target);
    });
    return btn;
  }

  ignoreEvent() {
    return true;
  }
}

export interface LivePreviewOptions {
  onOpenWikilink?: (target: string) => void;
  onToggleTask?: (
    taskId: string,
    lineIndex: number,
    nextChecked: boolean
  ) => void;
}

function selectionOverlaps(
  view: EditorView,
  from: number,
  to: number
): boolean {
  for (const r of view.state.selection.ranges) {
    if (r.from <= to && r.to >= from) {
      return true;
    }
  }
  return false;
}

function isLineInsideFencedCode(
  view: EditorView,
  lineFrom: number,
  lineTo: number
): boolean {
  let inside = false;
  syntaxTree(view.state).iterate({
    from: lineFrom,
    to: lineTo,
    enter(node) {
      if (node.name === "FencedCode") {
        inside = true;
        return false;
      }
      return undefined;
    },
  });
  return inside;
}

function buildDecorations(
  view: EditorView,
  options: LivePreviewOptions
): DecorationSet {
  const decorations: Range<Decoration>[] = [];
  const doc = view.state.doc;

  for (const { from: vFrom, to: vTo } of view.visibleRanges) {
    const startLine = doc.lineAt(vFrom).number;
    const endLine = doc.lineAt(vTo).number;

    for (let ln = startLine; ln <= endLine; ln++) {
      const line = doc.line(ln);
      const text = line.text;
      const lineActive = selectionOverlaps(view, line.from, line.to);

      // Fenced code blocks (resolved via Lezer syntax tree so scrolled code blocks stay accurate)
      if (/^\s*```/.test(text) || isLineInsideFencedCode(view, line.from, line.to)) {
        decorations.push(
          Decoration.line({ class: "cm-wiki-codeblock-line" }).range(line.from)
        );
        continue;
      }

      // Headings
      const headingMatch = text.match(/^(#{1,6})\s+/);
      if (headingMatch) {
        const level = headingMatch[1].length;
        decorations.push(
          Decoration.line({ class: `cm-wiki-h${level}` }).range(line.from)
        );
        if (!lineActive) {
          decorations.push(
            Decoration.replace({}).range(
              line.from,
              line.from + headingMatch[0].length
            )
          );
        }
      }

      // Blockquote
      const bqMatch = text.match(/^(\s*>\s?)/);
      if (bqMatch) {
        decorations.push(
          Decoration.line({ class: "cm-wiki-blockquote" }).range(line.from)
        );
        if (!lineActive) {
          decorations.push(
            Decoration.replace({}).range(
              line.from,
              line.from + bqMatch[0].length
            )
          );
        }
      }

      // Horizontal rule
      if (/^\s*([-*_]){3,}\s*$/.test(text) && !lineActive) {
        decorations.push(
          Decoration.line({ class: "cm-wiki-hr" }).range(line.from)
        );
        decorations.push(Decoration.replace({}).range(line.from, line.to));
        continue;
      }

      // Hide <!-- task:<uuid> --> HTML comments completely
      TASK_COMMENT_REGEX.lastIndex = 0;
      let commentMatch: RegExpExecArray | null;
      while ((commentMatch = TASK_COMMENT_REGEX.exec(text)) !== null) {
        const cFrom = line.from + commentMatch.index;
        const cTo = cFrom + commentMatch[0].length;
        // Also eat a single leading space before the comment if present
        const leadingSpace =
          cFrom > line.from && text[commentMatch.index - 1] === " " ? 1 : 0;
        decorations.push(Decoration.replace({}).range(cFrom - leadingSpace, cTo));
      }

      // Interactive checkboxes
      const cbMatch = CHECKBOX_LINE_REGEX.exec(text);
      if (cbMatch) {
        const checked = cbMatch[2].toLowerCase() === "x";
        const taskId = extractTaskId(text);
        const cbFrom = line.from;
        const cbTo = line.from + cbMatch[0].length;
        if (checked) {
          decorations.push(
            Decoration.line({ class: "cm-wiki-task-done" }).range(line.from)
          );
        }
        decorations.push(
          Decoration.replace({
            widget: new CheckboxWidget(
              checked,
              line.from,
              taskId,
              options.onToggleTask
            ),
          }).range(cbFrom, cbTo)
        );
      }

      // Calendar event lines: "- 📅 ..."
      const calMatch = CALENDAR_LINE_REGEX.exec(text);
      if (calMatch) {
        const parsed = parseCalendarLine(calMatch[2]);
        const prefixLen = calMatch[1].length + "📅".length;
        const rawRest = calMatch[2];
        const titleIndexInRest =
          parsed.timeBadge && parsed.title !== rawRest.trim()
            ? rawRest.lastIndexOf(parsed.title)
            : 0;
        const replaceEnd =
          line.from +
          prefixLen +
          (titleIndexInRest >= 0
            ? rawRest.length - rawRest.trimStart().length + titleIndexInRest
            : 0);
        decorations.push(
          Decoration.line({ class: "cm-wiki-calendar-line" }).range(line.from)
        );
        if (!lineActive) {
          decorations.push(
            Decoration.replace({
              widget: new CalendarBadgeWidget(parsed.timeBadge),
            }).range(line.from, Math.min(replaceEnd, line.to))
          );
        }
      }

      // Wikilinks [[Target]] / [[Target|Alias]]
      WIKILINK_REGEX.lastIndex = 0;
      let wlMatch: RegExpExecArray | null;
      while ((wlMatch = WIKILINK_REGEX.exec(text)) !== null) {
        const wFrom = line.from + wlMatch.index;
        const wTo = wFrom + wlMatch[0].length;
        if (!selectionOverlaps(view, wFrom, wTo)) {
          const target = wlMatch[1].trim();
          const label = (wlMatch[2] ?? wlMatch[1]).trim();
          decorations.push(
            Decoration.replace({
              widget: new WikilinkWidget(
                target,
                label,
                options.onOpenWikilink
              ),
            }).range(wFrom, wTo)
          );
        }
      }

      // Tags #tag (skip headings)
      if (!headingMatch) {
        TAG_REGEX.lastIndex = 0;
        let tagMatch: RegExpExecArray | null;
        while ((tagMatch = TAG_REGEX.exec(text)) !== null) {
          const leading = tagMatch[1].length;
          const tFrom = line.from + tagMatch.index + leading;
          const tTo = tFrom + 1 + tagMatch[2].length;
          decorations.push(
            Decoration.mark({ class: "cm-wiki-tag" }).range(tFrom, tTo)
          );
        }
      }
    }

    // Inline Markdown markers via syntaxTree (bold, italic, strikethrough, inline code)
    syntaxTree(view.state).iterate({
      from: vFrom,
      to: vTo,
      enter(node) {
        if (
          node.name === "StrongEmphasis" ||
          node.name === "Emphasis" ||
          node.name === "Strikethrough" ||
          node.name === "InlineCode"
        ) {
          const active = selectionOverlaps(view, node.from, node.to);
          const className =
            node.name === "StrongEmphasis"
              ? "cm-wiki-bold"
              : node.name === "Emphasis"
                ? "cm-wiki-italic"
                : node.name === "Strikethrough"
                  ? "cm-wiki-strike"
                  : "cm-wiki-inline-code";

          decorations.push(
            Decoration.mark({ class: className }).range(node.from, node.to)
          );

          if (!active) {
            const markerLen =
              node.name === "StrongEmphasis" || node.name === "Strikethrough"
                ? 2
                : 1;
            if (node.to - node.from > markerLen * 2) {
              decorations.push(
                Decoration.replace({}).range(node.from, node.from + markerLen)
              );
              decorations.push(
                Decoration.replace({}).range(node.to - markerLen, node.to)
              );
            }
          }
        }
      },
    });
  }

  // Decorations must be sorted by (from, startSide, to)
  return Decoration.set(decorations, true);
}

export function obsidianLivePreviewExtension(
  options: LivePreviewOptions
): Extension {
  return ViewPlugin.fromClass(
    class {
      decorations: DecorationSet;
      constructor(view: EditorView) {
        this.decorations = buildDecorations(view, options);
      }
      update(update: ViewUpdate) {
        if (
          update.docChanged ||
          update.selectionSet ||
          update.viewportChanged
        ) {
          this.decorations = buildDecorations(update.view, options);
        }
      }
    },
    {
      decorations: (v) => v.decorations,
    }
  );
}

export function wikilinkCompletionSource(
  getNotes: () => WikiNoteSummaryOut[]
): Extension {
  return autocompletion({
    override: [
      (context: CompletionContext): CompletionResult | null => {
        const match = context.matchBefore(/\[\[[^\]]*$/);
        if (!match) return null;
        const query = match.text.slice(2).toLowerCase();
        const notes = getNotes();
        const options = notes
          .filter((n) => {
            if (!query) return true;
            return (
              n.title.toLowerCase().includes(query) ||
              n.path.toLowerCase().includes(query)
            );
          })
          .slice(0, 25)
          .map((n) => {
            const stem = stripMdExtension(n.path);
            return {
              label: n.title || stem,
              detail: stem,
              apply: `[[${stem}]]`,
              type: "text",
            };
          });

        return {
          from: match.from,
          options,
          validFor: /^[^[\]]*$/,
        };
      },
    ],
  });
}

export const wikiEditorTheme = EditorView.theme({
  "&": {
    height: "100%",
    fontSize: "15px",
    fontFamily:
      'ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    color: "#18181b",
    backgroundColor: "#ffffff",
  },
  ".cm-scroller": {
    overflow: "auto",
    lineHeight: "1.65",
    padding: "24px 32px 64px 32px",
  },
  ".cm-content": {
    maxWidth: "760px",
    margin: "0 auto",
    caretColor: "#18181b",
  },
  ".cm-line": {
    padding: "1px 0",
  },
  ".cm-focused": {
    outline: "none",
  },
  ".cm-wiki-h1": {
    fontSize: "1.875rem",
    fontWeight: "700",
    lineHeight: "1.25",
    paddingTop: "12px",
    paddingBottom: "6px",
    letterSpacing: "-0.02em",
    color: "#09090b",
  },
  ".cm-wiki-h2": {
    fontSize: "1.45rem",
    fontWeight: "650",
    lineHeight: "1.3",
    paddingTop: "10px",
    paddingBottom: "4px",
    letterSpacing: "-0.015em",
    color: "#18181b",
  },
  ".cm-wiki-h3": {
    fontSize: "1.175rem",
    fontWeight: "600",
    lineHeight: "1.35",
    paddingTop: "8px",
    paddingBottom: "2px",
    color: "#27272a",
  },
  ".cm-wiki-h4, .cm-wiki-h5, .cm-wiki-h6": {
    fontSize: "1rem",
    fontWeight: "600",
    color: "#3f3f46",
  },
  ".cm-wiki-bold": {
    fontWeight: "650",
  },
  ".cm-wiki-italic": {
    fontStyle: "italic",
  },
  ".cm-wiki-strike": {
    textDecoration: "line-through",
    color: "#71717a",
  },
  ".cm-wiki-inline-code": {
    fontFamily:
      'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace',
    fontSize: "0.875em",
    backgroundColor: "#f4f4f5",
    color: "#0f172a",
    borderRadius: "4px",
    padding: "1px 5px",
  },
  ".cm-wiki-blockquote": {
    borderLeft: "3px solid #cbd5e1",
    paddingLeft: "14px",
    color: "#52525b",
    fontStyle: "italic",
  },
  ".cm-wiki-hr": {
    borderBottom: "1px solid #e4e4e7",
    margin: "12px 0",
    height: "1px",
  },
  ".cm-wiki-codeblock-line": {
    fontFamily:
      'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace',
    fontSize: "0.875em",
    backgroundColor: "#f4f4f5",
    paddingLeft: "12px",
    paddingRight: "12px",
  },
  ".cm-wiki-checkbox": {
    width: "15px",
    height: "15px",
    marginRight: "8px",
    verticalAlign: "-2px",
    accentColor: "#0284c7",
    cursor: "pointer",
  },
  ".cm-wiki-task-done": {
    color: "#71717a",
    textDecoration: "line-through",
  },
  ".cm-wiki-calendar-line": {
    display: "flex",
    alignItems: "center",
    backgroundColor: "#f0f9ff",
    borderRadius: "6px",
    padding: "3px 8px",
    margin: "2px 0",
    color: "#0c4a6e",
  },
  ".cm-wiki-calendar-prefix": {
    display: "inline-flex",
    alignItems: "center",
    gap: "6px",
    marginRight: "6px",
    verticalAlign: "-2px",
  },
  ".cm-wiki-calendar-icon": {
    color: "#0284c7",
    flexShrink: "0",
  },
  ".cm-wiki-calendar-time": {
    fontSize: "12px",
    fontWeight: "600",
    color: "#0369a1",
    backgroundColor: "#e0f2fe",
    borderRadius: "4px",
    padding: "1px 6px",
    fontVariantNumeric: "tabular-nums",
  },
  ".cm-wiki-link": {
    display: "inline",
    color: "#0284c7",
    backgroundColor: "#f0f9ff",
    borderRadius: "4px",
    padding: "0 4px",
    cursor: "pointer",
    fontWeight: "500",
    textDecoration: "none",
    border: "none",
    font: "inherit",
  },
  ".cm-wiki-link:hover": {
    backgroundColor: "#e0f2fe",
    textDecoration: "underline",
  },
  ".cm-wiki-tag": {
    fontSize: "0.875em",
    color: "#4f46e5",
    backgroundColor: "#eef2ff",
    borderRadius: "9999px",
    padding: "1px 7px",
    fontWeight: "500",
  },
});
