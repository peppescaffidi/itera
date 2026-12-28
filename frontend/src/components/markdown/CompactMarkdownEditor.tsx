"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { Annotation, EditorState } from "@codemirror/state";
import {
  EditorView,
  keymap,
  placeholder as cmPlaceholder,
} from "@codemirror/view";
import type { WikiNoteSummaryOut } from "@/lib/types";
import {
  obsidianLivePreviewExtension,
  wikilinkCompletionSource,
} from "@/components/wiki/obsidianLivePreview";
import { MarkdownViewer } from "./MarkdownViewer";

export type CompactEditorMode = "live" | "source" | "reading";

export interface CompactMarkdownEditorProps {
  id?: string;
  value: string;
  onChange: (nextValue: string) => void;
  placeholder?: string;
  minHeight?: number;
  maxHeight?: number;
  defaultMode?: CompactEditorMode;
  notes?: WikiNoteSummaryOut[];
  onOpenWikilink?: (target: string) => void;
  className?: string;
  ariaLabel?: string;
}

const externalSyncAnnotation = Annotation.define<boolean>();

function createCompactEditorTheme(minHeight: number, maxHeight: number) {
  return EditorView.theme({
    "&": {
      fontSize: "13px",
      fontFamily:
        'ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
      color: "#18181b",
      backgroundColor: "#ffffff",
    },
    ".cm-scroller": {
      minHeight: `${minHeight}px`,
      maxHeight: `${maxHeight}px`,
      overflow: "auto",
      lineHeight: "1.55",
      padding: "10px 12px",
    },
    ".cm-content": {
      caretColor: "#18181b",
    },
    ".cm-line": {
      padding: "1px 0",
    },
    ".cm-focused": {
      outline: "none",
    },
    ".cm-wiki-h1": {
      fontSize: "1.2rem",
      fontWeight: "700",
      lineHeight: "1.3",
      paddingTop: "4px",
      paddingBottom: "2px",
      color: "#09090b",
    },
    ".cm-wiki-h2": {
      fontSize: "1.05rem",
      fontWeight: "650",
      lineHeight: "1.35",
      paddingTop: "4px",
      paddingBottom: "2px",
      color: "#18181b",
    },
    ".cm-wiki-h3, .cm-wiki-h4, .cm-wiki-h5, .cm-wiki-h6": {
      fontSize: "0.925rem",
      fontWeight: "600",
      color: "#27272a",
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
      padding: "1px 4px",
    },
    ".cm-wiki-blockquote": {
      borderLeft: "2px solid #cbd5e1",
      paddingLeft: "10px",
      color: "#52525b",
      fontStyle: "italic",
    },
    ".cm-wiki-hr": {
      borderBottom: "1px solid #e4e4e7",
      margin: "6px 0",
      height: "1px",
    },
    ".cm-wiki-codeblock-line": {
      fontFamily:
        'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace',
      fontSize: "0.875em",
      backgroundColor: "#f4f4f5",
      paddingLeft: "8px",
      paddingRight: "8px",
    },
    ".cm-wiki-checkbox": {
      width: "14px",
      height: "14px",
      marginRight: "6px",
      verticalAlign: "-2px",
      accentColor: "#0284c7",
      cursor: "pointer",
    },
    ".cm-wiki-task-done": {
      color: "#71717a",
      textDecoration: "line-through",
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
      padding: "1px 6px",
      fontWeight: "500",
    },
  });
}

const MODE_OPTIONS: Array<{ value: CompactEditorMode; label: string }> = [
  { value: "live", label: "Live" },
  { value: "source", label: "Sorgente" },
  { value: "reading", label: "Lettura" },
];

export function CompactMarkdownEditor({
  id,
  value,
  onChange,
  placeholder = "Scrivi in Markdown... Usa [[ per collegare note",
  minHeight = 100,
  maxHeight = 240,
  defaultMode = "live",
  notes = [],
  onOpenWikilink,
  className = "",
  ariaLabel,
}: CompactMarkdownEditorProps) {
  const [mode, setMode] = useState<CompactEditorMode>(defaultMode);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const viewRef = useRef<EditorView | null>(null);

  const onChangeRef = useRef(onChange);
  const onOpenWikilinkRef = useRef(onOpenWikilink);
  const notesRef = useRef(notes);

  onChangeRef.current = onChange;
  onOpenWikilinkRef.current = onOpenWikilink;
  notesRef.current = notes;

  const theme = useMemo(
    () => createCompactEditorTheme(minHeight, maxHeight),
    [minHeight, maxHeight]
  );

  useEffect(() => {
    if (mode === "reading" || !containerRef.current) return;

    const extensions = [
      history(),
      EditorView.lineWrapping,
      markdown({ base: markdownLanguage }),
      wikilinkCompletionSource(() => notesRef.current),
      keymap.of([...defaultKeymap, ...historyKeymap]),
      cmPlaceholder(placeholder),
      theme,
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

    if (ariaLabel) {
      extensions.push(
        EditorView.contentAttributes.of({ "aria-label": ariaLabel })
      );
    }

    if (mode === "live") {
      extensions.push(
        obsidianLivePreviewExtension({
          onOpenWikilink: (target) => onOpenWikilinkRef.current?.(target),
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
    // Recreate editor when switching mode, theme, placeholder, or ariaLabel
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, theme, placeholder, ariaLabel]);

  // Sync external value updates without resetting cursor when unchanged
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

  return (
    <div
      id={id}
      className={`overflow-hidden rounded-lg border border-zinc-200 bg-white focus-within:border-zinc-400 ${className}`.trim()}
    >
      <div className="flex items-center justify-between border-b border-zinc-100 bg-zinc-50/70 px-2.5 py-1">
        <span className="text-[11px] text-zinc-400">
          Markdown · <code className="text-zinc-500">[[note]]</code>
        </span>
        <div
          className="inline-flex rounded-md border border-zinc-200 bg-white p-0.5"
          role="group"
          aria-label="Modalità editor"
        >
          {MODE_OPTIONS.map((opt) => {
            const active = mode === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => setMode(opt.value)}
                aria-pressed={active}
                className={`rounded px-2 py-0.5 text-[11px] font-medium transition-colors ${
                  active
                    ? "bg-zinc-900 text-white"
                    : "text-zinc-600 hover:text-zinc-900"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {mode === "reading" ? (
        <div
          data-testid="compact-editor-reading"
          className="overflow-y-auto px-3 py-2.5"
          style={{ minHeight: `${minHeight}px`, maxHeight: `${maxHeight}px` }}
        >
          <MarkdownViewer
            value={value}
            density="compact"
            emptyText={placeholder || "Nessun contenuto"}
            onOpenWikilink={onOpenWikilink}
          />
        </div>
      ) : (
        <div
          ref={containerRef}
          data-testid={
            mode === "live" ? "compact-editor-live" : "compact-editor-source"
          }
          className="w-full"
        />
      )}
    </div>
  );
}
