"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  BookOpen,
  Calendar,
  CheckSquare,
  Edit2,
  ExternalLink,
  Flame,
  FolderKanban,
  MessageSquareText,
  Repeat,
  Sparkles,
  Target,
  Trash2,
  X,
} from "lucide-react";
import {
  GOAL_STATUS_META,
  GOAL_STATUS_ORDER,
  resolveGoalWikilinkHref,
} from "@/lib/goalUtils";
import {
  useCompleteTask,
  useCreateTask,
  useDeleteGoal,
  useGoalDetail,
  useUpdateGoal,
  useUpdateTask,
  useWikiTree,
} from "@/lib/hooks";
import type {
  GoalOut,
  GoalStatus,
  SmartActionItem,
  TaskOut,
} from "@/lib/types";
import { CompactMarkdownEditor } from "./markdown/CompactMarkdownEditor";
import { MarkdownViewer } from "./markdown/MarkdownViewer";
import { GoalProgressControl } from "./GoalProgressControl";
import { useToast } from "./Providers";
import { TaskDetailDrawer } from "./TaskDetailDrawer";
import { LinkedWikiNotesSection } from "./wiki/LinkedWikiNotesSection";

interface GoalDetailDrawerProps {
  goalId: string | null;
  initialSection?: "overview" | "linked";
  onClose: () => void;
  onEdit?: (goal: GoalOut) => void;
}

type EditableMarkdownField = "description" | "expected_outcome" | "outcome_notes";

