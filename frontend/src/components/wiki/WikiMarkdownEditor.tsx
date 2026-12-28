"use client";

import React, { useEffect, useMemo, useRef } from "react";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { searchKeymap } from "@codemirror/search";
import { Annotation, EditorState } from "@codemirror/state";
import { EditorView, keymap, placeholder } from "@codemirror/view";
import { Calendar } from "lucide-react";
import type { WikiNoteSummaryOut } from "@/lib/types";
import {
  CALENDAR_LINE_REGEX,
  CHECKBOX_LINE_REGEX,
  extractTaskId,
  obsidianLivePreviewExtension,
  parseCalendarLine,
  stripTaskComment,
  wikiEditorTheme,
  wikilinkCompletionSource,
} from "./obsidianLivePreview";

export type WikiEditorMode = "live" | "source" | "reading";

const externalSyncAnnotation = Annotation.define<boolean>();

interface WikiMarkdownEditorProps {
  notePath: string;
  value: string;
  mode: WikiEditorMode;
  notes: WikiNoteSummaryOut[];
  onChange: (nextValue: string) => void;
  onSaveNow: () => void;
  onOpenWikilink: (target: string) => void;
  onToggleTask: (taskId: string | null, lineIndex: number, nextChecked: boolean) => void;
}

function renderInlineMarkdown(
  text: string,
  onOpenWikilink: (target: string) => void
): React.ReactNode[] {
  const cleaned = stripTaskComment(text);
  const pattern =
    /(\[\[([^\]|]+)(?:\|([^\]]+))?\]\]|\*\*([^*]+)\*\*|\*([^*]+)\*|~~([^~]+)~~|`([^`]+)`|(^|[\s(])#([a-zA-ZÀ-ÿ0-9_/-]+)\b)/g;

  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = pattern.exec(cleaned)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(cleaned.slice(lastIndex, match.index));
    }

    if (match[2] !== undefined) {
      // [[target]] or [[target|alias]]
      const target = match[2].trim();
      const label = (match[3] ?? match[2]).trim();
      nodes.push(
        <button
          key={`wl-${key++}`}
          type="button"
          onClick={() => onOpenWikilink(target)}
          className="inline rounded bg-sky-50 px-1 py-0.5 font-medium text-sky-700 hover:bg-sky-100 hover:underline"
        >
          {label}
        </button>
      );
    } else if (match[4] !== undefined) {
      nodes.push(
        <strong key={`b-${key++}`} className="font-semibold text-zinc-900">
          {match[4]}
        </strong>
      );
    } else if (match[5] !== undefined) {
      nodes.push(
        <em key={`i-${key++}`} className="italic">
          {match[5]}
        </em>
      );
    } else if (match[6] !== undefined) {
      nodes.push(
        <del key={`s-${key++}`} className="text-zinc-400 line-through">
          {match[6]}
        </del>
      );
    } else if (match[7] !== undefined) {
      nodes.push(
        <code
          key={`c-${key++}`}
          className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[0.875em] text-zinc-800"
        >
          {match[7]}
        </code>
      );
    } else if (match[9] !== undefined) {
      const lead = match[8] ?? "";
      if (lead) nodes.push(lead);
      nodes.push(
        <span
          key={`t-${key++}`}
          className="rounded-full bg-indigo-50 px-2 py-0.5 text-[0.85em] font-medium text-indigo-700"
        >
          #{match[9]}
        </span>
      );
    }

    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < cleaned.length) {
    nodes.push(cleaned.slice(lastIndex));
  }

  return nodes;
}

function WikiReadingView({
  value,
  onOpenWikilink,
  onToggleTask,
}: {
  value: string;
  onOpenWikilink: (target: string) => void;
  onToggleTask: (taskId: string | null, lineIndex: number, nextChecked: boolean) => void;
}) {
  const blocks = useMemo(() => {
    const lines = value.split(/\r?\n/);
    const rendered: React.ReactNode[] = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];

      // Fenced code block
      if (/^\s*```/.test(line)) {
        const lang = line.trim().slice(3).trim();
        const codeLines: string[] = [];
        i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) {
          codeLines.push(lines[i]);
          i++;
        }
        i++; // skip closing fence
        rendered.push(
          <pre
            key={`code-${i}`}
            className="my-3 overflow-x-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-[13px] text-zinc-800"
            data-lang={lang || undefined}
          >
            <code>{codeLines.join("\n")}</code>
          </pre>
        );
        continue;
      }

      // Heading
      const headingMatch = line.match(/^(#{1,6})\s+(.*)$/);
      if (headingMatch) {
        const level = headingMatch[1].length;
        const content = renderInlineMarkdown(headingMatch[2], onOpenWikilink);
        const cls =
          level === 1
            ? "mt-6 mb-2 text-3xl font-bold tracking-tight text-zinc-950"
            : level === 2
              ? "mt-5 mb-2 text-2xl font-semibold tracking-tight text-zinc-900"
              : level === 3
                ? "mt-4 mb-1.5 text-lg font-semibold text-zinc-900"
                : "mt-3 mb-1 text-base font-semibold text-zinc-800";
        rendered.push(
          <div key={`h-${i}`} role="heading" aria-level={level} className={cls}>
            {content}
          </div>
        );
        i++;
        continue;
      }

      // Horizontal rule
      if (/^\s*([-*_]){3,}\s*$/.test(line)) {
        rendered.push(<hr key={`hr-${i}`} className="my-4 border-zinc-200" />);
        i++;
        continue;
      }

      // Blockquote
      const bqMatch = line.match(/^\s*>\s?(.*)$/);
      if (bqMatch) {
        rendered.push(
          <blockquote
            key={`bq-${i}`}
            className="my-2 border-l-3 border-zinc-300 pl-4 italic text-zinc-600"
          >
            {renderInlineMarkdown(bqMatch[1], onOpenWikilink)}
          </blockquote>
        );
        i++;
        continue;
      }

      // Calendar event line: "- 📅 ..."
      const calMatch = CALENDAR_LINE_REGEX.exec(line);
      if (calMatch) {
        const parsed = parseCalendarLine(calMatch[2]);
        rendered.push(
          <div
            key={`cal-${i}`}
            className="my-1.5 flex items-center gap-2 rounded-lg bg-sky-50 px-3 py-1.5 text-sm text-sky-950"
          >
            <Calendar className="h-4 w-4 shrink-0 text-sky-600" aria-hidden="true" />
            {parsed.timeBadge && (
              <span className="shrink-0 rounded bg-sky-100 px-1.5 py-0.5 text-xs font-semibold tabular-nums text-sky-800">
                {parsed.timeBadge}
              </span>
            )}
            <span className="min-w-0 truncate">
              {renderInlineMarkdown(parsed.title, onOpenWikilink)}
            </span>
          </div>
        );
        i++;
        continue;
      }

      // Task checkbox line: "- [ ] ..." or "- [x] ..."
      const cbMatch = CHECKBOX_LINE_REGEX.exec(line);
      if (cbMatch) {
        const lineIdx = i;
        const checked = cbMatch[2].toLowerCase() === "x";
        const taskId = extractTaskId(line);
        const rest = stripTaskComment(line.slice(cbMatch[0].length));
        rendered.push(
          <label
            key={`task-${i}`}
            className="my-1 flex cursor-pointer items-start gap-2.5 text-[15px] leading-relaxed"
          >
            <input
              type="checkbox"
              checked={checked}
              onChange={() => onToggleTask(taskId, lineIdx, !checked)}
              className="mt-1 h-4 w-4 rounded border-zinc-300 text-sky-600 accent-sky-600"
            />
            <span className={checked ? "text-zinc-400 line-through" : "text-zinc-800"}>
              {renderInlineMarkdown(rest, onOpenWikilink)}
            </span>
          </label>
        );
        i++;
        continue;
      }

      // Bullet list item
      const liMatch = line.match(/^(\s*)[-*]\s+(.*)$/);
      if (liMatch) {
        rendered.push(
          <div
            key={`li-${i}`}
            className="my-0.5 flex items-start gap-2 text-[15px] leading-relaxed text-zinc-800"
            style={{ paddingLeft: `${Math.min(liMatch[1].length * 8, 48)}px` }}
          >
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-zinc-400" />
            <span>{renderInlineMarkdown(liMatch[2], onOpenWikilink)}</span>
          </div>
        );
        i++;
        continue;
      }

      // Blank line
      if (!line.trim()) {
        rendered.push(<div key={`sp-${i}`} className="h-2.5" />);
        i++;
        continue;
      }

      // Paragraph
      rendered.push(
        <p key={`p-${i}`} className="my-1 text-[15px] leading-relaxed text-zinc-800">
          {renderInlineMarkdown(line, onOpenWikilink)}
        </p>
      );
      i++;
    }

    return rendered;
  }, [value, onOpenWikilink, onToggleTask]);

  return (
    <div
      data-testid="wiki-reading-view"
      className="h-full overflow-y-auto bg-white px-8 py-6"
    >
      <div className="mx-auto max-w-[760px] pb-16">{blocks}</div>
    </div>
  );
}

