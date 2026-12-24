"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Calendar, CalendarArrowUp, List, MapPin, Search } from "lucide-react";
import {
  formatDayHeadingItalian,
  getTodayISO,
  isOverdue,
} from "@/lib/date";
import { useAreas, useTasks, useUpdateTask } from "@/lib/hooks";
import type {
  AreaWithProjects,
  Priority,
  QuickAddContext,
  TaskOut,
  TaskQueryParams,
} from "@/lib/types";
import { sortTasks } from "@/utils/task-utils";
import { MissionMapView } from "./MissionMapView";
import { useToast } from "./Providers";
import { QuickAddBar } from "./QuickAddBar";
import { TaskDetailDrawer } from "./TaskDetailDrawer";
import { TaskRow } from "./TaskRow";
import { TimelineCalendarView, getWeekRange } from "./TimelineCalendarView";

type ViewMode = "list" | "calendar" | "map";
const EMPTY_AREAS: AreaWithProjects[] = [];

interface TaskViewPageProps {
  title: string;
  subtitle?: string;
  icon?: React.ReactNode;
  queryParams: TaskQueryParams;
  mode?: "default" | "today" | "upcoming";
  quickAddPlaceholder?: string;
  emptyMessage?: string;
  showQuickAdd?: boolean;
  topSlot?: React.ReactNode;
  renderTaskExtra?: (task: TaskOut) => React.ReactNode;
}

const PRIORITY_FILTERS: Array<{ label: string; value: Priority | "all" }> = [
  { label: "Tutte", value: "all" },
  { label: "P1", value: 1 },
  { label: "P2", value: 2 },
  { label: "P3", value: 3 },
  { label: "P4", value: 4 },
];

