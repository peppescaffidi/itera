"use client";

import React, { useState } from "react";
import {
  Calendar,
  CalendarClock,
  Check,
  Clock,
  Flag,
  Folder,
  Hourglass,
  MapPin,
  Repeat,
  Sparkles,
  Sun,
  Target,
  Trash2,
} from "lucide-react";
import {
  formatDueDateItalian,
  formatMinutes,
  getTodayISO,
  getTomorrowISO,
  isOverdue,
} from "@/lib/date";
import { extensions } from "@/lib/extensions";
import { useCompleteTask, useDeleteTask, useUpdateTask } from "@/lib/hooks";
import type { Priority, TaskOut } from "@/lib/types";
import { HabitIcon } from "./HabitIcon";
import { useToast } from "./Providers";

interface TaskRowProps {
  task: TaskOut;
  onSelect: (task: TaskOut) => void;
  draggable?: boolean;
  onDragStart?: (e: React.DragEvent<HTMLDivElement>, task: TaskOut) => void;
  onDragEnd?: (e: React.DragEvent<HTMLDivElement>) => void;
  extraSlot?: React.ReactNode;
}

const PRIORITY_CHECKBOX: Record<Priority, string> = {
  1: "border-red-500 hover:bg-red-50 text-red-600",
  2: "border-amber-500 hover:bg-amber-50 text-amber-600",
  3: "border-blue-500 hover:bg-blue-50 text-blue-600",
  4: "border-zinc-300 hover:bg-zinc-100 text-zinc-500",
};

const PRIORITY_BADGE: Record<Priority, string> = {
  1: "text-red-600",
  2: "text-amber-600",
  3: "text-blue-600",
  4: "text-zinc-400",
};

