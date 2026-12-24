"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpen,
  CalendarDays,
  Check,
  Code2,
  Eye,
  Loader2,
  PanelLeft,
  PanelRight,
  Save,
  Sparkles,
  X,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import {
  queryKeys,
  useCreateWikiFolder,
  useCreateWikiNote,
  useDeleteWikiFolder,
  useDeleteWikiNote,
  useMoveWikiFolder,
  useMoveWikiNote,
  useSaveWikiNote,
  useWikiDailyToday,
  useWikiNote,
  useWikiTree,
} from "@/lib/hooks";
import type { WikiNoteSummaryOut, WikiTreeNodeOut } from "@/lib/types";
import { WikiFileTree } from "./WikiFileTree";
import { WikiInspectorPanel } from "./WikiInspectorPanel";
import {
  type WikiEditorMode,
  WikiMarkdownEditor,
} from "./WikiMarkdownEditor";
import {
  resolveWikilinkTarget,
  slugifyNoteName,
} from "./obsidianLivePreview";

type SaveStatus = "saved" | "dirty" | "saving" | "conflict" | "error";

const AUTOSAVE_DELAY_MS = 800;
const EMPTY_NOTES: WikiNoteSummaryOut[] = [];
const EMPTY_TREE: WikiTreeNodeOut[] = [];