export function TaskViewPage({
  title,
  subtitle,
  icon,
  queryParams,
  mode = "default",
  quickAddPlaceholder,
  emptyMessage = "Nessuna attività trovata.",
  showQuickAdd = true,
  topSlot,
  renderTaskExtra,
}: TaskViewPageProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [priorityFilter, setPriorityFilter] = useState<Priority | "all">("all");
  const [selectedTask, setSelectedTask] = useState<TaskOut | null>(null);
  const [reschedulingAll, setReschedulingAll] = useState(false);

  const supportsCalendarToggle = mode === "today" || mode === "upcoming";
  const storageKey =
    mode === "today"
      ? "gtd_view_mode_today"
      : mode === "upcoming"
        ? "gtd_view_mode_upcoming"
        : null;

  const [viewMode, setViewMode] = useState<ViewMode>("list");
  const [weekOffset, setWeekOffset] = useState(0);
  const [draggedTask, setDraggedTask] = useState<TaskOut | null>(null);
  const [dropTargetKey, setDropTargetKey] = useState<string | null>(null);

  useEffect(() => {
    if (!storageKey || typeof window === "undefined") return;
    const saved = window.localStorage.getItem(storageKey);
    if (saved === "list" || saved === "calendar" || saved === "map") {
      setViewMode(saved);
    }
  }, [storageKey]);

  const handleSetViewMode = (nextMode: ViewMode) => {
    setViewMode(nextMode);
    if (storageKey && typeof window !== "undefined") {
      window.localStorage.setItem(storageKey, nextMode);
    }
  };

  const isCalendarView = supportsCalendarToggle && viewMode === "calendar";
  const isMapView = supportsCalendarToggle && viewMode === "map";
  const weekRange = useMemo(() => getWeekRange(weekOffset), [weekOffset]);

  const effectiveParams: TaskQueryParams = {
    ...queryParams,
    q: isMapView ? undefined : searchQuery.trim() || undefined,
    priority:
      isMapView || priorityFilter === "all" ? undefined : priorityFilter,
    ...(mode === "upcoming" && isCalendarView
      ? { start_date: weekRange.startDate, end_date: weekRange.endDate }
      : {}),
  };

  const {
    data: tasks = [],
    isLoading,
    isError,
  } = useTasks(effectiveParams);
  const { data: areas = EMPTY_AREAS } = useAreas();
  const updateTask = useUpdateTask();
  const { showToast } = useToast();

  const quickAddContext = useMemo<QuickAddContext | undefined>(() => {
    if (queryParams.project_id) {
      return { default_project_id: queryParams.project_id };
    }
    if (queryParams.area_id) {
      return { default_area_id: queryParams.area_id };
    }
    if (queryParams.view === "waiting_for") {
      return { default_status: "waiting_for" };
    }
    if (queryParams.view === "someday_maybe") {
      return { default_status: "someday_maybe" };
    }
    if (mode === "today" || queryParams.view === "today") {
      return { default_due_date: getTodayISO() };
    }
    return undefined;
  }, [queryParams.project_id, queryParams.area_id, queryParams.view, mode]);

  const isCompletedView = queryParams.view === "completed";
  const sortedTasks = useMemo(
    () => (isCompletedView ? tasks : sortTasks(tasks)),
    [tasks, isCompletedView]
  );

  const { overdueTasks, todayTasks } = useMemo(() => {
    if (mode !== "today") return { overdueTasks: [], todayTasks: sortedTasks };
    const overdue: TaskOut[] = [];
    const today: TaskOut[] = [];
    for (const t of sortedTasks) {
      if (isOverdue(t.due_date, t.status)) overdue.push(t);
      else today.push(t);
    }
    return { overdueTasks: overdue, todayTasks: today };
  }, [sortedTasks, mode]);

  const upcomingGroups = useMemo(() => {
    if (mode !== "upcoming") return [];
    const groups = new Map<string, TaskOut[]>();
    for (const t of sortedTasks) {
      const key = t.due_date || "senza-data";
      const list = groups.get(key) ?? [];
      list.push(t);
      groups.set(key, list);
    }
    return Array.from(groups.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [sortedTasks, mode]);

  const handleDragStart = (
    e: React.DragEvent<HTMLDivElement>,
    task: TaskOut
  ) => {
    setDraggedTask(task);
    if (e.dataTransfer) {
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", task.id);
    }
  };

  const handleDragEnd = () => {
    setDraggedTask(null);
    setDropTargetKey(null);
  };

  const resolveDraggedTask = (e: React.DragEvent<HTMLElement>): TaskOut | null => {
    if (draggedTask) return draggedTask;
    const id = e.dataTransfer?.getData("text/plain");
    if (!id) return null;
    return sortedTasks.find((t) => t.id === id) ?? null;
  };

  const handleDropToday = async (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    setDropTargetKey(null);
    const task = resolveDraggedTask(e);
    setDraggedTask(null);
    if (!task) return;

    const today = getTodayISO();
    if (task.due_date === today) return;

    try {
      await updateTask.mutateAsync({
        id: task.id,
        data: { due_date: today },
      });
    } catch {
      showToast("Errore nella ripianificazione", "error");
    }
  };

  const handleDropUpcoming = async (
    e: React.DragEvent<HTMLElement>,
    targetDate: string
  ) => {
    e.preventDefault();
    setDropTargetKey(null);
    const task = resolveDraggedTask(e);
    setDraggedTask(null);
    if (!task) return;

    const currentKey = task.due_date || "senza-data";
    if (currentKey === targetDate) return;

    const nextDueDate = targetDate === "senza-data" ? null : targetDate;
    try {
      await updateTask.mutateAsync({
        id: task.id,
        data: { due_date: nextDueDate },
      });
    } catch {
      showToast("Errore nella ripianificazione", "error");
    }
  };

  const handleRescheduleAllOverdue = async () => {
    if (overdueTasks.length === 0 || reschedulingAll) return;
    setReschedulingAll(true);
    const today = getTodayISO();
    try {
      await Promise.all(
        overdueTasks.map((t) =>
          updateTask.mutateAsync({
            id: t.id,
            data: {
              due_date: today,
              status: t.status === "inbox" ? "active" : t.status,
            },
          })
        )
      );
      showToast(
        `${overdueTasks.length} attività ripianificate a oggi`,
        "success"
      );
    } catch {
      showToast("Errore nella ripianificazione", "error");
    } finally {
      setReschedulingAll(false);
    }
  };

  const handleCalendarReschedule = async (
    taskId: string,
    data: { due_date?: string | null; due_time?: string | null }
  ) => {
    try {
      await updateTask.mutateAsync({ id: taskId, data });
    } catch {
      showToast("Errore nella ripianificazione", "error");
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2.5">
            {icon}
            <h1 className="text-2xl font-bold tracking-tight text-zinc-900">
              {title}
            </h1>
            {!isLoading && (
              <span className="rounded-full bg-zinc-100 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-zinc-600">
                {sortedTasks.length}
              </span>
            )}
          </div>
          {subtitle && <p className="text-sm text-zinc-500">{subtitle}</p>}
        </div>

        {supportsCalendarToggle && (
          <div
            role="group"
            aria-label="Modalità di visualizzazione"
            className="inline-flex shrink-0 items-center gap-1 self-start rounded-lg border border-zinc-200 bg-white p-0.5"
          >
            <button
              type="button"
              aria-pressed={viewMode === "list"}
              onClick={() => handleSetViewMode("list")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                viewMode === "list"
                  ? "bg-zinc-900 text-white"
                  : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              <List className="h-3.5 w-3.5" />
              Lista
            </button>
            <button
              type="button"
              aria-pressed={viewMode === "calendar"}
              onClick={() => handleSetViewMode("calendar")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                viewMode === "calendar"
                  ? "bg-zinc-900 text-white"
                  : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              <Calendar className="h-3.5 w-3.5" />
              Calendario
            </button>
            <button
              type="button"
              aria-pressed={viewMode === "map"}
              onClick={() => handleSetViewMode("map")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                viewMode === "map"
                  ? "bg-zinc-900 text-white"
                  : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              <MapPin className="h-3.5 w-3.5" />
              Mappa
            </button>
          </div>
        )}
      </div>

      {/* Inline Quick Add */}
      {showQuickAdd && (
        <QuickAddBar
          placeholder={quickAddPlaceholder}
          defaultContext={quickAddContext}
        />
      )}

      {/* Optional AI Focus Advisor Slot (only in list mode) */}
      {!isCalendarView && !isMapView && topSlot}

      {/* Search & Priority Filters */}
      {!isCalendarView && !isMapView && (
        <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Cerca attività..."
              aria-label="Cerca attività"
              className="w-full rounded-lg border border-zinc-200 bg-white py-1.5 pl-8 pr-3 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-1 rounded-lg border border-zinc-200 bg-white p-0.5">
            {PRIORITY_FILTERS.map((f) => {
              const active = priorityFilter === f.value;
              return (
                <button
                  key={String(f.value)}
                  type="button"
                  onClick={() => setPriorityFilter(f.value)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "bg-zinc-900 text-white"
                      : "text-zinc-600 hover:bg-zinc-100"
                  }`}
                >
                  {f.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Content */}
      {isMapView ? (
        <MissionMapView
          tasks={sortedTasks}
          areas={areas}
          onSelectTask={setSelectedTask}
          scopeLabel={title}
          isLoading={isLoading}
        />
      ) : isCalendarView ? (
        <TimelineCalendarView
          mode={mode as "today" | "upcoming"}
          tasks={sortedTasks}
          onSelectTask={setSelectedTask}
          onRescheduleTask={handleCalendarReschedule}
          weekOffset={mode === "upcoming" ? weekOffset : undefined}
          onWeekOffsetChange={mode === "upcoming" ? setWeekOffset : undefined}
        />
      ) : isLoading ? (
        <div className="space-y-2.5">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-14 animate-pulse rounded-xl bg-zinc-200/60"
            />
          ))}
        </div>
      ) : isError ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Impossibile caricare le attività. Verifica che il backend sia attivo.
        </div>
      ) : sortedTasks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 px-6 py-12 text-center">
          <p className="text-sm text-zinc-500">{emptyMessage}</p>
        </div>
      ) : mode === "today" ? (
        <div className="space-y-6">
          {overdueTasks.length > 0 && (
            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-red-600">
                  Scadute ({overdueTasks.length})
                </h2>
                <button
                  type="button"
                  onClick={handleRescheduleAllOverdue}
                  disabled={reschedulingAll}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700 transition-colors hover:bg-red-100 disabled:opacity-50"
                >
                  <CalendarArrowUp className="h-3.5 w-3.5" />
                  {reschedulingAll ? "Ripianifico..." : "Ripianifica a oggi"}
                </button>
              </div>
              <div className="space-y-2">
                {overdueTasks.map((task) => (
                  <TaskRow
                    key={task.id}
                    task={task}
                    onSelect={setSelectedTask}
                    draggable
                    onDragStart={handleDragStart}
                    onDragEnd={handleDragEnd}
                  />
                ))}
              </div>
            </section>
          )}

          <section
            data-testid="drop-zone-today"
            onDragOver={(e) => {
              e.preventDefault();
              if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
              setDropTargetKey("today");
            }}
            onDragLeave={() =>
              setDropTargetKey((prev) => (prev === "today" ? null : prev))
            }
            onDrop={handleDropToday}
            className={`space-y-2.5 rounded-xl transition-colors ${
              dropTargetKey === "today"
                ? "-m-2 bg-emerald-50/60 p-2 ring-2 ring-emerald-500"
                : ""
            }`}
          >
            {overdueTasks.length > 0 && (
              <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Oggi ({todayTasks.length})
              </h2>
            )}
            <div className="space-y-2">
              {todayTasks.map((task) => (
                <TaskRow
                  key={task.id}
                  task={task}
                  onSelect={setSelectedTask}
                  draggable
                  onDragStart={handleDragStart}
                  onDragEnd={handleDragEnd}
                />
              ))}
            </div>
          </section>
        </div>
      ) : mode === "upcoming" ? (
        <div className="space-y-6">
          {upcomingGroups.map(([dateKey, groupTasks]) => (
            <section
              key={dateKey}
              data-testid={`drop-zone-${dateKey}`}
              onDragOver={(e) => {
                e.preventDefault();
                if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
                setDropTargetKey(dateKey);
              }}
              onDragLeave={() =>
                setDropTargetKey((prev) => (prev === dateKey ? null : prev))
              }
              onDrop={(e) => handleDropUpcoming(e, dateKey)}
              className={`space-y-2.5 rounded-xl transition-colors ${
                dropTargetKey === dateKey
                  ? "-m-2 bg-indigo-50/60 p-2 ring-2 ring-indigo-500"
                  : ""
              }`}
            >
              <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                {dateKey === "senza-data"
                  ? "Senza data"
                  : formatDayHeadingItalian(dateKey)}
              </h2>
              <div className="space-y-2">
                {groupTasks.map((task) => (
                  <TaskRow
                    key={task.id}
                    task={task}
                    onSelect={setSelectedTask}
                    draggable
                    onDragStart={handleDragStart}
                    onDragEnd={handleDragEnd}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="space-y-2">
          {sortedTasks.map((task) => (
            <TaskRow
              key={task.id}
              task={task}
              onSelect={setSelectedTask}
              extraSlot={renderTaskExtra?.(task)}
            />
          ))}
        </div>
      )}

      <TaskDetailDrawer
        task={selectedTask}
        onClose={() => setSelectedTask(null)}
      />
    </div>
  );
}
