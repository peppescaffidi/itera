"use client";

import React, { useMemo, useState } from "react";
import {
  CalendarDays,
  ChevronDown,
  ChevronRight,
  FilePlus2,
  FileText,
  Folder,
  FolderOpen,
  FolderPlus,
  Pencil,
  Search,
  Trash2,
  X,
} from "lucide-react";
import type { WikiTreeNodeOut } from "@/lib/types";

interface WikiFileTreeProps {
  tree: WikiTreeNodeOut[];
  todayDailyPath: string;
  selectedPath: string | null;
  isLoading?: boolean;
  onSelectNote: (path: string) => void;
  onOpenTodayDaily: () => void;
  onCreateNote: (path: string) => Promise<void> | void;
  onCreateFolder: (path: string) => Promise<void> | void;
  onRenameNote: (sourcePath: string, destinationPath: string) => Promise<void> | void;
  onRenameFolder: (sourcePath: string, destinationPath: string) => Promise<void> | void;
  onDeleteNote: (path: string) => Promise<void> | void;
  onDeleteFolder: (path: string) => Promise<void> | void;
  onMoveNote: (sourcePath: string, destinationPath: string) => Promise<void> | void;
  onMoveFolder: (sourcePath: string, destinationPath: string) => Promise<void> | void;
}

interface DragPayload {
  type: "file" | "folder";
  path: string;
}

const DRAG_MIME = "application/x-itera-wiki-node";

export function validateAndNormalizeNoteName(raw: string): {
  value: string | null;
  error: string | null;
} {
  const trimmed = raw.trim().replace(/^\/+|\/+$/g, "");
  if (!trimmed) {
    return { value: null, error: "Inserisci un nome valido." };
  }
  const baseName = trimmed.split("/").pop() ?? trimmed;
  if (baseName.includes(".")) {
    if (!baseName.toLowerCase().endsWith(".md")) {
      return {
        value: null,
        error: "Sono consentiti solo file Markdown (.md).",
      };
    }
    return { value: trimmed, error: null };
  }
  return { value: `${trimmed}.md`, error: null };
}

function sortTreeNodes(nodes: WikiTreeNodeOut[]): WikiTreeNodeOut[] {
  return [...nodes].sort((a, b) => {
    const aDailyRoot = a.type === "folder" && a.path === "daily";
    const bDailyRoot = b.type === "folder" && b.path === "daily";
    if (aDailyRoot && !bDailyRoot) return -1;
    if (!aDailyRoot && bDailyRoot) return 1;
    if (a.type !== b.type) return a.type === "folder" ? -1 : 1;
    if (a.is_daily && b.is_daily) return b.name.localeCompare(a.name);
    return a.name.localeCompare(b.name, "it", { sensitivity: "base" });
  });
}

function filterTree(
  nodes: WikiTreeNodeOut[],
  query: string
): WikiTreeNodeOut[] {
  if (!query) return sortTreeNodes(nodes);
  const q = query.toLowerCase();
  const out: WikiTreeNodeOut[] = [];
  for (const node of nodes) {
    if (node.type === "file") {
      const hay = `${node.name} ${node.title ?? ""} ${node.path}`.toLowerCase();
      if (hay.includes(q)) {
        out.push(node);
      }
    } else {
      const children = filterTree(node.children ?? [], query);
      if (children.length > 0 || node.name.toLowerCase().includes(q)) {
        out.push({ ...node, children });
      }
    }
  }
  return sortTreeNodes(out);
}

function parentDirOf(path: string): string {
  const parts = path.split("/");
  parts.pop();
  return parts.join("/");
}