export function GoalDetailDrawer({
  goalId,
  initialSection = "overview",
  onClose,
  onEdit,
}: GoalDetailDrawerProps) {
  const router = useRouter();
  const { data: detail, isLoading, isError } = useGoalDetail(goalId);
  const { data: wikiTree } = useWikiTree();
  const updateGoal = useUpdateGoal();
  const deleteGoal = useDeleteGoal();
  const createTask = useCreateTask();
  const completeTask = useCompleteTask();
  const updateTask = useUpdateTask();
  const { showToast } = useToast();

  const [editingField, setEditingField] = useState<EditableMarkdownField | null>(
    null
  );
  const [draftMarkdown, setDraftMarkdown] = useState("");
  const [newActionText, setNewActionText] = useState("");
  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [selectedTask, setSelectedTask] = useState<TaskOut | null>(null);

  const linkedSectionRef = useRef<HTMLDivElement | null>(null);
  const wikiNotes = wikiTree?.notes ?? [];

  useEffect(() => {
    setEditingField(null);
    setConfirmDelete(false);
    setSelectedTask(null);
  }, [goalId]);

  useEffect(() => {
    if (!goalId) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !selectedTask) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [goalId, onClose, selectedTask]);

  useEffect(() => {
    if (
      initialSection === "linked" &&
      detail &&
      typeof linkedSectionRef.current?.scrollIntoView === "function"
    ) {
      linkedSectionRef.current.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    }
  }, [initialSection, detail]);

  if (!goalId) return null;

  const openEditor = (field: EditableMarkdownField, initialVal: string | null) => {
    setDraftMarkdown(initialVal ?? "");
    setEditingField(field);
  };

  const handleSaveMarkdown = async (field: EditableMarkdownField) => {
    if (!detail) return;
    try {
      await updateGoal.mutateAsync({
        id: detail.id,
        data: { [field]: draftMarkdown.trim() || null },
      });
      setEditingField(null);
      showToast("Aggiornato", "success");
    } catch {
      showToast("Errore nel salvataggio", "error");
    }
  };

  const handleStatusChange = async (nextStatus: GoalStatus) => {
    if (!detail || nextStatus === detail.status) return;
    try {
      await updateGoal.mutateAsync({
        id: detail.id,
        data: { status: nextStatus },
      });
    } catch {
      showToast("Errore nell'aggiornamento stato", "error");
    }
  };

  const handleDelete = async () => {
    if (!detail) return;
    try {
      await deleteGoal.mutateAsync(detail.id);
      showToast("Obiettivo eliminato", "info");
      onClose();
    } catch {
      showToast("Errore durante l'eliminazione", "error");
    }
  };

  const handleToggleSmartAction = async (actionId: string) => {
    if (!detail) return;
    const updated: SmartActionItem[] = detail.smart_actions.map((a) =>
      a.id === actionId ? { ...a, completed: !a.completed } : a
    );
    try {
      await updateGoal.mutateAsync({
        id: detail.id,
        data: { smart_actions: updated },
      });
    } catch {
      showToast("Errore nell'aggiornamento azione SMART", "error");
    }
  };

  const handleAddSmartAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !newActionText.trim()) return;
    const updated: SmartActionItem[] = [
      ...detail.smart_actions,
      { id: `sa-${Date.now()}`, text: newActionText.trim(), completed: false },
    ];
    try {
      await updateGoal.mutateAsync({
        id: detail.id,
        data: { smart_actions: updated },
      });
      setNewActionText("");
    } catch {
      showToast("Errore nell'aggiunta azione SMART", "error");
    }
  };

  const handleRemoveSmartAction = async (actionId: string) => {
    if (!detail) return;
    const updated = detail.smart_actions.filter((a) => a.id !== actionId);
    try {
      await updateGoal.mutateAsync({
        id: detail.id,
        data: { smart_actions: updated },
      });
    } catch {
      showToast("Errore nella rimozione azione SMART", "error");
    }
  };

  const handleCreateLinkedTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !newTaskTitle.trim()) return;
    try {
      await createTask.mutateAsync({
        title: newTaskTitle.trim(),
        goal_id: detail.id,
        status: "active",
      });
      setNewTaskTitle("");
      showToast("Attività collegata creata", "success");
    } catch {
      showToast("Errore nella creazione attività", "error");
    }
  };

  const handleToggleLinkedTask = async (task: TaskOut) => {
    try {
      if (task.status === "done") {
        await updateTask.mutateAsync({
          id: task.id,
          data: { status: "active" },
        });
      } else {
        await completeTask.mutateAsync(task.id);
      }
    } catch {
      showToast("Errore nell'aggiornamento attività", "error");
    }
  };

  const handleOpenWikilink = (target: string) => {
    router.push(resolveGoalWikilinkHref(target, wikiNotes));
  };

  const statusMeta = detail
    ? GOAL_STATUS_META[detail.status] ?? GOAL_STATUS_META.active
    : GOAL_STATUS_META.active;

  return (
    <>
      <div
        className="fixed inset-0 z-50 flex justify-end bg-black/20 backdrop-blur-[1px]"
        onClick={onClose}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-label={detail?.title || "Dettaglio obiettivo"}
          onClick={(e) => e.stopPropagation()}
          className="flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl"
        >
          {/* Header */}
          <div className="flex items-start justify-between gap-3 border-b border-zinc-200 px-6 py-4">
            <div className="min-w-0 flex-1 space-y-2">
              {detail ? (
                <>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                        detail.goal_type === "habit"
                          ? "bg-teal-50 text-teal-700"
                          : "bg-indigo-50 text-indigo-700"
                      }`}
                    >
                      {detail.goal_type === "habit" ? (
                        <Repeat className="h-3 w-3" />
                      ) : (
                        <Target className="h-3 w-3" />
                      )}
                      {detail.goal_type === "habit" ? "Abitudine" : "Traguardo"}
                    </span>
                    {detail.quarter_number && (
                      <span className="rounded-md bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-700">
                        Q{detail.quarter_number}
                      </span>
                    )}
                    {detail.area_name && (
                      <span className="rounded-md bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600">
                        {detail.area_name}
                      </span>
                    )}
                    {detail.deadline && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600">
                        <Calendar className="h-3 w-3" />
                        {detail.deadline}
                      </span>
                    )}
                  </div>
                  <h2 className="text-lg font-bold text-zinc-900">
                    {detail.title}
                  </h2>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {GOAL_STATUS_ORDER.map((s) => {
                      const meta = GOAL_STATUS_META[s];
                      const active = detail.status === s;
                      return (
                        <button
                          key={s}
                          type="button"
                          onClick={() => void handleStatusChange(s)}
                          className={`rounded-md px-2 py-0.5 text-[11px] font-semibold transition-all ${
                            active
                              ? meta.badgeClass
                              : "bg-zinc-100/70 text-zinc-500 hover:bg-zinc-200/70"
                          }`}
                        >
                          {meta.label}
                        </button>
                      );
                    })}
                  </div>
                </>
              ) : (
                <div className="h-6 w-48 animate-pulse rounded bg-zinc-200" />
              )}
            </div>

            <div className="flex shrink-0 items-center gap-1">
              {detail && onEdit && (
                <button
                  type="button"
                  onClick={() => onEdit(detail)}
                  aria-label="Modifica obiettivo"
                  className="rounded-md p-1.5 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800"
                >
                  <Edit2 className="h-4 w-4" />
                </button>
              )}
              {detail && !confirmDelete && (
                <button
                  type="button"
                  onClick={() => setConfirmDelete(true)}
                  aria-label="Elimina obiettivo"
                  className="rounded-md p-1.5 text-zinc-400 hover:bg-red-50 hover:text-red-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
              {detail && confirmDelete && (
                <div className="flex items-center gap-1 rounded-md border border-red-200 bg-red-50 px-2 py-1">
                  <button
                    type="button"
                    onClick={() => void handleDelete()}
                    className="text-xs font-semibold text-red-700 hover:underline"
                  >
                    Conferma
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(false)}
                    className="text-xs text-zinc-500 hover:text-zinc-800"
                  >
                    Annulla
                  </button>
                </div>
              )}
              <button
                type="button"
                onClick={onClose}
                aria-label="Chiudi dettaglio obiettivo"
                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Body */}
          <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
            {isLoading ? (
              <div className="space-y-3">
                {[1, 2, 3].map((n) => (
                  <div
                    key={n}
                    className="h-20 animate-pulse rounded-xl bg-zinc-100"
                  />
                ))}
              </div>
            ) : isError || !detail ? (
              <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                Impossibile caricare i dettagli dell&apos;obiettivo.
              </div>
            ) : (
              <>
                {/* Progresso */}
                {detail.target_value !== null && detail.target_value > 0 && (
                  <section className="rounded-xl border border-zinc-200 bg-zinc-50/50 p-3.5">
                    <GoalProgressControl goal={detail} />
                  </section>
                )}

                {/* Descrizione */}
                <section className="space-y-2">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                      Descrizione
                    </h3>
                    {editingField !== "description" && (
                      <button
                        type="button"
                        onClick={() =>
                          openEditor("description", detail.description)
                        }
                        className="text-xs font-medium text-zinc-500 hover:text-zinc-900"
                      >
                        Modifica
                      </button>
                    )}
                  </div>
                  {editingField === "description" ? (
                    <div className="space-y-2">
                      <CompactMarkdownEditor
                        value={draftMarkdown}
                        onChange={setDraftMarkdown}
                        notes={wikiNotes}
                        onOpenWikilink={handleOpenWikilink}
                        ariaLabel="Modifica descrizione"
                      />
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setEditingField(null)}
                          className="rounded-md px-2.5 py-1 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
                        >
                          Annulla
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleSaveMarkdown("description")}
                          className="rounded-md bg-zinc-900 px-3 py-1 text-xs font-medium text-white hover:bg-zinc-800"
                        >
                          Salva
                        </button>
                      </div>
                    </div>
                  ) : (
                    <MarkdownViewer
                      value={detail.description ?? ""}
                      density="default"
                      emptyText="Nessuna descrizione."
                      onOpenWikilink={handleOpenWikilink}
                    />
                  )}
                </section>

                {/* Risultato atteso */}
                <section className="space-y-2">
                  <div className="flex items-center justify-between">
                    <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                      <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
                      Risultato atteso
                    </h3>
                    {editingField !== "expected_outcome" && (
                      <button
                        type="button"
                        onClick={() =>
                          openEditor("expected_outcome", detail.expected_outcome)
                        }
                        className="text-xs font-medium text-zinc-500 hover:text-zinc-900"
                      >
                        Modifica
                      </button>
                    )}
                  </div>
                  {editingField === "expected_outcome" ? (
                    <div className="space-y-2">
                      <CompactMarkdownEditor
                        value={draftMarkdown}
                        onChange={setDraftMarkdown}
                        notes={wikiNotes}
                        onOpenWikilink={handleOpenWikilink}
                        ariaLabel="Modifica risultato atteso"
                      />
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setEditingField(null)}
                          className="rounded-md px-2.5 py-1 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
                        >
                          Annulla
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            void handleSaveMarkdown("expected_outcome")
                          }
                          className="rounded-md bg-zinc-900 px-3 py-1 text-xs font-medium text-white hover:bg-zinc-800"
                        >
                          Salva
                        </button>
                      </div>
                    </div>
                  ) : (
                    <MarkdownViewer
                      value={detail.expected_outcome ?? ""}
                      density="default"
                      emptyText="Nessun risultato atteso definito."
                      onOpenWikilink={handleOpenWikilink}
                    />
                  )}
                </section>

                {/* Risultato e considerazioni finali */}
                <section
                  className={`space-y-2 rounded-xl border p-4 ${statusMeta.calloutClass}`}
                >
                  <div className="flex items-center justify-between">
                    <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-700">
                      <MessageSquareText className="h-3.5 w-3.5" />
                      Risultato e considerazioni finali
                    </h3>
                    {editingField !== "outcome_notes" && (
                      <button
                        type="button"
                        onClick={() =>
                          openEditor("outcome_notes", detail.outcome_notes)
                        }
                        className="rounded-md bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 ring-1 ring-zinc-200 hover:bg-zinc-50"
                      >
                        {detail.outcome_notes
                          ? "Modifica"
                          : "Aggiungi considerazioni"}
                      </button>
                    )}
                  </div>
                  {editingField === "outcome_notes" ? (
                    <div className="space-y-2">
                      <CompactMarkdownEditor
                        value={draftMarkdown}
                        onChange={setDraftMarkdown}
                        notes={wikiNotes}
                        onOpenWikilink={handleOpenWikilink}
                        ariaLabel="Modifica considerazioni finali"
                      />
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setEditingField(null)}
                          className="rounded-md px-2.5 py-1 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
                        >
                          Annulla
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            void handleSaveMarkdown("outcome_notes")
                          }
                          className="rounded-md bg-zinc-900 px-3 py-1 text-xs font-medium text-white hover:bg-zinc-800"
                        >
                          Salva
                        </button>
                      </div>
                    </div>
                  ) : (
                    <MarkdownViewer
                      value={detail.outcome_notes ?? ""}
                      density="default"
                      emptyText="Nessuna considerazione finale ancora."
                      onOpenWikilink={handleOpenWikilink}
                    />
                  )}
                </section>

                {/* Azioni SMART */}
                <section className="space-y-2 border-t border-zinc-100 pt-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                    Azioni SMART (
                    {detail.smart_actions.filter((a) => a.completed).length}/
                    {detail.smart_actions.length})
                  </h3>
                  <div className="space-y-1.5">
                    {detail.smart_actions.map((action) => (
                      <div
                        key={action.id}
                        className="group flex items-center justify-between gap-2 text-sm"
                      >
                        <label className="flex flex-1 cursor-pointer items-center gap-2 text-zinc-700">
                          <input
                            type="checkbox"
                            checked={action.completed}
                            onChange={() =>
                              void handleToggleSmartAction(action.id)
                            }
                            className="h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
                          />
                          <span
                            className={
                              action.completed
                                ? "text-zinc-400 line-through"
                                : ""
                            }
                          >
                            {action.text}
                          </span>
                        </label>
                        <button
                          type="button"
                          onClick={() => void handleRemoveSmartAction(action.id)}
                          aria-label={`Rimuovi azione ${action.text}`}
                          className="hidden rounded p-0.5 text-zinc-400 hover:text-red-600 group-hover:inline-flex"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                  <form
                    onSubmit={handleAddSmartAction}
                    className="flex gap-1.5 pt-1"
                  >
                    <input
                      type="text"
                      value={newActionText}
                      onChange={(e) => setNewActionText(e.target.value)}
                      placeholder="+ Aggiungi azione SMART..."
                      className="flex-1 rounded-md border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
                    />
                    {newActionText.trim() && (
                      <button
                        type="submit"
                        className="rounded-md bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800"
                      >
                        Aggiungi
                      </button>
                    )}
                  </form>
                </section>

                {/* Entità collegate */}
                <div
                  ref={linkedSectionRef}
                  className="space-y-5 border-t border-zinc-200 pt-5"
                >
                  {/* Attività collegate */}
                  <section className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                        <CheckSquare className="h-3.5 w-3.5" />
                        Attività collegate ({detail.completed_tasks_count}/
                        {detail.linked_tasks_count})
                      </h3>
                    </div>

                    <form
                      onSubmit={handleCreateLinkedTask}
                      className="flex gap-1.5"
                    >
                      <input
                        type="text"
                        value={newTaskTitle}
                        onChange={(e) => setNewTaskTitle(e.target.value)}
                        placeholder="+ Aggiungi attività collegata..."
                        className="flex-1 rounded-lg border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
                      />
                      {newTaskTitle.trim() && (
                        <button
                          type="submit"
                          disabled={createTask.isPending}
                          className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
                        >
                          Aggiungi
                        </button>
                      )}
                    </form>

                    {detail.linked_tasks.length === 0 ? (
                      <p className="text-xs text-zinc-400">
                        Nessuna attività collegata.
                      </p>
                    ) : (
                      <div className="divide-y divide-zinc-100 rounded-xl border border-zinc-200 bg-white">
                        {detail.linked_tasks.map((task) => {
                          const isDone = task.status === "done";
                          return (
                            <div
                              key={task.id}
                              className="flex items-center gap-2.5 px-3 py-2 text-xs hover:bg-zinc-50"
                            >
                              <input
                                type="checkbox"
                                checked={isDone}
                                aria-label={`Completa attività ${task.title}`}
                                onChange={() => void handleToggleLinkedTask(task)}
                                className="h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
                              />
                              <button
                                type="button"
                                onClick={() => setSelectedTask(task)}
                                className={`flex-1 text-left font-medium ${
                                  isDone
                                    ? "text-zinc-400 line-through"
                                    : "text-zinc-800 hover:text-zinc-950"
                                }`}
                              >
                                {task.title}
                              </button>
                              {task.project_name && (
                                <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] font-medium text-zinc-600">
                                  {task.project_name}
                                </span>
                              )}
                              {task.due_date && (
                                <span className="text-[10px] text-zinc-400">
                                  {task.due_date}
                                </span>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </section>

                  {/* Progetti collegati */}
                  <section className="space-y-2">
                    <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                      <FolderKanban className="h-3.5 w-3.5" />
                      Progetti collegati ({detail.linked_projects.length})
                    </h3>
                    {detail.linked_projects.length === 0 ? (
                      <p className="text-xs text-zinc-400">
                        Nessun progetto collegato.
                      </p>
                    ) : (
                      <div className="space-y-1.5">
                        {detail.linked_projects.map((p) => (
                          <div
                            key={p.id}
                            className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs"
                          >
                            <div className="flex items-center gap-2">
                              <span className="font-medium text-zinc-800">
                                {p.name}
                              </span>
                              {p.area_name && (
                                <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                                  {p.area_name}
                                </span>
                              )}
                            </div>
                            <div className="flex items-center gap-2">
                              <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-zinc-700">
                                {p.tasks_done}/{p.tasks_total}
                              </span>
                              {p.area_slug && (
                                <Link
                                  href={`/areas/${p.area_slug}`}
                                  className="text-zinc-400 hover:text-zinc-700"
                                  title={`Vai a ${p.area_name || "Area"}`}
                                >
                                  <ExternalLink className="h-3.5 w-3.5" />
                                </Link>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </section>

                  {/* Abitudini collegate */}
                  <section className="space-y-2">
                    <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                      <Repeat className="h-3.5 w-3.5" />
                      Abitudini collegate ({detail.linked_habits.length})
                    </h3>
                    {detail.linked_habits.length === 0 ? (
                      <p className="text-xs text-zinc-400">
                        Nessuna abitudine collegata.
                      </p>
                    ) : (
                      <div className="space-y-1.5">
                        {detail.linked_habits.map((h) => (
                          <Link
                            key={h.id}
                            href="/habits"
                            className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs hover:border-zinc-300"
                          >
                            <span className="font-medium text-zinc-800">
                              {h.title}
                            </span>
                            <div className="flex items-center gap-2">
                              <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700">
                                <Flame className="h-3 w-3" />
                                {h.current_streak}
                              </span>
                              <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                                {h.status}
                              </span>
                            </div>
                          </Link>
                        ))}
                      </div>
                    )}
                  </section>

                  {/* Tempo libero collegato */}
                  <section className="space-y-2">
                    <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                      <BookOpen className="h-3.5 w-3.5" />
                      Tempo libero collegato (
                      {detail.linked_leisure_items.length})
                    </h3>
                    {detail.linked_leisure_items.length === 0 ? (
                      <p className="text-xs text-zinc-400">
                        Nessun elemento collegato.
                      </p>
                    ) : (
                      <div className="space-y-1.5">
                        {detail.linked_leisure_items.map((item) => (
                          <Link
                            key={item.id}
                            href="/leisure"
                            className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs hover:border-zinc-300"
                          >
                            <span className="font-medium text-zinc-800">
                              {item.title}
                            </span>
                            <div className="flex items-center gap-2">
                              <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                                {item.category}
                              </span>
                              <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                                {item.status}
                              </span>
                            </div>
                          </Link>
                        ))}
                      </div>
                    )}
                  </section>

                  {/* Note Wiki collegate */}
                  <LinkedWikiNotesSection
                    entityType="goal"
                    entityId={detail.id}
                    defaultNoteTitle={detail.title}
                  />
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {selectedTask && (
        <TaskDetailDrawer
          task={selectedTask}
          onClose={() => setSelectedTask(null)}
        />
      )}
    </>
  );
}
