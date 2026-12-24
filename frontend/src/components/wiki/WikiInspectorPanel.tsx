"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  CalendarDays,
  CheckSquare,
  FolderKanban,
  Hash,
  Link2,
  Plus,
  Target,
  Trash2,
  X,
} from "lucide-react";
import {
  useAddWikiEntityLink,
  useAreas,
  useGoals,
  useRemoveWikiEntityLink,
  useTasks,
} from "@/lib/hooks";
import type {
  AreaWithProjects,
  GoalOut,
  ProjectNode,
  TaskOut,
  WikiEntityType,
  WikiNoteOut,
} from "@/lib/types";

interface WikiInspectorPanelProps {
  note: WikiNoteOut | null;
  onOpenNote: (path: string) => void;
}

const EMPTY_AREAS: AreaWithProjects[] = [];
const EMPTY_GOALS: GoalOut[] = [];
const EMPTY_TASKS: TaskOut[] = [];

function flattenProjects(projects: ProjectNode[]): ProjectNode[] {
  const out: ProjectNode[] = [];
  for (const p of projects) {
    if (p.is_archived) continue;
    out.push(p);
    if (p.subprojects?.length) {
      out.push(...flattenProjects(p.subprojects));
    }
  }
  return out;
}

function entityHref(type: WikiEntityType, id: string): string {
  if (type === "project") return `/projects/${id}`;
  if (type === "goal") return "/goals";
  return "/today";
}

function EntityIcon({ type }: { type: WikiEntityType }) {
  if (type === "project") {
    return <FolderKanban className="h-3.5 w-3.5 shrink-0 text-indigo-600" />;
  }
  if (type === "goal") {
    return <Target className="h-3.5 w-3.5 shrink-0 text-rose-600" />;
  }
  return <CheckSquare className="h-3.5 w-3.5 shrink-0 text-emerald-600" />;
}

