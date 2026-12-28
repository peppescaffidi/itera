"use client";

import React, { useEffect, useRef } from "react";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { searchKeymap } from "@codemirror/search";
import { Annotation, EditorState } from "@codemirror/state";
import { EditorView, keymap, placeholder } from "@codemirror/view";
import type { WikiNoteSummaryOut } from "@/lib/types";
import { MarkdownViewer } from "@/components/markdown/MarkdownViewer";
import {
  obsidianLivePreviewExtension,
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
      <div
        data-testid="wiki-reading-view"
        className="h-full overflow-y-auto bg-white px-8 py-6"
      >
        <div className="mx-auto max-w-[760px] pb-16">
          <MarkdownViewer
            value={value}
            density="default"
            onOpenWikilink={onOpenWikilink}
            onToggleTask={onToggleTask}
          />
        </div>
      </div>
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
