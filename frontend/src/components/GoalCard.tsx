"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowDown,
  ArrowUp,
  Calendar,
  CheckSquare,
  ChevronDown,
  Edit2,
  FolderKanban,
  MessageSquareText,
  Repeat,
  Sparkles,
  Star,
  Target,
  Trash2,
} from "lucide-react";
import {
  GOAL_STATUS_META,
  GOAL_STATUS_ORDER,
  resolveGoalWikilinkHref,
} from "@/lib/goalUtils";
import { useDeleteGoal, useUpdateGoal, useWikiTree } from "@/lib/hooks";
import type { GoalOut, GoalStatus } from "@/lib/types";
import { MarkdownViewer } from "./markdown/MarkdownViewer";
import { GoalProgressControl } from "./GoalProgressControl";
import { SmartActionsEditor } from "./goals/SmartActionsEditor";
import { useToast } from "./Providers";

interface GoalCardProps {
  goal: GoalOut;
  onEdit?: (goal: GoalOut) => void;
  onOpenDetail?: (
    goal: GoalOut,
    initialSection?: "overview" | "linked"
  ) => void;
  onMoveUp?: () => void;
  onMoveDown?: () => void;
  compact?: boolean;
}

export function GoalCard({
  goal,
  onEdit,
  onOpenDetail,
  onMoveUp,
  onMoveDown,
  compact = false,
}: GoalCardProps) {
  const router = useRouter();
  const [statusMenuOpen, setStatusMenuOpen] = useState(false);
  const statusMenuRef = useRef<HTMLDivElement>(null);
  const updateGoal = useUpdateGoal();

  useEffect(() => {
    if (!statusMenuOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (
        statusMenuRef.current &&
        !statusMenuRef.current.contains(e.target as Node)
      ) {
        setStatusMenuOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setStatusMenuOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [statusMenuOpen]);
  const deleteGoal = useDeleteGoal();
  const { data: wikiTree } = useWikiTree();
  const { showToast } = useToast();

  const isHabit = goal.goal_type === "habit";
  const statusMeta = GOAL_STATUS_META[goal.status] ?? GOAL_STATUS_META.active;
  const wikiNotes = wikiTree?.notes ?? [];

  const todayIso = new Date().toISOString().slice(0, 10);
  const isOverdue =
    Boolean(goal.deadline) &&
    goal.status === "active" &&
    goal.deadline! < todayIso;

  const handleChangeStatus = async (nextStatus: GoalStatus) => {
    setStatusMenuOpen(false);
    if (nextStatus === goal.status) return;
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { status: nextStatus },
      });
    } catch {
      showToast("Errore nell'aggiornamento stato", "error");
    }
  };

  const handleToggleDomino = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { is_domino: !goal.is_domino },
      });
      showToast(
        !goal.is_domino
          ? "Impostato come Tessera del domino"
          : "Tessera del domino rimossa",
        "success"
      );
    } catch {
      showToast("Errore nell'aggiornamento Tessera del domino", "error");
    }
  };

  const handleDelete = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await deleteGoal.mutateAsync(goal.id);
      showToast("Obiettivo eliminato", "info");
    } catch {
      showToast("Errore durante l'eliminazione", "error");
    }
  };

  const handleOpenOverview = () => {
    onOpenDetail?.(goal, "overview");
  };

  const handleOpenLinked = (e: React.MouseEvent) => {
    e.stopPropagation();
    onOpenDetail?.(goal, "linked");
  };

  return (
    <div
      onClick={onOpenDetail ? handleOpenOverview : undefined}
      className={`rounded-xl border border-zinc-200 bg-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] transition-colors ${
        onOpenDetail ? "cursor-pointer hover:border-zinc-300" : ""
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                isHabit
                  ? "bg-teal-50 text-teal-700"
                  : "bg-indigo-50 text-indigo-700"
              }`}
            >
              {isHabit ? (
                <Repeat className="h-3 w-3" />
              ) : (
                <Target className="h-3 w-3" />
              )}
              {isHabit ? "Abitudine" : "Traguardo"}
            </span>

            {goal.is_domino && (
              <span className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                <Star className="h-3 w-3 fill-amber-500 text-amber-600" />
                Tessera del domino
              </span>
            )}

            {goal.quarter_number && (
              <span className="rounded-md bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-700">
                Q{goal.quarter_number}
              </span>
            )}

            {goal.area_name && (
              <span className="rounded-md bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600">
                {goal.area_name}
              </span>
            )}

            {/* Status badge + quick inline switcher */}
            <div
              ref={statusMenuRef}
              className="relative"
              onClick={(e) => e.stopPropagation()}
            >
              <button
                type="button"
                aria-label="Cambia stato obiettivo"
                aria-expanded={statusMenuOpen}
                onClick={() => setStatusMenuOpen((prev) => !prev)}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold transition-opacity hover:opacity-85 ${statusMeta.badgeClass}`}
              >
                <span>{statusMeta.label}</span>
                {!compact && <ChevronDown className="h-3 w-3 opacity-70" />}
              </button>

              {statusMenuOpen && (
                <div
                  role="menu"
                  aria-label="Seleziona stato"
                  className="absolute left-0 top-full z-20 mt-1 w-36 rounded-lg border border-zinc-200 bg-white p-1 shadow-lg"
                >
                  {GOAL_STATUS_ORDER.map((s) => {
                    const meta = GOAL_STATUS_META[s];
                    return (
                      <button
                        key={s}
                        type="button"
                        role="menuitem"
                        onClick={() => void handleChangeStatus(s)}
                        className={`flex w-full items-center justify-between rounded-md px-2 py-1 text-left text-xs font-medium transition-colors hover:bg-zinc-100 ${
                          s === goal.status ? "bg-zinc-50 font-semibold" : ""
                        }`}
                      >
                        <span className={meta.accentClass}>{meta.label}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {goal.deadline && (
              <span
                className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ${
                  isOverdue
                    ? "bg-rose-50 text-rose-700"
                    : "bg-zinc-100 text-zinc-600"
                }`}
              >
                <Calendar className="h-3 w-3" />
                {goal.deadline}
              </span>
            )}
          </div>

          <h3 className="text-sm font-semibold text-zinc-900">{goal.title}</h3>

          {!compact && goal.description && (
            <div onClick={(e) => e.stopPropagation()}>
              <MarkdownViewer
                value={goal.description}
                density="compact"
                maxLines={4}
                onOpenWikilink={(target) =>
                  router.push(resolveGoalWikilinkHref(target, wikiNotes))
                }
              />
            </div>
          )}

          {!compact && (goal.expected_outcome || goal.outcome_notes) && (
            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
              {goal.expected_outcome && (
                <span className="inline-flex items-center gap-1 rounded-md bg-indigo-50/70 px-2 py-0.5 text-[10px] font-medium text-indigo-700">
                  <Sparkles className="h-2.5 w-2.5" />
                  Risultato atteso
                </span>
              )}
              {goal.outcome_notes && (
                <span className="inline-flex items-center gap-1 rounded-md bg-amber-50/80 px-2 py-0.5 text-[10px] font-medium text-amber-800">
                  <MessageSquareText className="h-2.5 w-2.5" />
                  Considerazioni finali
                </span>
              )}
            </div>
          )}
        </div>

        {!compact && (
          <div
            className="flex shrink-0 items-center gap-1"
            onClick={(e) => e.stopPropagation()}
          >
            {onMoveUp && (
              <button
                type="button"
                onClick={onMoveUp}
                aria-label="Sposta su"
                title="Sposta su"
                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
              >
                <ArrowUp className="h-3.5 w-3.5" />
              </button>
            )}
            {onMoveDown && (
              <button
                type="button"
                onClick={onMoveDown}
                aria-label="Sposta giù"
                title="Sposta giù"
                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
              >
                <ArrowDown className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              type="button"
              onClick={handleToggleDomino}
              aria-label={
                goal.is_domino
                  ? "Rimuovi Tessera del domino"
                  : "Imposta come Tessera del domino"
              }
              title="Tessera del domino"
              className={`rounded-md p-1.5 transition-colors ${
                goal.is_domino
                  ? "text-amber-500 hover:bg-amber-50"
                  : "text-zinc-400 hover:bg-zinc-100 hover:text-amber-500"
              }`}
            >
              <Star
                className={`h-3.5 w-3.5 ${
                  goal.is_domino ? "fill-amber-400" : ""
                }`}
              />
            </button>
            {onEdit && (
              <button
                type="button"
                onClick={() => onEdit(goal)}
                aria-label="Modifica obiettivo"
                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
              >
                <Edit2 className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              type="button"
              onClick={handleDelete}
              aria-label="Elimina obiettivo"
              className="rounded-md p-1.5 text-zinc-400 hover:bg-red-50 hover:text-red-600"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* Progress Bar */}
      <GoalProgressControl goal={goal} className="mt-3" />

      {/* SMART Actions */}
      <div className="mt-3 border-t border-zinc-100 pt-3">
        <SmartActionsEditor
          goalId={goal.id}
          actions={goal.smart_actions}
          compact={compact}
        />
      </div>

      {/* Linked Counts */}
      <div className="mt-3 flex items-center gap-3 border-t border-zinc-100 pt-2.5 text-[11px] text-zinc-500">
        {onOpenDetail ? (
          <>
            <button
              type="button"
              onClick={handleOpenLinked}
              title="Visualizza progetti e attività collegate"
              className="inline-flex items-center gap-1 rounded px-1 py-0.5 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
            >
              <FolderKanban className="h-3 w-3 text-zinc-400" />
              {goal.linked_projects_count} progetti
            </button>
            <button
              type="button"
              onClick={handleOpenLinked}
              title="Visualizza progetti e attività collegate"
              className="inline-flex items-center gap-1 rounded px-1 py-0.5 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
            >
              <CheckSquare className="h-3 w-3 text-zinc-400" />
              {goal.completed_tasks_count}/{goal.linked_tasks_count} attività
            </button>
          </>
        ) : (
          <>
            <span className="inline-flex items-center gap-1">
              <FolderKanban className="h-3 w-3 text-zinc-400" />
              {goal.linked_projects_count} progetti
            </span>
            <span className="inline-flex items-center gap-1">
              <CheckSquare className="h-3 w-3 text-zinc-400" />
              {goal.completed_tasks_count}/{goal.linked_tasks_count} attività
            </span>
          </>
        )}
      </div>
    </div>
  );
}