export function WikiInspectorPanel({
  note,
  onOpenNote,
}: WikiInspectorPanelProps) {
  const [pickerOpen, setPickerOpen] = useState(false);
  const [entityType, setEntityType] = useState<WikiEntityType>("project");
  const [filterText, setFilterText] = useState("");

  const { data: areas = EMPTY_AREAS } = useAreas();
  const { data: goals = EMPTY_GOALS } = useGoals();
  const { data: tasks = EMPTY_TASKS } = useTasks({ view: "all" });

  const addLink = useAddWikiEntityLink();
  const removeLink = useRemoveWikiEntityLink();

  const candidateItems = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    let raw: Array<{ id: string; label: string }> = [];
    if (entityType === "project") {
      raw = areas.flatMap((a) =>
        flattenProjects(a.projects).map((p) => ({
          id: p.id,
          label: `${p.name} (${a.name})`,
        }))
      );
    } else if (entityType === "goal") {
      raw = goals.map((g) => ({ id: g.id, label: g.title }));
    } else {
      raw = tasks.map((t) => ({ id: t.id, label: t.title }));
    }

    const existingIds = new Set(
      (note?.entity_links ?? [])
        .filter((l) => l.entity_type === entityType)
        .map((l) => l.entity_id)
    );

    return raw
      .filter((item) => !existingIds.has(item.id))
      .filter((item) => (!q ? true : item.label.toLowerCase().includes(q)))
      .slice(0, 20);
  }, [areas, goals, tasks, entityType, filterText, note?.entity_links]);

  const handleAddLink = async (entityId: string) => {
    if (!note) return;
    await addLink.mutateAsync({
      note_path: note.path,
      entity_type: entityType,
      entity_id: entityId,
    });
    setPickerOpen(false);
    setFilterText("");
  };

  if (!note) {
    return (
      <div className="flex h-full items-center justify-center bg-zinc-50/90 p-4 text-center text-xs text-zinc-400">
        Seleziona una nota per vedere collegamenti, backlink e tag.
      </div>
    );
  }

  const formattedDate = (() => {
    try {
      return new Intl.DateTimeFormat("it-IT", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date(note.updated_at));
    } catch {
      return note.updated_at;
    }
  })();

  return (
    <div className="flex h-full flex-col overflow-y-auto bg-zinc-50/90">
      <div className="border-b border-zinc-200/80 px-3.5 py-2.5">
        <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
          Inspector
        </span>
      </div>

      <div className="space-y-5 p-3.5">
        {/* Collegamenti Itera */}
        <section>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
              <Link2 className="h-3.5 w-3.5" />
              Collegamenti Itera
            </h3>
            <button
              type="button"
              onClick={() => setPickerOpen((v) => !v)}
              aria-label="Aggiungi collegamento"
              className="rounded p-0.5 text-zinc-400 hover:bg-zinc-200/70 hover:text-zinc-800"
            >
              {pickerOpen ? (
                <X className="h-3.5 w-3.5" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
            </button>
          </div>

          {pickerOpen && (
            <div className="mb-2.5 space-y-2 rounded-lg border border-zinc-200 bg-white p-2.5 shadow-xs">
              <div className="flex gap-1">
                {(
                  [
                    { key: "project", label: "Progetto" },
                    { key: "goal", label: "Obiettivo" },
                    { key: "task", label: "Task" },
                  ] as const
                ).map((tab) => (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => setEntityType(tab.key)}
                    className={`flex-1 rounded px-1.5 py-1 text-[11px] font-medium transition-colors ${
                      entityType === tab.key
                        ? "bg-zinc-900 text-white"
                        : "bg-zinc-100 text-zinc-600 hover:bg-zinc-200"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              <input
                type="text"
                value={filterText}
                onChange={(e) => setFilterText(e.target.value)}
                placeholder="Cerca..."
                className="w-full rounded border border-zinc-200 px-2 py-1 text-xs focus:border-sky-400 focus:outline-none"
              />
              <div className="max-h-36 space-y-0.5 overflow-y-auto">
                {candidateItems.length === 0 ? (
                  <p className="py-2 text-center text-[11px] text-zinc-400">
                    Nessun elemento disponibile.
                  </p>
                ) : (
                  candidateItems.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleAddLink(item.id)}
                      disabled={addLink.isPending}
                      className="flex w-full items-center gap-1.5 rounded px-2 py-1 text-left text-xs text-zinc-700 hover:bg-sky-50 hover:text-sky-900"
                    >
                      <EntityIcon type={entityType} />
                      <span className="truncate">{item.label}</span>
                    </button>
                  ))
                )}
              </div>
            </div>
          )}

          {note.entity_links.length === 0 ? (
            <p className="text-xs text-zinc-400">Nessun collegamento Itera.</p>
          ) : (
            <div className="space-y-1">
              {note.entity_links.map((link) => (
                <div
                  key={link.id}
                  className="group flex items-center justify-between gap-1.5 rounded-lg border border-zinc-200/70 bg-white px-2 py-1.5 text-xs"
                >
                  <Link
                    href={entityHref(link.entity_type, link.entity_id)}
                    className="flex min-w-0 flex-1 items-center gap-1.5 text-zinc-700 hover:text-sky-700"
                  >
                    <EntityIcon type={link.entity_type} />
                    <span className="truncate">
                      {link.entity_title || link.entity_id}
                    </span>
                  </Link>
                  <button
                    type="button"
                    onClick={() =>
                      removeLink.mutate({ linkId: link.id, notePath: note.path })
                    }
                    aria-label={`Rimuovi collegamento ${link.entity_title ?? link.entity_id}`}
                    className="rounded p-0.5 text-zinc-300 hover:bg-red-50 hover:text-red-600"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Backlinks */}
        <section>
          <h3 className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            <ArrowUpRight className="h-3.5 w-3.5" />
            Backlinks ({note.backlinks.length})
          </h3>
          {note.backlinks.length === 0 ? (
            <p className="text-xs text-zinc-400">
              Nessuna altra nota punta a questa.
            </p>
          ) : (
            <div className="space-y-1">
              {note.backlinks.map((bl) => (
                <button
                  key={bl.path}
                  type="button"
                  onClick={() => onOpenNote(bl.path)}
                  className="flex w-full items-center justify-between rounded-lg border border-zinc-200/70 bg-white px-2.5 py-1.5 text-left text-xs text-zinc-700 transition-colors hover:border-sky-300 hover:bg-sky-50 hover:text-sky-900"
                >
                  <span className="truncate font-medium">{bl.title}</span>
                </button>
              ))}
            </div>
          )}
        </section>

        {/* Tag */}
        <section>
          <h3 className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            <Hash className="h-3.5 w-3.5" />
            Tag ({note.tags.length})
          </h3>
          {note.tags.length === 0 ? (
            <p className="text-xs text-zinc-400">Nessun tag in questa nota.</p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {note.tags.map((tag) => (
                <span
                  key={tag}
                  className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700"
                >
                  #{tag}
                </span>
              ))}
            </div>
          )}
        </section>

        {/* Metadata */}
        <section className="border-t border-zinc-200/70 pt-3 text-[11px] text-zinc-500">
          <div className="flex items-center justify-between">
            <span>Aggiornata</span>
            <span className="font-medium text-zinc-700">{formattedDate}</span>
          </div>
          {note.is_daily && (
            <div className="mt-1.5 flex items-center gap-1.5 text-sky-700">
              <CalendarDays className="h-3.5 w-3.5" />
              <span>Daily Note {note.daily_date ?? ""}</span>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
