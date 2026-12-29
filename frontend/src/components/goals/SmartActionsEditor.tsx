"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Link2,
  Plus,
  X,
} from "lucide-react";
import { isSmartActionStale } from "@/lib/goalUtils";
import { useLinkSmartActionToTask, useUpdateGoal } from "@/lib/hooks";
import type { SmartActionItem } from "@/lib/types";
import { useToast } from "../Providers";

interface SmartActionsEditorProps {
  goalId: string;
  actions: SmartActionItem[];
  compact?: boolean;
}

export function SmartActionsEditor({
  goalId,
  actions,
  compact = false,
}: SmartActionsEditorProps) {
  const [newText, setNewText] = useState("");
  const [newDueDate, setNewDueDate] = useState("");
  const [newHours, setNewHours] = useState("");
  const [showAddDetails, setShowAddDetails] = useState(false);

  const updateGoal = useUpdateGoal();
  const linkTask = useLinkSmartActionToTask();
  const { showToast } = useToast();

  const completedCount = actions.filter((a) => a.completed).length;

  const persistActions = async (updated: SmartActionItem[]) => {
    try {
      await updateGoal.mutateAsync({
        id: goalId,
        data: { smart_actions: updated },
      });
    } catch {
      showToast("Errore nell'aggiornamento azione SMART", "error");
    }
  };

  const handleToggleCompleted = (actionId: string) => {
    const now = new Date().toISOString();
    const updated = actions.map((a) =>
      a.id === actionId
        ? { ...a, completed: !a.completed, updated_at: now }
        : a
    );
    void persistActions(updated);
  };

  const handleToggleSmartCheck = (
    actionId: string,
    field: "is_specific_measurable" | "is_realistic"
  ) => {
    const now = new Date().toISOString();
    const updated = actions.map((a) =>
      a.id === actionId ? { ...a, [field]: !a[field], updated_at: now } : a
    );
    void persistActions(updated);
  };

  const handleUpdateField = (
    actionId: string,
    patch: Partial<SmartActionItem>
  ) => {
    const now = new Date().toISOString();
    const updated = actions.map((a) =>
      a.id === actionId ? { ...a, ...patch, updated_at: now } : a
    );
    void persistActions(updated);
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newText.trim()) return;
    const now = new Date().toISOString();
    const parsedHours = newHours.trim() ? Number(newHours) : null;
    const safeHours =
      parsedHours !== null && Number.isFinite(parsedHours) && parsedHours >= 0
        ? parsedHours
        : null;

    const updated: SmartActionItem[] = [
      ...actions,
      {
        id: `sa-${Date.now()}`,
        text: newText.trim(),
        completed: false,
        due_date: newDueDate || null,
        estimated_hours: safeHours,
        is_specific_measurable: true,
        is_realistic: true,
        created_at: now,
        updated_at: now,
      },
    ];
    await persistActions(updated);
    setNewText("");
    setNewDueDate("");
    setNewHours("");
    setShowAddDetails(false);
  };

  const handleRemove = (actionId: string) => {
    const updated = actions.filter((a) => a.id !== actionId);
    void persistActions(updated);
  };

  const handleLinkTask = async (actionId: string) => {
    try {
      await linkTask.mutateAsync({ goalId, actionId });
      showToast("Task GTD collegato all'azione SMART", "success");
    } catch {
      showToast("Errore nel collegamento al Task", "error");
    }
  };

  return (
    <div className="space-y-2" onClick={(e) => e.stopPropagation()}>
      <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
        Azioni SMART ({completedCount}/{actions.length})
      </div>

      <div className="space-y-1.5">
        {actions.map((action) => {
          const stale = isSmartActionStale(action);
          const missingSmart =
            !action.completed &&
            (action.is_specific_measurable === false ||
              action.is_realistic === false);

          return (
            <div
              key={action.id}
              className={`group rounded-lg border px-2.5 py-1.5 text-xs transition-colors ${
                stale || missingSmart
                  ? "border-amber-200 bg-amber-50/40"
                  : "border-zinc-100 bg-zinc-50/50"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <label className="flex flex-1 cursor-pointer items-start gap-2 text-zinc-700">
                  <input
                    type="checkbox"
                    checked={action.completed}
                    onChange={() => handleToggleCompleted(action.id)}
                    className="mt-0.5 h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
                  />
                  <span
                    className={`leading-snug ${
                      action.completed ? "text-zinc-400 line-through" : ""
                    }`}
                  >
                    {action.text}
                  </span>
                </label>

                <div className="flex shrink-0 items-center gap-1">
                  {action.linked_task_id ? (
                    <span
                      title="Sincronizzata con Task GTD"
                      className="inline-flex items-center gap-1 rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200/80"
                    >
                      <Link2 className="h-2.5 w-2.5" />
                      Task collegato
                    </span>
                  ) : (
                    !compact && (
                      <button
                        type="button"
                        onClick={() => void handleLinkTask(action.id)}
                        disabled={linkTask.isPending}
                        className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-white px-1.5 py-0.5 text-[10px] font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-50"
                      >
                        <Plus className="h-2.5 w-2.5" />
                        Crea Task
                      </button>
                    )
                  )}

                  {!compact && (
                    <button
                      type="button"
                      onClick={() => handleRemove(action.id)}
                      aria-label={`Rimuovi azione ${action.text}`}
                      className="hidden rounded p-0.5 text-zinc-400 hover:text-red-600 group-hover:inline-flex"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </div>

              {!compact && (
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5 pl-5 text-[10px]">
                  <label className="inline-flex items-center gap-1 text-zinc-500">
                    <Calendar className="h-2.5 w-2.5" />
                    <input
                      type="date"
                      aria-label={`Scadenza ${action.text}`}
                      value={action.due_date ?? ""}
                      onChange={(e) =>
                        handleUpdateField(action.id, {
                          due_date: e.target.value || null,
                        })
                      }
                      className="rounded border border-zinc-200 bg-white px-1 py-0.5 text-[10px] text-zinc-700"
                    />
                  </label>

                  <label className="inline-flex items-center gap-1 text-zinc-500">
                    <Clock className="h-2.5 w-2.5" />
                    <input
                      type="number"
                      min={0}
                      step={0.5}
                      aria-label={`Ore stimate ${action.text}`}
                      value={action.estimated_hours ?? ""}
                      onChange={(e) => {
                        const val = e.target.value;
                        handleUpdateField(action.id, {
                          estimated_hours: val === "" ? null : Number(val),
                        });
                      }}
                      placeholder="Ore"
                      className="w-12 rounded border border-zinc-200 bg-white px-1 py-0.5 text-[10px] text-zinc-700"
                    />
                    <span>h</span>
                  </label>

                  <button
                    type="button"
                    onClick={() =>
                      handleToggleSmartCheck(
                        action.id,
                        "is_specific_measurable"
                      )
                    }
                    className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-medium ${
                      action.is_specific_measurable !== false
                        ? "bg-sky-50 text-sky-700"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    <CheckCircle2 className="h-2.5 w-2.5" />
                    Specifica & Misurabile
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      handleToggleSmartCheck(action.id, "is_realistic")
                    }
                    className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-medium ${
                      action.is_realistic !== false
                        ? "bg-sky-50 text-sky-700"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    <CheckCircle2 className="h-2.5 w-2.5" />
                    Realistica
                  </button>

                  {stale && (
                    <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-800">
                      <AlertTriangle className="h-2.5 w-2.5" />
                      Ferma &gt;14 gg
                    </span>
                  )}

                  {missingSmart && !stale && (
                    <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-800">
                      <AlertTriangle className="h-2.5 w-2.5" />
                      Verifica SMART
                    </span>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {!compact && (
        <form onSubmit={handleAdd} className="space-y-1.5 pt-1">
          <div className="flex gap-1.5">
            <input
              type="text"
              value={newText}
              onFocus={() => setShowAddDetails(true)}
              onChange={(e) => setNewText(e.target.value)}
              placeholder="+ Aggiungi azione SMART..."
              className="flex-1 rounded-md border border-zinc-200 px-2 py-1 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
            />
            {newText.trim() && (
              <button
                type="submit"
                className="rounded-md bg-zinc-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-zinc-800"
              >
                Aggiungi
              </button>
            )}
          </div>
          {showAddDetails && newText.trim() && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
              <label className="inline-flex items-center gap-1">
                Scadenza:
                <input
                  type="date"
                  value={newDueDate}
                  onChange={(e) => setNewDueDate(e.target.value)}
                  className="rounded border border-zinc-200 px-1.5 py-0.5 text-zinc-700"
                />
              </label>
              <label className="inline-flex items-center gap-1">
                Ore stimate:
                <input
                  type="number"
                  min={0}
                  step={0.5}
                  value={newHours}
                  onChange={(e) => setNewHours(e.target.value)}
                  placeholder="es. 2"
                  className="w-14 rounded border border-zinc-200 px-1.5 py-0.5 text-zinc-700"
                />
              </label>
            </div>
          )}
        </form>
      )}
    </div>
  );
}