export function WikiMarkdownEditor({
  notePath,
  value,
  mode,
  notes,
  onChange,
  onSaveNow,
  onOpenWikilink,
  onToggleTask,
}: WikiMarkdownEditorProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewRef = useRef<EditorView | null>(null);

  const onChangeRef = useRef(onChange);
  const onSaveNowRef = useRef(onSaveNow);
  const onOpenWikilinkRef = useRef(onOpenWikilink);
  const onToggleTaskRef = useRef(onToggleTask);
  const notesRef = useRef(notes);

  onChangeRef.current = onChange;
  onSaveNowRef.current = onSaveNow;
  onOpenWikilinkRef.current = onOpenWikilink;
  onToggleTaskRef.current = onToggleTask;
  notesRef.current = notes;

  useEffect(() => {
    if (mode === "reading" || !containerRef.current) return;

    const extensions = [
      history(),
      EditorView.lineWrapping,
      markdown({ base: markdownLanguage }),
      wikilinkCompletionSource(() => notesRef.current),
      keymap.of([
        {
          key: "Mod-s",
          run: () => {
            onSaveNowRef.current();
            return true;
          },
        },
        ...defaultKeymap,
        ...historyKeymap,
        ...searchKeymap,
      ]),
      placeholder("Inizia a scrivere in Markdown... Usa [[ per collegare note"),
      wikiEditorTheme,
      EditorView.updateListener.of((update) => {
        if (
          update.docChanged &&
          !update.transactions.every((tr) =>
            tr.annotation(externalSyncAnnotation)
          )
        ) {
          onChangeRef.current(update.state.doc.toString());
        }
      }),
    ];

    if (mode === "live") {
      extensions.push(
        obsidianLivePreviewExtension({
          onOpenWikilink: (target) => onOpenWikilinkRef.current(target),
          onToggleTask: (taskId, lineIndex, nextChecked) => {
            onToggleTaskRef.current(taskId, lineIndex, nextChecked);
          },
        })
      );
    }

    const state = EditorState.create({
      doc: value,
      extensions,
    });

    const view = new EditorView({
      state,
      parent: containerRef.current,
    });
    viewRef.current = view;

    return () => {
      view.destroy();
      viewRef.current = null;
    };
    // Recreate editor when switching note or view mode
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notePath, mode]);

  // Sync external value updates (e.g., reload from server or checkbox toggle)
  useEffect(() => {
    const view = viewRef.current;
    if (!view || mode === "reading") return;
    const current = view.state.doc.toString();
    if (value !== current) {
      view.dispatch({
        changes: { from: 0, to: current.length, insert: value },
        annotations: externalSyncAnnotation.of(true),
      });
    }
  }, [value, mode]);

  if (mode === "reading") {
    return (
      <WikiReadingView
        value={value}
        onOpenWikilink={onOpenWikilink}
        onToggleTask={onToggleTask}
      />
    );
  }

  return (
    <div
      ref={containerRef}
      data-testid={mode === "live" ? "wiki-editor-live" : "wiki-editor-source"}
      className="h-full w-full overflow-hidden bg-white"
    />
  );
}
