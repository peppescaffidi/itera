"use client";

import React, { useState } from "react";
import {
  CheckSquare,
  Edit2,
  FolderKanban,
  Minus,
  Plus,
  Repeat,
  Target,
  Trash2,
  X,
} from "lucide-react";
import { useDeleteGoal, useUpdateGoal } from "@/lib/hooks";
import type { GoalOut, SmartActionItem } from "@/lib/types";
import { useToast } from "./Providers";

interface GoalCardProps {
  goal: GoalOut;
  onEdit?: (goal: GoalOut) => void;
  compact?: boolean;
}

export function GoalCard({ goal, onEdit, compact = false }: GoalCardProps) {
  const [newActionText, setNewActionText] = useState("");
  const updateGoal = useUpdateGoal();
  const deleteGoal = useDeleteGoal();
  const { showToast } = useToast();

  const isHabit = goal.goal_type === "habit";
  const hasTarget = goal.target_value !== null && goal.target_value > 0;
  const pct = hasTarget
    ? Math.min(100, Math.round((goal.current_value / goal.target_value!) * 100))
    : 0;

  const handleStepProgress = async (delta: number) => {
    const nextVal = Math.max(0, goal.current_value + delta);
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { current_value: nextVal },
      });
    } catch {
      showToast("Errore nell'aggiornamento progresso", "error");
    }
  };

  const handleToggleSmartAction = async (actionId: string) => {
    const updated: SmartActionItem[] = goal.smart_actions.map((a) =>
      a.id === actionId ? { ...a, completed: !a.completed } : a
    );
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { smart_actions: updated },
      });
    } catch {
      showToast("Errore nell'aggiornamento azione SMART", "error");
    }
  };

  const handleAddSmartAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newActionText.trim()) return;
    const updated: SmartActionItem[] = [
      ...goal.smart_actions,
      {
        id: `sa-${Date.now()}`,
        text: newActionText.trim(),
        completed: false,
      },
    ];
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { smart_actions: updated },
      });
      setNewActionText("");
    } catch {
      showToast("Errore nell'aggiunta azione SMART", "error");
    }
  };

  const handleRemoveSmartAction = async (actionId: string) => {
    const updated = goal.smart_actions.filter((a) => a.id !== actionId);
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { smart_actions: updated },
      });
    } catch {
      showToast("Errore nella rimozione azione SMART", "error");
    }
  };

  const handleDelete = async () => {
    try {
      await deleteGoal.mutateAsync(goal.id);
      showToast("Obiettivo eliminato", "info");
    } catch {
      showToast("Errore durante l'eliminazione", "error");
    }
  };

  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1">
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

            {goal.status === "completed" && (
              <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                Completato
              </span>
            )}
          </div>

          <h3 className="text-sm font-semibold text-zinc-900">{goal.title}</h3>
          {!compact && goal.description && (
            <p className="text-xs text-zinc-500">{goal.description}</p>
          )}
        </div>

        {!compact && (
          <div className="flex shrink-0 items-center gap-1">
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
      {hasTarget && (
        <div className="mt-3 space-y-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-zinc-600">
              Progresso: {goal.current_value} / {goal.target_value}{" "}
              {goal.unit || ""} ({pct}%)
            </span>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => handleStepProgress(-1)}
                aria-label="Diminuisci progresso"
                className="rounded border border-zinc-200 p-0.5 text-zinc-600 hover:bg-zinc-100"
              >
                <Minus className="h-3 w-3" />
              </button>
              <button
                type="button"
                onClick={() => handleStepProgress(1)}
                aria-label="Aumenta progresso"
                className="rounded border border-zinc-200 p-0.5 text-zinc-600 hover:bg-zinc-100"
              >
                <Plus className="h-3 w-3" />
              </button>
            </div>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
            <div
              className="h-full rounded-full bg-zinc-900 transition-all"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      )}

      {/* SMART Actions */}
      <div className="mt-3 space-y-1.5 border-t border-zinc-100 pt-3">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          Azioni SMART ({goal.smart_actions.filter((a) => a.completed).length}/
          {goal.smart_actions.length})
        </div>

        {goal.smart_actions.map((action) => (
          <div
            key={action.id}
            className="group flex items-center justify-between gap-2 text-xs"
          >
            <label className="flex flex-1 cursor-pointer items-center gap-2 text-zinc-700">
              <input
                type="checkbox"
                checked={action.completed}
                onChange={() => handleToggleSmartAction(action.id)}
                className="h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
              />
              <span
                className={
                  action.completed ? "text-zinc-400 line-through" : ""
                }
              >
                {action.text}
              </span>
            </label>
            {!compact && (
              <button
                type="button"
                onClick={() => handleRemoveSmartAction(action.id)}
                aria-label={`Rimuovi azione ${action.text}`}
                className="hidden rounded p-0.5 text-zinc-400 hover:text-red-600 group-hover:inline-flex"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>
        ))}

        {!compact && (
          <form onSubmit={handleAddSmartAction} className="flex gap-1.5 pt-1">
            <input
              type="text"
              value={newActionText}
              onChange={(e) => setNewActionText(e.target.value)}
              placeholder="+ Aggiungi azione SMART..."
              className="flex-1 rounded-md border border-zinc-200 px-2 py-1 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
            />
            {newActionText.trim() && (
              <button
                type="submit"
                className="rounded-md bg-zinc-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-zinc-800"
              >
                Aggiungi
              </button>
            )}
          </form>
        )}
      </div>

      {/* Linked Counts */}
      <div className="mt-3 flex items-center gap-3 border-t border-zinc-100 pt-2.5 text-[11px] text-zinc-500">
        <span className="inline-flex items-center gap-1">
          <FolderKanban className="h-3 w-3 text-zinc-400" />
          {goal.linked_projects_count} progetti
        </span>
        <span className="inline-flex items-center gap-1">
          <CheckSquare className="h-3 w-3 text-zinc-400" />
          {goal.completed_tasks_count}/{goal.linked_tasks_count} attività
        </span>
      </div>
    </div>
  );
}