export function WikiFileTree({
  tree,
  todayDailyPath,
  selectedPath,
  isLoading = false,
  onSelectNote,
  onOpenTodayDaily,
  onCreateNote,
  onCreateFolder,
  onRenameNote,
  onRenameFolder,
  onDeleteNote,
  onDeleteFolder,
  onMoveNote,
  onMoveFolder,
}: WikiFileTreeProps) {
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<Record<string, boolean>>({
    daily: true,
  });

  // Creation form state
  const [creating, setCreating] = useState<{
    type: "file" | "folder";
    parentPath: string;
  } | null>(null);
  const [createValue, setCreateValue] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);

  // Rename state
  const [renaming, setRenaming] = useState<{
    type: "file" | "folder";
    path: string;
  } | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [renameError, setRenameError] = useState<string | null>(null);

  // Inline delete confirm state
  const [confirmDelete, setConfirmDelete] = useState<{
    type: "file" | "folder";
    path: string;
    name: string;
  } | null>(null);

  // Drag & Drop state
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const [draggingNode, setDraggingNode] = useState<DragPayload | null>(null);

  const visibleTree = useMemo(
    () => filterTree(tree, search.trim()),
    [tree, search]
  );

  const toggleFolder = (path: string) => {
    setExpanded((prev) => ({ ...prev, [path]: !(prev[path] ?? false) }));
  };

  const startCreate = (type: "file" | "folder", parentPath = "") => {
    if (parentPath) {
      setExpanded((prev) => ({ ...prev, [parentPath]: true }));
    }
    setCreating({ type, parentPath });
    setCreateValue("");
    setCreateError(null);
    setRenaming(null);
    setConfirmDelete(null);
  };

  const submitCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!creating) return;

    if (creating.type === "file") {
      const normalized = validateAndNormalizeNoteName(createValue);
      if (normalized.error || !normalized.value) {
        setCreateError(normalized.error ?? "Nome non valido.");
        return;
      }
      const fullPath = creating.parentPath
        ? `${creating.parentPath}/${normalized.value}`
        : normalized.value;
      try {
        await onCreateNote(fullPath);
        setCreating(null);
        setCreateValue("");
        setCreateError(null);
      } catch (err) {
        setCreateError(
          err instanceof Error ? err.message : "Errore creazione nota."
        );
      }
    } else {
      const trimmed = createValue.trim().replace(/^\/+|\/+$/g, "");
      if (!trimmed) {
        setCreateError("Inserisci il nome della cartella.");
        return;
      }
      const fullPath = creating.parentPath
        ? `${creating.parentPath}/${trimmed}`
        : trimmed;
      try {
        await onCreateFolder(fullPath);
        setExpanded((prev) => ({ ...prev, [fullPath]: true }));
        setCreating(null);
        setCreateValue("");
        setCreateError(null);
      } catch (err) {
        setCreateError(
          err instanceof Error ? err.message : "Errore creazione cartella."
        );
      }
    }
  };

  const startRename = (node: WikiTreeNodeOut) => {
    setRenaming({ type: node.type, path: node.path });
    setRenameValue(node.name);
    setRenameError(null);
    setCreating(null);
    setConfirmDelete(null);
  };

  const submitRename = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!renaming) return;
    const parent = parentDirOf(renaming.path);

    if (renaming.type === "file") {
      const normalized = validateAndNormalizeNoteName(renameValue);
      if (normalized.error || !normalized.value) {
        setRenameError(normalized.error ?? "Nome non valido.");
        return;
      }
      const destination = parent
        ? `${parent}/${normalized.value}`
        : normalized.value;
      if (destination === renaming.path) {
        setRenaming(null);
        return;
      }
      try {
        await onRenameNote(renaming.path, destination);
        setRenaming(null);
        setRenameError(null);
      } catch (err) {
        setRenameError(
          err instanceof Error ? err.message : "Errore rinomina nota."
        );
      }
    } else {
      const trimmed = renameValue.trim().replace(/^\/+|\/+$/g, "");
      if (!trimmed) {
        setRenameError("Inserisci il nome della cartella.");
        return;
      }
      const destination = parent ? `${parent}/${trimmed}` : trimmed;
      if (destination === renaming.path) {
        setRenaming(null);
        return;
      }
      try {
        await onRenameFolder(renaming.path, destination);
        setRenaming(null);
        setRenameError(null);
      } catch (err) {
        setRenameError(
          err instanceof Error ? err.message : "Errore rinomina cartella."
        );
      }
    }
  };

  const handleConfirmDelete = async () => {
    if (!confirmDelete) return;
    if (confirmDelete.type === "file") {
      await onDeleteNote(confirmDelete.path);
    } else {
      await onDeleteFolder(confirmDelete.path);
    }
    setConfirmDelete(null);
  };

  const handleDragStart = (
    e: React.DragEvent,
    payload: DragPayload
  ) => {
    setDraggingNode(payload);
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData(DRAG_MIME, JSON.stringify(payload));
    e.dataTransfer.setData("text/plain", payload.path);
  };

  const readDragPayload = (e: React.DragEvent): DragPayload | null => {
    const raw = e.dataTransfer.getData(DRAG_MIME);
    if (raw) {
      try {
        return JSON.parse(raw) as DragPayload;
      } catch {
        return draggingNode;
      }
    }
    return draggingNode;
  };

  const handleDropOnFolder = async (
    e: React.DragEvent,
    targetFolderPath: string
  ) => {
    e.preventDefault();
    e.stopPropagation();
    setDropTarget(null);
    const payload = readDragPayload(e);
    setDraggingNode(null);
    if (!payload) return;

    const name = payload.path.split("/").pop() ?? payload.path;
    const destination = targetFolderPath
      ? `${targetFolderPath}/${name}`
      : name;

    if (destination === payload.path) return;
    if (
      payload.type === "folder" &&
      (targetFolderPath === payload.path ||
        targetFolderPath.startsWith(`${payload.path}/`))
    ) {
      return;
    }

    if (payload.type === "file") {
      await onMoveNote(payload.path, destination);
    } else {
      await onMoveFolder(payload.path, destination);
    }
    if (targetFolderPath) {
      setExpanded((prev) => ({ ...prev, [targetFolderPath]: true }));
    }
  };

  const renderCreateForm = (depth: number) => {
    if (!creating) return null;
    return (
      <form
        onSubmit={submitCreate}
        className="my-1 px-2"
        style={{ paddingLeft: `${8 + depth * 12}px` }}
      >
        <div className="flex items-center gap-1">
          <input
            type="text"
            autoFocus
            value={createValue}
            onChange={(e) => {
              setCreateValue(e.target.value);
              if (createError) setCreateError(null);
            }}
            placeholder={
              creating.type === "file" ? "nome-nota.md" : "nome-cartella"
            }
            aria-label={
              creating.type === "file" ? "Nome nuova nota" : "Nome nuova cartella"
            }
            className="min-w-0 flex-1 rounded border border-sky-400 bg-white px-2 py-1 text-xs text-zinc-900 focus:outline-none focus:ring-1 focus:ring-sky-500"
          />
          <button
            type="button"
            onClick={() => {
              setCreating(null);
              setCreateError(null);
            }}
            aria-label="Annulla creazione"
            className="rounded p-1 text-zinc-400 hover:bg-zinc-200 hover:text-zinc-700"
          >
            <X className="h-3 w-3" />
          </button>
        </div>
        {createError && (
          <p role="alert" className="mt-1 text-[11px] font-medium text-red-600">
            {createError}
          </p>
        )}
      </form>
    );
  };

  const renderNode = (node: WikiTreeNodeOut, depth = 0): React.ReactNode => {
    const isProtectedDailyRoot =
      node.type === "folder" && node.path === "daily";
    const isExpanded = search.trim() ? true : (expanded[node.path] ?? false);
    const isSelected = node.type === "file" && selectedPath === node.path;
    const isDropHere = dropTarget === node.path;
    const isRenamingThis =
      renaming?.type === node.type && renaming?.path === node.path;

    if (node.type === "folder") {
      return (
        <div
          key={node.path}
          onDragOver={(e) => {
            e.preventDefault();
            e.stopPropagation();
            if (dropTarget !== node.path) setDropTarget(node.path);
          }}
          onDragLeave={(e) => {
            e.stopPropagation();
            if (dropTarget === node.path) setDropTarget(null);
          }}
          onDrop={(e) => handleDropOnFolder(e, node.path)}
          className={`rounded-md transition-colors ${
            isDropHere ? "bg-sky-50 ring-1 ring-sky-400" : ""
          }`}
          data-folder-path={node.path}
        >
          {isRenamingThis ? (
            <form
              onSubmit={submitRename}
              className="my-0.5 px-2"
              style={{ paddingLeft: `${8 + depth * 12}px` }}
            >
              <input
                type="text"
                autoFocus
                value={renameValue}
                onChange={(e) => {
                  setRenameValue(e.target.value);
                  if (renameError) setRenameError(null);
                }}
                aria-label="Rinomina cartella"
                className="w-full rounded border border-sky-400 bg-white px-2 py-0.5 text-xs focus:outline-none"
                onBlur={() => {
                  setRenaming(null);
                  setRenameError(null);
                }}
              />
              {renameError && (
                <p role="alert" className="mt-0.5 text-[11px] text-red-600">
                  {renameError}
                </p>
              )}
            </form>
          ) : (
            <div
              draggable={!isProtectedDailyRoot}
              onDragStart={(e) => {
                if (isProtectedDailyRoot) return;
                handleDragStart(e, { type: "folder", path: node.path });
              }}
              className="group flex items-center justify-between rounded-md py-1 pr-1 text-[13px] text-zinc-700 hover:bg-zinc-200/60"
              style={{ paddingLeft: `${6 + depth * 12}px` }}
            >
              <button
                type="button"
                onClick={() => toggleFolder(node.path)}
                className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
              >
                {isExpanded ? (
                  <ChevronDown className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                ) : (
                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                )}
                {isProtectedDailyRoot ? (
                  <CalendarDays className="h-3.5 w-3.5 shrink-0 text-sky-600" />
                ) : isExpanded ? (
                  <FolderOpen className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                ) : (
                  <Folder className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                )}
                <span className="truncate font-medium">
                  {isProtectedDailyRoot ? "Daily Notes" : node.name}
                </span>
              </button>

              <div className="hidden items-center gap-0.5 group-hover:flex">
                <button
                  type="button"
                  onClick={() => startCreate("file", node.path)}
                  title={`Nuova nota in ${node.name}`}
                  aria-label={`Nuova nota in ${node.name}`}
                  className="rounded p-0.5 text-zinc-400 hover:bg-zinc-300/70 hover:text-zinc-800"
                >
                  <FilePlus2 className="h-3 w-3" />
                </button>
                <button
                  type="button"
                  onClick={() => startCreate("folder", node.path)}
                  title={`Nuova sottocartella in ${node.name}`}
                  aria-label={`Nuova sottocartella in ${node.name}`}
                  className="rounded p-0.5 text-zinc-400 hover:bg-zinc-300/70 hover:text-zinc-800"
                >
                  <FolderPlus className="h-3 w-3" />
                </button>
                {!isProtectedDailyRoot && (
                  <>
                    <button
                      type="button"
                      onClick={() => startRename(node)}
                      title={`Rinomina ${node.name}`}
                      aria-label={`Rinomina ${node.name}`}
                      className="rounded p-0.5 text-zinc-400 hover:bg-zinc-300/70 hover:text-zinc-800"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setConfirmDelete({
                          type: "folder",
                          path: node.path,
                          name: node.name,
                        })
                      }
                      title={`Elimina ${node.name}`}
                      aria-label={`Elimina ${node.name}`}
                      className="rounded p-0.5 text-zinc-400 hover:bg-red-100 hover:text-red-600"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </>
                )}
              </div>
            </div>
          )}

          {isExpanded && (
            <div>
              {creating?.parentPath === node.path && renderCreateForm(depth + 1)}
              {(node.children ?? []).map((child) =>
                renderNode(child, depth + 1)
              )}
            </div>
          )}
        </div>
      );
    }

    const displayLabel = node.title || node.name.replace(/\.md$/i, "");
    const isToday = node.path === todayDailyPath;

    if (isRenamingThis) {
      return (
        <form
          key={node.path}
          onSubmit={submitRename}
          className="my-0.5 px-2"
          style={{ paddingLeft: `${18 + depth * 12}px` }}
        >
          <input
            type="text"
            autoFocus
            value={renameValue}
            onChange={(e) => {
              setRenameValue(e.target.value);
              if (renameError) setRenameError(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setRenaming(null);
                setRenameError(null);
              }
            }}
            onBlur={() => {
              setRenaming(null);
              setRenameError(null);
            }}
            aria-label="Rinomina nota"
            className="w-full rounded border border-sky-400 bg-white px-2 py-0.5 text-xs focus:outline-none"
          />
          {renameError && (
            <p role="alert" className="mt-0.5 text-[11px] text-red-600">
              {renameError}
            </p>
          )}
        </form>
      );
    }

    return (
      <div
        key={node.path}
        draggable
        onDragStart={(e) =>
          handleDragStart(e, { type: "file", path: node.path })
        }
        data-file-path={node.path}
        className={`group flex items-center justify-between rounded-md py-1 pr-1 text-[13px] transition-colors ${
          isSelected
            ? "bg-sky-100/80 font-medium text-sky-900"
            : "text-zinc-600 hover:bg-zinc-200/60 hover:text-zinc-900"
        }`}
        style={{ paddingLeft: `${18 + depth * 12}px` }}
      >
        <button
          type="button"
          onClick={() => onSelectNote(node.path)}
          className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
        >
          {node.is_daily ? (
            <CalendarDays className="h-3.5 w-3.5 shrink-0 text-sky-500" />
          ) : (
            <FileText className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
          )}
          <span className="truncate">{displayLabel}</span>
          {isToday && (
            <span className="shrink-0 rounded bg-sky-200/70 px-1 py-0.2 text-[9px] font-semibold uppercase text-sky-800">
              Oggi
            </span>
          )}
        </button>

        <div className="hidden items-center gap-0.5 group-hover:flex">
          <button
            type="button"
            onClick={() => startRename(node)}
            title={`Rinomina ${node.name}`}
            aria-label={`Rinomina ${node.name}`}
            className="rounded p-0.5 text-zinc-400 hover:bg-zinc-300/70 hover:text-zinc-800"
          >
            <Pencil className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={() =>
              setConfirmDelete({
                type: "file",
                path: node.path,
                name: node.name,
              })
            }
            title={`Elimina ${node.name}`}
            aria-label={`Elimina ${node.name}`}
            className="rounded p-0.5 text-zinc-400 hover:bg-red-100 hover:text-red-600"
          >
            <Trash2 className="h-3 w-3" />
          </button>
        </div>
      </div>
    );
  };

  return (
    <div className="flex h-full flex-col bg-zinc-50/90">
      {/* Header & Actions */}
      <div className="flex items-center justify-between border-b border-zinc-200/80 px-3 py-2.5">
        <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
          Note
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => startCreate("file", "")}
            title="Nuova nota"
            aria-label="Nuova nota"
            className="rounded p-1 text-zinc-500 hover:bg-zinc-200/80 hover:text-zinc-900"
          >
            <FilePlus2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => startCreate("folder", "")}
            title="Nuova cartella"
            aria-label="Nuova cartella"
            className="rounded p-1 text-zinc-500 hover:bg-zinc-200/80 hover:text-zinc-900"
          >
            <FolderPlus className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Quick Daily Button & Search */}
      <div className="space-y-2 px-2.5 py-2">
        <button
          type="button"
          onClick={onOpenTodayDaily}
          className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
            selectedPath === todayDailyPath
              ? "bg-sky-100 text-sky-900"
              : "bg-white text-zinc-700 ring-1 ring-zinc-200/80 hover:bg-sky-50 hover:text-sky-800"
          }`}
        >
          <CalendarDays className="h-3.5 w-3.5 text-sky-600" />
          Daily Note di oggi
        </button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filtra note..."
            aria-label="Filtra note"
            className="w-full rounded-lg border border-zinc-200 bg-white py-1 pl-7 pr-2 text-xs text-zinc-800 placeholder:text-zinc-400 focus:border-sky-400 focus:outline-none"
          />
        </div>
      </div>

      {/* Inline Delete Confirmation */}
      {confirmDelete && (
        <div
          role="dialog"
          aria-label="Conferma eliminazione"
          className="mx-2.5 mb-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-900"
        >
          <p className="mb-2">
            Eliminare{" "}
            <strong className="font-semibold">{confirmDelete.name}</strong>
            {confirmDelete.type === "folder" ? " e tutto il suo contenuto" : ""}?
          </p>
          <div className="flex items-center justify-end gap-1.5">
            <button
              type="button"
              onClick={() => setConfirmDelete(null)}
              className="rounded px-2 py-1 text-zinc-600 hover:bg-white"
            >
              Annulla
            </button>
            <button
              type="button"
              onClick={handleConfirmDelete}
              className="rounded bg-red-600 px-2 py-1 font-medium text-white hover:bg-red-700"
            >
              Elimina
            </button>
          </div>
        </div>
      )}

      {/* Tree & Root Drop Zone */}
      <div
        className={`flex-1 overflow-y-auto px-1.5 pb-6 transition-colors ${
          dropTarget === "__root__" ? "bg-sky-50/70 ring-1 ring-inset ring-sky-300" : ""
        }`}
        data-root-drop-zone="true"
        onDragOver={(e) => {
          e.preventDefault();
          if (dropTarget !== "__root__") setDropTarget("__root__");
        }}
        onDragLeave={() => {
          if (dropTarget === "__root__") setDropTarget(null);
        }}
        onDrop={(e) => handleDropOnFolder(e, "")}
      >
        {creating?.parentPath === "" && renderCreateForm(0)}
        {isLoading ? (
          <div className="space-y-2 px-2 py-3">
            <div className="h-4 w-3/4 animate-pulse rounded bg-zinc-200" />
            <div className="h-4 w-2/3 animate-pulse rounded bg-zinc-200" />
            <div className="h-4 w-1/2 animate-pulse rounded bg-zinc-200" />
          </div>
        ) : visibleTree.length === 0 ? (
          <p className="px-3 py-4 text-center text-xs text-zinc-400">
            {search.trim() ? "Nessuna nota trovata." : "Nessuna nota presente."}
          </p>
        ) : (
          <div className="space-y-0.5">
            {visibleTree.map((node) => renderNode(node, 0))}
          </div>
        )}
      </div>
    </div>
  );
}