export function TaskRow({
  task,
  onSelect,
  draggable,
  onDragStart,
  onDragEnd,
  extraSlot,
}: TaskRowProps) {
  const completeTask = useCompleteTask();
  const updateTask = useUpdateTask();
  const deleteTask = useDeleteTask();
  const { showToast } = useToast();
  const [obsoleteNextTaskId, setObsoleteNextTaskId] = useState<string | null>(
    null
  );

  const isDone = task.status === "done";
  const overdue = isOverdue(task.due_date, task.status);
  const ExtraBadge = extensions.TaskRowExtraBadge;

  const handleToggleComplete = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const updated = await completeTask.mutateAsync(task.id);
      if (updated?.obsolete_next_task_id) {
        setObsoleteNextTaskId(updated.obsolete_next_task_id);
      } else {
        setObsoleteNextTaskId(null);
      }
    } catch {
      showToast("Impossibile aggiornare lo stato dell'attività", "error");
    }
  };

  const handleDeleteObsoleteNext = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!obsoleteNextTaskId) return;
    try {
      await deleteTask.mutateAsync(obsoleteNextTaskId);
      setObsoleteNextTaskId(null);
    } catch {
      showToast("Errore durante l'eliminazione", "error");
    }
  };

  const handleDismissObsoleteNext = (e: React.MouseEvent) => {
    e.stopPropagation();
    setObsoleteNextTaskId(null);
  };

  const handleReschedule = async (
    e: React.MouseEvent,
    due_date: string
  ) => {
    e.stopPropagation();
    try {
      await updateTask.mutateAsync({
        id: task.id,
        data: {
          due_date,
          status: task.status === "inbox" ? "active" : task.status,
        },
      });
    } catch {
      showToast("Errore nella ripianificazione", "error");
    }
  };

  const handleCyclePriority = async (e: React.MouseEvent) => {
    e.stopPropagation();
    const nextPriority = ((task.priority % 4) + 1) as Priority;
    try {
      await updateTask.mutateAsync({
        id: task.id,
        data: { priority: nextPriority },
      });
    } catch {
      showToast("Errore nel cambio priorità", "error");
    }
  };

  const handleMoveStatus = async (
    e: React.MouseEvent,
    status: "waiting_for" | "someday_maybe"
  ) => {
    e.stopPropagation();
    try {
      await updateTask.mutateAsync({
        id: task.id,
        data: { status },
      });
    } catch {
      showToast("Errore nello spostamento", "error");
    }
  };

  const handleDelete = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await deleteTask.mutateAsync(task.id);
    } catch {
      showToast("Errore durante l'eliminazione", "error");
    }
  };

  const projectLabel = [task.area_name, task.project_name]
    .filter(Boolean)
    .join(" / ");

  return (
    <div
      onClick={() => onSelect(task)}
      draggable={draggable}
      onDragStart={onDragStart ? (e) => onDragStart(e, task) : undefined}
      onDragEnd={onDragEnd}
      className="group flex cursor-pointer items-start gap-3 rounded-xl border border-transparent bg-white px-3.5 py-2.5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] ring-1 ring-zinc-200/70 transition-all hover:ring-zinc-300"
    >
      {/* Priority Checkbox */}
      <button
        type="button"
        onClick={handleToggleComplete}
        aria-label={isDone ? "Riapri attività" : "Completa attività"}
        disabled={completeTask.isPending}
        className={`mt-0.5 flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-full border-2 transition-colors ${
          isDone
            ? "border-emerald-500 bg-emerald-500 text-white"
            : PRIORITY_CHECKBOX[task.priority]
        }`}
      >
        {isDone && <Check className="h-3 w-3 stroke-[3]" />}
      </button>

      {/* Main Content */}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span
            className={`text-sm font-medium leading-snug ${
              isDone ? "text-zinc-400 line-through" : "text-zinc-900"
            }`}
          >
            {task.title}
          </span>
          {task.priority < 4 && (
            <span
              className={`inline-flex items-center text-[11px] font-semibold ${
                PRIORITY_BADGE[task.priority]
              }`}
              title={`Priorità P${task.priority}`}
            >
              P{task.priority}
            </span>
          )}
        </div>

        {/* Metadata Chips */}
        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
          {task.due_date && (
            <span
              data-testid="task-due-badge"
              className={`inline-flex items-center gap-1 font-medium ${
                overdue ? "text-red-600" : "text-emerald-700"
              }`}
            >
              <Calendar className="h-3 w-3" />
              {formatDueDateItalian(task.due_date, task.due_time)}
            </span>
          )}

          {task.recurrence_rule && (
            <span
              data-testid="task-recurrence-badge"
              title={task.recurrence_rule.label ?? undefined}
              className="inline-flex items-center gap-1 rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] font-medium text-indigo-700"
            >
              <Repeat className="h-3 w-3" />
              {task.recurrence_rule.label || "Ricorrente"}
            </span>
          )}

          {projectLabel && (
            <span className="inline-flex items-center gap-1 rounded bg-zinc-100 px-1.5 py-0.5 text-[11px] font-medium text-zinc-600">
              <Folder className="h-3 w-3 text-zinc-400" />
              {projectLabel}
            </span>
          )}

          {task.estimated_minutes && (
            <span className="inline-flex items-center gap-1 rounded bg-zinc-100 px-1.5 py-0.5 text-[11px] text-zinc-600">
              <Clock className="h-3 w-3 text-zinc-400" />
              {formatMinutes(task.estimated_minutes)}
            </span>
          )}

          {task.status === "waiting_for" && (
            <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-700">
              <Hourglass className="h-3 w-3" />
              In attesa
            </span>
          )}

          {task.status === "someday_maybe" && (
            <span className="inline-flex items-center gap-1 rounded bg-purple-50 px-1.5 py-0.5 text-[11px] font-medium text-purple-700">
              <Sparkles className="h-3 w-3" />
              Someday Maybe
            </span>
          )}

          {task.goal_title && (
            <span className="inline-flex items-center gap-1 rounded bg-rose-50 px-1.5 py-0.5 text-[11px] font-medium text-rose-700">
              <Target className="h-3 w-3" />
              {task.goal_title}
            </span>
          )}

          {task.habit_title && (
            <span
              data-testid="task-habit-badge"
              className="inline-flex items-center gap-1 rounded bg-orange-50 px-1.5 py-0.5 text-[11px] font-medium text-orange-800"
            >
              <HabitIcon
                name={task.habit_icon ?? "flame"}
                className="h-3 w-3"
                style={
                  task.habit_color ? { color: task.habit_color } : undefined
                }
              />
              {task.habit_title}
            </span>
          )}

          {task.resolved_location && (
            <span
              data-testid="task-location-badge"
              className="inline-flex items-center gap-1 rounded bg-fuchsia-50 px-1.5 py-0.5 text-[11px] font-medium text-fuchsia-800"
            >
              <MapPin className="h-3 w-3 text-fuchsia-600" />
              <span
                className="inline-flex h-3.5 min-w-3.5 items-center justify-center rounded-full px-1 text-[9px] font-bold text-white"
                style={{
                  backgroundColor: task.resolved_location.color || "#ec4899",
                }}
              >
                {task.resolved_location.monogram}
              </span>
              <span className="max-w-[140px] truncate">
                {task.resolved_location.label}
              </span>
            </span>
          )}

          {ExtraBadge && <ExtraBadge task={task} />}
        </div>

        {extraSlot && (
          <div onClick={(e) => e.stopPropagation()} className="mt-1.5">
            {extraSlot}
          </div>
        )}

        {obsoleteNextTaskId && (
          <div
            onClick={(e) => e.stopPropagation()}
            className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900"
          >
            <span>Occorrenza successiva presente</span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleDeleteObsoleteNext}
                disabled={deleteTask.isPending}
                className="rounded bg-amber-600 px-2 py-0.5 font-medium text-white hover:bg-amber-700 disabled:opacity-50"
              >
                Elimina
              </button>
              <button
                type="button"
                onClick={handleDismissObsoleteNext}
                className="rounded px-2 py-0.5 font-medium text-amber-800 hover:bg-amber-100"
              >
                Ignora
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Quick Hover Actions */}
      <div className="flex shrink-0 items-center gap-0.5 opacity-100 transition-opacity sm:opacity-0 sm:group-hover:opacity-100">
        {!isDone && (
          <>
            <button
              type="button"
              onClick={(e) => handleReschedule(e, getTodayISO())}
              title="Ripianifica a oggi"
              aria-label="Ripianifica a oggi"
              className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-emerald-600"
            >
              <Sun className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={(e) => handleReschedule(e, getTomorrowISO())}
              title="Ripianifica a domani"
              aria-label="Ripianifica a domani"
              className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-blue-600"
            >
              <CalendarClock className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleCyclePriority}
              title="Cambia priorità"
              aria-label="Cambia priorità"
              className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-amber-600"
            >
              <Flag className="h-3.5 w-3.5" />
            </button>
            {task.status !== "waiting_for" && (
              <button
                type="button"
                onClick={(e) => handleMoveStatus(e, "waiting_for")}
                title="Sposta in Attesa"
                aria-label="Sposta in Attesa"
                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-amber-700"
              >
                <Hourglass className="h-3.5 w-3.5" />
              </button>
            )}
            {task.status !== "someday_maybe" && (
              <button
                type="button"
                onClick={(e) => handleMoveStatus(e, "someday_maybe")}
                title="Sposta in Someday Maybe"
                aria-label="Sposta in Someday Maybe"
                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-purple-600"
              >
                <Sparkles className="h-3.5 w-3.5" />
              </button>
            )}
          </>
        )}
        <button
          type="button"
          onClick={handleDelete}
          title="Elimina attività"
          aria-label="Elimina attività"
          className="rounded-md p-1.5 text-zinc-400 hover:bg-red-50 hover:text-red-600"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