export function WikiWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const qc = useQueryClient();

  const urlPath = searchParams.get("path");
  const urlDaily = searchParams.get("daily");

  const [selectedPath, setSelectedPath] = useState<string | null>(urlPath);
  const [editorMode, setEditorMode] = useState<WikiEditorMode>("live");
  const [leftOpen, setLeftOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);
  const [mobileLeftOpen, setMobileLeftOpen] = useState(false);
  const [mobileRightOpen, setMobileRightOpen] = useState(false);

  const [draftContent, setDraftContent] = useState("");
  const [loadedEtag, setLoadedEtag] = useState<string | null>(null);
  const [saveStatus, setSaveStatus] = useState<SaveStatus>("saved");

  const autosaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const latestDraftRef = useRef("");
  const latestPathRef = useRef<string | null>(null);
  const latestEtagRef = useRef<string | null>(null);
  const dailyInitializedRef = useRef(false);

  latestDraftRef.current = draftContent;
  latestPathRef.current = selectedPath;
  latestEtagRef.current = loadedEtag;

  const { data: treeData, isLoading: treeLoading } = useWikiTree();
  const {
    data: noteData,
    isLoading: noteLoading,
    refetch: refetchNote,
  } = useWikiNote(selectedPath);

  const dailyToday = useWikiDailyToday();
  const createNote = useCreateWikiNote();
  const saveNote = useSaveWikiNote();
  const moveNote = useMoveWikiNote();
  const deleteNote = useDeleteWikiNote();
  const createFolder = useCreateWikiFolder();
  const moveFolder = useMoveWikiFolder();
  const deleteFolder = useDeleteWikiFolder();

  const notes = treeData?.notes ?? EMPTY_NOTES;
  const tree = treeData?.tree ?? EMPTY_TREE;
  const todayDailyPath = treeData?.today_daily_path ?? "";

  const selectPath = useCallback(
    (path: string, replace = true) => {
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current);
        autosaveTimerRef.current = null;
      }
      setSelectedPath(path);
      setMobileLeftOpen(false);
      const targetUrl = `/wiki?path=${encodeURIComponent(path)}`;
      if (replace) {
        router.replace(targetUrl);
      } else {
        router.push(targetUrl);
      }
    },
    [router]
  );

  // Sync URL ?path= changes into state
  useEffect(() => {
    if (urlPath && urlPath !== selectedPath) {
      setSelectedPath(urlPath);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlPath]);

  // Open today's daily note by default when ?daily=today or no ?path specified
  useEffect(() => {
    if (urlPath) return;
    if (urlDaily === "today" || !selectedPath) {
      if (todayDailyPath && !urlDaily) {
        selectPath(todayDailyPath, true);
        return;
      }
      if (!dailyInitializedRef.current) {
        dailyInitializedRef.current = true;
        dailyToday
          .mutateAsync()
          .then((note) => {
            selectPath(note.path, true);
          })
          .catch(() => {
            if (todayDailyPath) {
              selectPath(todayDailyPath, true);
            }
          });
      }
    }
  }, [urlPath, urlDaily, selectedPath, todayDailyPath, dailyToday, selectPath]);

  // Load note content when noteData changes for the currently selected path
  useEffect(() => {
    if (!noteData || noteData.path !== selectedPath) return;
    setDraftContent(noteData.content);
    setLoadedEtag(noteData.etag);
    setSaveStatus("saved");
  }, [noteData, selectedPath]);

  // Clear pending timer on unmount
  useEffect(() => {
    return () => {
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current);
      }
    };
  }, []);

  const performSave = useCallback(
    async (
      contentOverride?: string,
      opts?: { forceOverwrite?: boolean }
    ) => {
      const path = latestPathRef.current;
      if (!path) return;
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current);
        autosaveTimerRef.current = null;
      }
      const content = contentOverride ?? latestDraftRef.current;
      setSaveStatus("saving");
      try {
        const updated = await saveNote.mutateAsync({
          path,
          content,
          expected_etag: opts?.forceOverwrite ? null : latestEtagRef.current,
        });
        setLoadedEtag(updated.etag);
        setSaveStatus("saved");
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          setSaveStatus("conflict");
        } else {
          setSaveStatus("error");
        }
      }
    },
    [saveNote]
  );

  const handleEditorChange = useCallback(
    (nextValue: string) => {
      setDraftContent(nextValue);
      setSaveStatus((prev) => (prev === "conflict" ? "conflict" : "dirty"));
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current);
      }
      autosaveTimerRef.current = setTimeout(() => {
        performSave(nextValue);
      }, AUTOSAVE_DELAY_MS);
    },
    [performSave]
  );

  const handleReloadServerVersion = async () => {
    const res = await refetchNote();
    if (res.data) {
      setDraftContent(res.data.content);
      setLoadedEtag(res.data.etag);
      setSaveStatus("saved");
    }
  };

  const handleOpenTodayDaily = async () => {
    try {
      const note = await dailyToday.mutateAsync();
      selectPath(note.path, true);
    } catch {
      if (todayDailyPath) {
        selectPath(todayDailyPath, true);
      }
    }
  };

  const handleOpenWikilink = useCallback(
    async (target: string) => {
      const resolved = resolveWikilinkTarget(target, notes);
      if (resolved) {
        selectPath(resolved.path, true);
        return;
      }
      // Missing note: auto-create <slug>.md with H1 heading and open it
      const slug = slugifyNoteName(target) || "nuova-nota";
      const newPath = `${slug}.md`;
      try {
        const created = await createNote.mutateAsync({
          path: newPath,
          content: `# ${target.trim()}\n\n`,
        });
        selectPath(created.path, true);
      } catch {
        // Fallback: try opening the path in case it was just created
        selectPath(newPath, true);
      }
    },
    [notes, selectPath, createNote]
  );

  const handleToggleTask = useCallback(
    async (
      taskId: string | null,
      lineIndex: number,
      nextChecked: boolean
    ) => {
      // Cancel any pending debounced autosave so it cannot race with this toggle
      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current);
        autosaveTimerRef.current = null;
      }

      const lines = latestDraftRef.current.split(/\r?\n/);
      if (lines[lineIndex] !== undefined) {
        lines[lineIndex] = lines[lineIndex].replace(
          /^(\s*[-*]\s+)\[[ xX]\]/,
          `$1[${nextChecked ? "x" : " "}]`
        );
      }
      const nextContent = lines.join("\n");
      latestDraftRef.current = nextContent;
      setDraftContent(nextContent);

      if (taskId) {
        try {
          if (noteData?.is_today_daily) {
            // Today's Daily Note save atomically toggles the task in DB, logs
            // source="wiki" in ### Log attività, and preserves ### Note personali.
            await performSave(nextContent, { forceOverwrite: true });
          } else {
            if (nextChecked) {
              await api.completeTask(taskId);
            } else {
              await api.updateTask(taskId, { status: "active" });
            }
            await performSave(nextContent, { forceOverwrite: true });
          }
          qc.invalidateQueries({ queryKey: ["tasks"] });
          qc.invalidateQueries({ queryKey: queryKeys.taskCounts });
          qc.invalidateQueries({ queryKey: ["habitsToday"] });
          if (latestPathRef.current) {
            qc.invalidateQueries({
              queryKey: queryKeys.wikiNote(latestPathRef.current),
            });
          }
        } catch {
          setSaveStatus("error");
        }
      } else {
        handleEditorChange(nextContent);
      }
    },
    [noteData?.is_today_daily, performSave, qc, handleEditorChange]
  );

  const handleCreateNote = async (path: string) => {
    const stem = path.split("/").pop()?.replace(/\.md$/i, "") ?? "Nuova nota";
    const created = await createNote.mutateAsync({
      path,
      content: `# ${stem}\n\n`,
    });
    selectPath(created.path, true);
  };

  const handleCreateFolder = async (path: string) => {
    await createFolder.mutateAsync({ path });
  };

  const handleRenameNote = async (sourcePath: string, destinationPath: string) => {
    const moved = await moveNote.mutateAsync({
      source_path: sourcePath,
      destination_path: destinationPath,
      update_wikilinks: true,
    });
    if (selectedPath === sourcePath) {
      selectPath(moved.path, true);
    }
  };

  const handleRenameFolder = async (sourcePath: string, destinationPath: string) => {
    await moveFolder.mutateAsync({
      source_path: sourcePath,
      destination_path: destinationPath,
      update_wikilinks: true,
    });
    if (selectedPath && selectedPath.startsWith(`${sourcePath}/`)) {
      const next = selectedPath.replace(
        new RegExp(`^${sourcePath.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}/`),
        `${destinationPath}/`
      );
      selectPath(next, true);
    }
  };

  const handleDeleteNote = async (path: string) => {
    await deleteNote.mutateAsync(path);
    if (selectedPath === path) {
      setSelectedPath(null);
      setDraftContent("");
      setLoadedEtag(null);
      if (todayDailyPath && todayDailyPath !== path) {
        selectPath(todayDailyPath, true);
      }
    }
  };

  const handleDeleteFolder = async (path: string) => {
    await deleteFolder.mutateAsync(path);
    if (selectedPath && selectedPath.startsWith(`${path}/`)) {
      setSelectedPath(null);
      setDraftContent("");
      setLoadedEtag(null);
      if (todayDailyPath) {
        selectPath(todayDailyPath, true);
      }
    }
  };

  const breadcrumbs = (selectedPath ?? "").split("/").filter(Boolean);

  const fileTreeElement = (
    <WikiFileTree
      tree={tree}
      todayDailyPath={todayDailyPath}
      selectedPath={selectedPath}
      isLoading={treeLoading}
      onSelectNote={(p) => selectPath(p, true)}
      onOpenTodayDaily={handleOpenTodayDaily}
      onCreateNote={handleCreateNote}
      onCreateFolder={handleCreateFolder}
      onRenameNote={handleRenameNote}
      onRenameFolder={handleRenameFolder}
      onDeleteNote={handleDeleteNote}
      onDeleteFolder={handleDeleteFolder}
      onMoveNote={handleRenameNote}
      onMoveFolder={handleRenameFolder}
    />
  );

  const inspectorElement = (
    <WikiInspectorPanel
      note={noteData?.path === selectedPath ? noteData : null}
      onOpenNote={(p) => selectPath(p, true)}
    />
  );

  return (
    <div
      data-wiki-wide="true"
      className="flex h-full min-h-[calc(100vh-3.5rem)] w-full overflow-hidden bg-white lg:min-h-0"
    >
      {/* Left File Explorer (Desktop) */}
      {leftOpen && (
        <aside className="hidden w-[260px] shrink-0 border-r border-zinc-200/80 lg:block">
          {fileTreeElement}
        </aside>
      )}

      {/* Left File Explorer (Mobile Drawer) */}
      {mobileLeftOpen && (
        <div
          className="fixed inset-0 z-40 flex bg-black/30 lg:hidden"
          onClick={() => setMobileLeftOpen(false)}
        >
          <aside
            className="h-full w-72 border-r border-zinc-200 bg-zinc-50 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-end border-b border-zinc-200 px-2 py-1.5">
              <button
                type="button"
                onClick={() => setMobileLeftOpen(false)}
                aria-label="Chiudi esplora file"
                className="rounded p-1 text-zinc-500 hover:bg-zinc-200"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="h-[calc(100%-2.5rem)]">{fileTreeElement}</div>
          </aside>
        </div>
      )}

      {/* Center Editor Column */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden bg-white">
        {/* Editor Toolbar */}
        <header className="flex shrink-0 items-center justify-between gap-2 border-b border-zinc-200/80 bg-zinc-50/60 px-3 py-2">
          <div className="flex min-w-0 items-center gap-2">
            {/* Toggle Left Sidebar */}
            <button
              type="button"
              onClick={() => setLeftOpen((v) => !v)}
              aria-label="Mostra/nascondi esplora file"
              title="Esplora file"
              className="hidden rounded-md p-1.5 text-zinc-500 hover:bg-zinc-200/70 hover:text-zinc-900 lg:inline-flex"
            >
              <PanelLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setMobileLeftOpen(true)}
              aria-label="Apri esplora file"
              className="inline-flex rounded-md p-1.5 text-zinc-500 hover:bg-zinc-200/70 hover:text-zinc-900 lg:hidden"
            >
              <PanelLeft className="h-4 w-4" />
            </button>

            {/* Breadcrumbs */}
            <div className="flex min-w-0 items-center gap-1 text-xs text-zinc-500">
              <BookOpen className="h-3.5 w-3.5 shrink-0 text-sky-600" />
              {breadcrumbs.length === 0 ? (
                <span className="truncate font-medium text-zinc-700">Wiki</span>
              ) : (
                breadcrumbs.map((part, idx) => (
                  <React.Fragment key={`${part}-${idx}`}>
                    {idx > 0 && <span className="text-zinc-300">/</span>}
                    <span
                      className={`truncate ${
                        idx === breadcrumbs.length - 1
                          ? "font-semibold text-zinc-900"
                          : "text-zinc-500"
                      }`}
                    >
                      {part.replace(/\.md$/i, "")}
                    </span>
                  </React.Fragment>
                ))
              )}
              {noteData?.is_daily && (
                <span className="ml-1.5 inline-flex shrink-0 items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-semibold text-sky-800">
                  <CalendarDays className="h-3 w-3" />
                  Daily Note
                </span>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Mode Switcher */}
            <div
              role="group"
              aria-label="Modalità editor"
              className="flex items-center rounded-lg border border-zinc-200 bg-white p-0.5"
            >
              {(
                [
                  { id: "live", label: "Live Preview", icon: Sparkles },
                  { id: "source", label: "Source", icon: Code2 },
                  { id: "reading", label: "Reading", icon: Eye },
                ] as const
              ).map((m) => {
                const Icon = m.icon;
                const active = editorMode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setEditorMode(m.id)}
                    aria-pressed={active}
                    className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                      active
                        ? "bg-zinc-900 text-white"
                        : "text-zinc-600 hover:bg-zinc-100"
                    }`}
                  >
                    <Icon className="h-3 w-3" />
                    <span className="hidden sm:inline">{m.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Save Status Indicator */}
            <span
              data-testid="wiki-save-status"
              className={`hidden items-center gap-1 text-[11px] font-medium md:inline-flex ${
                saveStatus === "conflict"
                  ? "text-amber-700"
                  : saveStatus === "error"
                    ? "text-red-600"
                    : saveStatus === "dirty"
                      ? "text-zinc-500"
                      : "text-emerald-700"
              }`}
            >
              {saveStatus === "saving" && (
                <>
                  <Loader2 className="h-3 w-3 animate-spin" />
                  Salvataggio...
                </>
              )}
              {saveStatus === "saved" && (
                <>
                  <Check className="h-3 w-3" />
                  Salvato
                </>
              )}
              {saveStatus === "dirty" && "Modifiche non salvate"}
              {saveStatus === "conflict" && (
                <>
                  <AlertTriangle className="h-3 w-3" />
                  Conflitto rilevato
                </>
              )}
              {saveStatus === "error" && "Errore salvataggio"}
            </span>

            {/* Manual Save */}
            <button
              type="button"
              onClick={() => performSave()}
              disabled={!selectedPath || saveStatus === "saving"}
              title="Salva ora (⌘S / Ctrl+S)"
              aria-label="Salva nota"
              className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-40"
            >
              <Save className="h-3.5 w-3.5" />
              <span className="hidden md:inline">Salva</span>
            </button>

            {/* Toggle Right Inspector */}
            <button
              type="button"
              onClick={() => setRightOpen((v) => !v)}
              aria-label="Mostra/nascondi inspector"
              title="Inspector"
              className="hidden rounded-md p-1.5 text-zinc-500 hover:bg-zinc-200/70 hover:text-zinc-900 lg:inline-flex"
            >
              <PanelRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setMobileRightOpen(true)}
              aria-label="Apri inspector"
              className="inline-flex rounded-md p-1.5 text-zinc-500 hover:bg-zinc-200/70 hover:text-zinc-900 lg:hidden"
            >
              <PanelRight className="h-4 w-4" />
            </button>
          </div>
        </header>

        {/* Conflict Banner (HTTP 409) */}
        {saveStatus === "conflict" && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900"
          >
            <div className="flex items-center gap-2 font-medium">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
              Conflitto rilevato: questa nota è stata modificata su un&apos;altra
              sessione.
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleReloadServerVersion}
                className="rounded-md bg-white px-2.5 py-1 font-medium text-amber-900 ring-1 ring-amber-300 hover:bg-amber-100"
              >
                Ricarica versione server
              </button>
              <button
                type="button"
                onClick={() => performSave(undefined, { forceOverwrite: true })}
                className="rounded-md bg-amber-600 px-2.5 py-1 font-medium text-white hover:bg-amber-700"
              >
                Sovrascrivi comunque
              </button>
            </div>
          </div>
        )}

        {/* Editor Body */}
        <div className="min-h-0 flex-1 overflow-hidden">
          {!selectedPath || noteLoading ? (
            <div className="flex h-full items-center justify-center text-sm text-zinc-400">
              {noteLoading ? (
                <span className="inline-flex items-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Caricamento nota...
                </span>
              ) : (
                "Seleziona o crea una nota per iniziare."
              )}
            </div>
          ) : (
            <WikiMarkdownEditor
              notePath={selectedPath}
              value={draftContent}
              mode={editorMode}
              notes={notes}
              onChange={handleEditorChange}
              onSaveNow={() => performSave()}
              onOpenWikilink={handleOpenWikilink}
              onToggleTask={handleToggleTask}
            />
          )}
        </div>
      </div>

      {/* Right Inspector Panel (Desktop) */}
      {rightOpen && (
        <aside className="hidden w-[280px] shrink-0 border-l border-zinc-200/80 lg:block">
          {inspectorElement}
        </aside>
      )}

      {/* Right Inspector Panel (Mobile Drawer) */}
      {mobileRightOpen && (
        <div
          className="fixed inset-0 z-40 flex justify-end bg-black/30 lg:hidden"
          onClick={() => setMobileRightOpen(false)}
        >
          <aside
            className="h-full w-72 border-l border-zinc-200 bg-zinc-50 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-start border-b border-zinc-200 px-2 py-1.5">
              <button
                type="button"
                onClick={() => setMobileRightOpen(false)}
                aria-label="Chiudi inspector"
                className="rounded p-1 text-zinc-500 hover:bg-zinc-200"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="h-[calc(100%-2.5rem)]">{inspectorElement}</div>
          </aside>
        </div>
      )}
    </div>
  );
}
