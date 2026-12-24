"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Calendar,
  ChevronLeft,
  ChevronRight,
  Clock,
  GripVertical,
  MapPin,
} from "lucide-react";
import {
  formatDayHeadingItalian,
  formatMinutes,
  getTodayISO,
  isOverdue,
  toISODate,
} from "@/lib/date";
import { useCalendarEvents, useUpdateTask } from "@/lib/hooks";
import type { CalendarEventOut, Priority, TaskOut } from "@/lib/types";
import { sortTasks } from "@/utils/task-utils";

const HOUR_HEIGHT = 96;
const TOTAL_HEIGHT = 24 * HOUR_HEIGHT; // 2304px
const MIN_EVENT_MINUTES = 15;
const MIN_CARD_HEIGHT = 24;
const HOURS = Array.from({ length: 24 }, (_, i) => i);

const PRIORITY_CARD_STYLE: Record<Priority, string> = {
  1: "border-l-red-500 border-red-200 bg-red-50/90 text-red-950",
  2: "border-l-amber-500 border-amber-200 bg-amber-50/90 text-amber-950",
  3: "border-l-blue-500 border-blue-200 bg-blue-50/90 text-blue-950",
  4: "border-l-zinc-400 border-zinc-200 bg-white text-zinc-900",
};

export interface TimelineCalendarViewProps {
  mode: "today" | "upcoming";
  tasks: TaskOut[];
  onSelectTask: (task: TaskOut) => void;
  onRescheduleTask?: (
    taskId: string,
    data: { due_date?: string | null; due_time?: string | null }
  ) => Promise<void> | void;
  weekOffset?: number;
  onWeekOffsetChange?: (nextOffset: number) => void;
}

interface PositionedEvent {
  kind: "event";
  id: string;
  event: CalendarEventOut;
  startMin: number;
  endMin: number;
}

interface PositionedTask {
  kind: "task";
  id: string;
  task: TaskOut;
  startMin: number;
  endMin: number;
}

type TimelineItem = PositionedEvent | PositionedTask;

type LaidOutItem = TimelineItem & {
  leftPct: number;
  widthPct: number;
};

function addDaysToISO(isoDate: string, days: number): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  date.setDate(date.getDate() + days);
  return toISODate(date);
}

export function getWeekRange(weekOffset: number): {
  startDate: string;
  endDate: string;
  days: string[];
} {
  const [y, m, d] = getTodayISO().split("-").map(Number);
  const date = new Date(y, m - 1, d);
  const daysSinceMonday = (date.getDay() + 6) % 7;
  date.setDate(date.getDate() - daysSinceMonday + weekOffset * 7);
  const startDate = toISODate(date);
  const days = Array.from({ length: 7 }, (_, i) => addDaysToISO(startDate, i));
  return { startDate, endDate: days[6], days };
}

function formatWeekRangeLabel(startDate: string, endDate: string): string {
  const [sy, sm, sd] = startDate.split("-").map(Number);
  const [ey, em, ed] = endDate.split("-").map(Number);
  const start = new Date(sy, sm - 1, sd);
  const end = new Date(ey, em - 1, ed);
  const startLabel = new Intl.DateTimeFormat("it-IT", {
    day: "numeric",
    month: "short",
  }).format(start);
  const endLabel = new Intl.DateTimeFormat("it-IT", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(end);
  return `${startLabel} – ${endLabel}`;
}

function formatHourLabel(hour: number): string {
  return `${String(hour).padStart(2, "0")}:00`;
}

function formatMinutesAsHHMM(totalMinutes: number): string {
  const hh = String(Math.floor(totalMinutes / 60)).padStart(2, "0");
  const mm = String(totalMinutes % 60).padStart(2, "0");
  return `${hh}:${mm}`;
}

function parseTimeToMinutes(timeStr: string): number {
  const [hStr, mStr] = timeStr.split(":");
  const h = Number(hStr) || 0;
  const m = Number(mStr) || 0;
  return Math.max(0, Math.min(24 * 60, h * 60 + m));
}

function parseISODateTimeToMinutes(isoStr: string): number {
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return 0;
  return d.getHours() * 60 + d.getMinutes();
}

function snapOffsetYToTime(offsetY: number): {
  snappedMinutes: number;
  timeStr: string;
} {
  const safeOffset = Number.isFinite(offsetY) ? offsetY : 0;
  const rawMinutes = (safeOffset / HOUR_HEIGHT) * 60;
  const maxMinutes = 23 * 60 + 45;
  const clamped = Math.max(0, Math.min(maxMinutes, rawMinutes));
  const snappedMinutes = Math.min(
    maxMinutes,
    Math.round(clamped / 15) * 15
  );
  const hh = String(Math.floor(snappedMinutes / 60)).padStart(2, "0");
  const mm = String(snappedMinutes % 60).padStart(2, "0");
  return { snappedMinutes, timeStr: `${hh}:${mm}:00` };
}

function getEffectiveEnd(item: TimelineItem): number {
  return Math.max(item.endMin, item.startMin + MIN_EVENT_MINUTES);
}

function layoutOverlappingItems(items: TimelineItem[]): LaidOutItem[] {
  if (items.length === 0) return [];

  const sorted = [...items].sort((a, b) =>
    a.startMin !== b.startMin
      ? a.startMin - b.startMin
      : getEffectiveEnd(a) - getEffectiveEnd(b)
  );

  const clusters: TimelineItem[][] = [];
  let currentCluster: TimelineItem[] = [];
  let clusterMaxEnd = -1;

  for (const item of sorted) {
    const itemEnd = getEffectiveEnd(item);
    if (currentCluster.length === 0 || item.startMin < clusterMaxEnd) {
      currentCluster.push(item);
      clusterMaxEnd = Math.max(clusterMaxEnd, itemEnd);
    } else {
      clusters.push(currentCluster);
      currentCluster = [item];
      clusterMaxEnd = itemEnd;
    }
  }
  if (currentCluster.length > 0) {
    clusters.push(currentCluster);
  }

  const result: LaidOutItem[] = [];

  for (const cluster of clusters) {
    const colEnds: number[] = [];
    const assignments: Array<{ item: TimelineItem; col: number }> = [];

    for (const item of cluster) {
      const itemEnd = getEffectiveEnd(item);
      let assignedCol = colEnds.findIndex((end) => end <= item.startMin);
      if (assignedCol === -1) {
        assignedCol = colEnds.length;
        colEnds.push(itemEnd);
      } else {
        colEnds[assignedCol] = itemEnd;
      }
      assignments.push({ item, col: assignedCol });
    }

    const totalCols = Math.max(1, colEnds.length);
    const widthPct = 100 / totalCols;

    for (const { item, col } of assignments) {
      result.push({
        ...item,
        leftPct: col * widthPct,
        widthPct,
      });
    }
  }

  return result;
}

export function TimelineCalendarView({
  mode,
  tasks,
  onSelectTask,
  onRescheduleTask,
  weekOffset,
  onWeekOffsetChange,
}: TimelineCalendarViewProps) {
  const [internalWeekOffset, setInternalWeekOffset] = useState(0);
  const effectiveWeekOffset = weekOffset ?? internalWeekOffset;
  const handleWeekOffsetChange = (nextOffset: number) => {
    setInternalWeekOffset(nextOffset);
    onWeekOffsetChange?.(nextOffset);
  };

  const todayISO = getTodayISO();
  const weekRange = useMemo(
    () => getWeekRange(effectiveWeekOffset),
    [effectiveWeekOffset]
  );
  const startDate = mode === "today" ? todayISO : weekRange.startDate;
  const endDate = mode === "today" ? todayISO : weekRange.endDate;
  const { data: calendarData } = useCalendarEvents(startDate, endDate);
  const updateTask = useUpdateTask();

  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const [draggedTaskId, setDraggedTaskId] = useState<string | null>(null);
  const [dropTarget, setDropTarget] = useState<{
    dayISO: string;
    snappedMinutes: number;
    timeStr: string;
  } | null>(null);
  const [isTrayDropOver, setIsTrayDropOver] = useState(false);

  useEffect(() => {
    const el = scrollContainerRef.current;
    if (el && "scrollTop" in el) {
      el.scrollTop = 8 * HOUR_HEIGHT;
    }
  }, []);

  const days = useMemo(
    () => (mode === "today" ? [todayISO] : weekRange.days),
    [mode, todayISO, weekRange.days]
  );

  const daySet = useMemo(() => new Set(days), [days]);

  const unscheduledTasks = useMemo(() => {
    const filtered = tasks.filter((t) => {
      if (mode === "today" && isOverdue(t.due_date, t.status)) return true;
      return !t.due_time;
    });
    return sortTasks(filtered);
  }, [tasks, mode]);

  const { allDayEventsByDay, timedItemsByDay } = useMemo(() => {
    const allDayMap = new Map<string, CalendarEventOut[]>();
    const itemsMap = new Map<string, TimelineItem[]>();

    for (const day of days) {
      allDayMap.set(day, []);
      itemsMap.set(day, []);
    }

    for (const ev of calendarData?.events ?? []) {
      const evDay = ev.start_at.slice(0, 10);
      if (!daySet.has(evDay)) continue;

      if (ev.is_all_day) {
        allDayMap.get(evDay)!.push(ev);
      } else {
        const startMin = parseISODateTimeToMinutes(ev.start_at);
        const rawEnd = parseISODateTimeToMinutes(ev.end_at);
        const endMin = Math.max(startMin + MIN_EVENT_MINUTES, rawEnd);
        itemsMap.get(evDay)!.push({
          kind: "event",
          id: ev.id,
          event: ev,
          startMin,
          endMin: Math.min(24 * 60, endMin),
        });
      }
    }

    for (const task of tasks) {
      if (!task.due_time || !task.due_date || !daySet.has(task.due_date)) {
        continue;
      }
      if (mode === "today" && isOverdue(task.due_date, task.status)) {
        continue;
      }
      const startMin = parseTimeToMinutes(task.due_time);
      const duration = task.estimated_minutes ?? 30;
      const endMin = Math.min(24 * 60, startMin + Math.max(duration, 15));
      itemsMap.get(task.due_date)!.push({
        kind: "task",
        id: task.id,
        task,
        startMin,
        endMin,
      });
    }

    const laidOutMap = new Map<string, LaidOutItem[]>();
    for (const [day, items] of itemsMap.entries()) {
      laidOutMap.set(day, layoutOverlappingItems(items));
    }

    return { allDayEventsByDay: allDayMap, timedItemsByDay: laidOutMap };
  }, [calendarData, days, daySet, tasks, mode]);

  const applyReschedule = async (
    taskId: string,
    data: { due_date?: string | null; due_time?: string | null }
  ) => {
    if (onRescheduleTask) {
      await onRescheduleTask(taskId, data);
      return;
    }
    await updateTask.mutateAsync({ id: taskId, data });
  };

  const handleTaskDragStart = (
    e: React.DragEvent<HTMLElement>,
    task: TaskOut
  ) => {
    setDraggedTaskId(task.id);
    if (e.dataTransfer) {
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", task.id);
    }
  };

  const handleTaskDragEnd = () => {
    setDraggedTaskId(null);
    setDropTarget(null);
    setIsTrayDropOver(false);
  };

  const resolveTaskId = (e: React.DragEvent<HTMLElement>): string | null => {
    if (draggedTaskId) return draggedTaskId;
    const id = e.dataTransfer?.getData("text/plain");
    return id || null;
  };

  const handleDayDragOver = (
    e: React.DragEvent<HTMLDivElement>,
    dayISO: string
  ) => {
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
    const rect = e.currentTarget.getBoundingClientRect();
    const offsetY = e.clientY - rect.top;
    const { snappedMinutes, timeStr } = snapOffsetYToTime(offsetY);
    setDropTarget({ dayISO, snappedMinutes, timeStr });
  };

  const handleDayDrop = async (
    e: React.DragEvent<HTMLDivElement>,
    dayISO: string
  ) => {
    e.preventDefault();
    const rect = e.currentTarget.getBoundingClientRect();
    const offsetY = e.clientY - rect.top;
    const { timeStr } = snapOffsetYToTime(offsetY);
    const taskId = resolveTaskId(e);
    setDropTarget(null);
    setDraggedTaskId(null);

    if (!taskId) return;
    await applyReschedule(taskId, {
      due_date: dayISO,
      due_time: timeStr,
    });
  };

  const handleTrayDragOver = (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
    setIsTrayDropOver(true);
  };

  const handleTrayDrop = async (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    const taskId = resolveTaskId(e);
    setIsTrayDropOver(false);
    setDraggedTaskId(null);
    setDropTarget(null);

    if (!taskId) return;
    await applyReschedule(taskId, { due_time: null });
  };

  const hasAnyAllDayEvents = days.some(
    (d) => (allDayEventsByDay.get(d)?.length ?? 0) > 0
  );

  return (
    <div
      data-testid="timeline-calendar-view"
      data-calendar-wide={mode === "upcoming" ? "true" : undefined}
      className="space-y-4"
    >
      {mode === "upcoming" && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-200 bg-white px-3 py-2">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => handleWeekOffsetChange(effectiveWeekOffset - 1)}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Settimana prec.
            </button>
            <button
              type="button"
              onClick={() => handleWeekOffsetChange(0)}
              disabled={effectiveWeekOffset === 0}
              className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 disabled:cursor-default disabled:opacity-50"
            >
              Questa settimana
            </button>
            <button
              type="button"
              onClick={() => handleWeekOffsetChange(effectiveWeekOffset + 1)}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50"
            >
              Settimana succ.
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
          <span className="text-xs font-semibold text-zinc-700">
            {formatWeekRangeLabel(startDate, endDate)}
          </span>
        </div>
      )}

      {/* Unscheduled / "Da pianificare" Tray */}
      <section
        data-testid="unscheduled-tray"
        onDragOver={handleTrayDragOver}
        onDragLeave={() => setIsTrayDropOver(false)}
        onDrop={handleTrayDrop}
        className={`rounded-xl border p-3 transition-colors ${
          isTrayDropOver
            ? "border-indigo-400 bg-indigo-50/70 ring-2 ring-indigo-300"
            : "border-zinc-200 bg-white"
        }`}
      >
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Clock className="h-3.5 w-3.5 text-zinc-500" />
            <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-600">
              Da pianificare ({unscheduledTasks.length})
            </h2>
          </div>
          <span className="text-[11px] text-zinc-400">
            Trascina sulla griglia per fissare un orario
          </span>
        </div>

        {unscheduledTasks.length === 0 ? (
          <p className="text-xs text-zinc-400">
            Tutte le attività hanno un orario assegnato.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {unscheduledTasks.map((task) => (
              <div
                key={task.id}
                data-testid={`tray-task-${task.id}`}
                draggable
                onDragStart={(e) => handleTaskDragStart(e, task)}
                onDragEnd={handleTaskDragEnd}
                onClick={() => onSelectTask(task)}
                className={`inline-flex max-w-xs cursor-grab items-center gap-1.5 rounded-lg border border-l-4 px-2.5 py-1.5 text-xs shadow-2xs transition-opacity hover:shadow-xs active:cursor-grabbing ${
                  PRIORITY_CARD_STYLE[task.priority]
                } ${draggedTaskId === task.id ? "opacity-50" : ""}`}
              >
                <GripVertical className="h-3 w-3 shrink-0 text-zinc-400" />
                <span className="truncate font-medium">{task.title}</span>
                {task.estimated_minutes != null && (
                  <span className="shrink-0 text-[10px] text-zinc-500">
                    {formatMinutes(task.estimated_minutes)}
                  </span>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Timeline Grid */}
      <div className="overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
        <div className={mode === "upcoming" ? "overflow-x-auto" : ""}>
          <div className={mode === "upcoming" ? "min-w-[840px]" : "w-full"}>
            {/* Day Headers */}
            <div className="flex border-b border-zinc-200 bg-zinc-50/80">
              <div className="w-14 shrink-0 border-r border-zinc-200 px-2 py-2.5 text-center text-[11px] font-medium text-zinc-400">
                <Calendar className="mx-auto h-3.5 w-3.5" />
              </div>
              <div
                className="grid flex-1"
                style={{
                  gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))`,
                }}
              >
                {days.map((dayISO) => {
                  const allDay = allDayEventsByDay.get(dayISO) ?? [];
                  return (
                    <div
                      key={dayISO}
                      className="border-r border-zinc-200 px-3 py-2 last:border-r-0"
                    >
                      <div className="truncate text-xs font-semibold text-zinc-800">
                        {formatDayHeadingItalian(dayISO)}
                      </div>
                      {hasAnyAllDayEvents && (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {allDay.map((ev) => (
                            <span
                              key={ev.id}
                              className="inline-block max-w-full truncate rounded bg-sky-100 px-1.5 py-0.5 text-[10px] font-medium text-sky-800"
                              title={ev.title}
                            >
                              {ev.title}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Scrollable 24-hour Grid */}
            <div
              ref={scrollContainerRef}
              className="max-h-[680px] overflow-y-auto"
            >
              <div
                className="relative flex"
                style={{ height: `${TOTAL_HEIGHT}px` }}
              >
                {/* Hour Labels Axis */}
                <div className="w-14 shrink-0 border-r border-zinc-200 bg-zinc-50/40 select-none">
                  {HOURS.map((hour) => (
                    <div
                      key={hour}
                      className="relative border-b border-zinc-100 pr-2 text-right text-[11px] tabular-nums text-zinc-400"
                      style={{ height: `${HOUR_HEIGHT}px` }}
                    >
                      <span className="relative -top-1.5">
                        {formatHourLabel(hour)}
                      </span>
                    </div>
                  ))}
                </div>

                {/* Day Columns */}
                <div
                  className="grid flex-1"
                  style={{
                    gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))`,
                  }}
                >
                  {days.map((dayISO) => {
                    const items = timedItemsByDay.get(dayISO) ?? [];
                    const isDropDay = dropTarget?.dayISO === dayISO;

                    return (
                      <div
                        key={dayISO}
                        data-testid={`calendar-day-column-${dayISO}`}
                        onDragOver={(e) => handleDayDragOver(e, dayISO)}
                        onDragLeave={() =>
                          setDropTarget((prev) =>
                            prev?.dayISO === dayISO ? null : prev
                          )
                        }
                        onDrop={(e) => handleDayDrop(e, dayISO)}
                        className="relative border-r border-zinc-200 last:border-r-0"
                        style={{ height: `${TOTAL_HEIGHT}px` }}
                      >
                        {/* Hour background lines */}
                        {HOURS.map((hour) => (
                          <div
                            key={hour}
                            className="border-b border-zinc-100"
                            style={{ height: `${HOUR_HEIGHT}px` }}
                          />
                        ))}

                        {/* Drop Indicator */}
                        {isDropDay && dropTarget && (
                          <div
                            data-testid={`drop-indicator-${dayISO}`}
                            className="pointer-events-none absolute right-0 left-0 z-30 flex items-center"
                            style={{
                              top: `${(dropTarget.snappedMinutes / 60) * HOUR_HEIGHT}px`,
                            }}
                          >
                            <div className="h-2 w-2 -translate-x-1 rounded-full bg-indigo-600" />
                            <div className="h-0.5 flex-1 bg-indigo-600" />
                            <span className="mr-1 rounded bg-indigo-600 px-1 py-0.5 text-[10px] font-semibold text-white">
                              {formatMinutesAsHHMM(dropTarget.snappedMinutes)}
                            </span>
                          </div>
                        )}

                        {/* Timed Events & Tasks */}
                        {items.map((item) => {
                          const topPx = (item.startMin / 60) * HOUR_HEIGHT;
                          const durationMin =
                            item.kind === "task"
                              ? item.task.estimated_minutes ?? 30
                              : Math.max(
                                  MIN_EVENT_MINUTES,
                                  item.endMin - item.startMin
                                );
                          const heightPx = Math.max(
                            MIN_CARD_HEIGHT,
                            (durationMin / 60) * HOUR_HEIGHT
                          );

                          if (item.kind === "event") {
                            const ev = item.event;
                            return (
                              <div
                                key={`ev-${ev.id}`}
                                data-testid={`calendar-event-${ev.id}`}
                                draggable={false}
                                className="absolute z-10 overflow-hidden rounded-md border border-sky-200 bg-sky-50/95 px-1.5 py-0.5 text-[11px] leading-tight text-sky-900 shadow-2xs select-none"
                                style={{
                                  top: `${topPx}px`,
                                  height: `${heightPx}px`,
                                  left: `${item.leftPct}%`,
                                  width: `${item.widthPct}%`,
                                }}
                                title={ev.title}
                              >
                                <div className="truncate font-semibold">
                                  {ev.title}
                                </div>
                                {heightPx >= 36 && (
                                  <div className="flex items-center gap-1 truncate text-[10px] text-sky-700">
                                    <span>
                                      {formatMinutesAsHHMM(item.startMin)} –{" "}
                                      {formatMinutesAsHHMM(item.endMin)}
                                    </span>
                                    {ev.location && (
                                      <span className="inline-flex items-center gap-0.5 truncate">
                                        <MapPin className="h-2.5 w-2.5" />
                                        {ev.location}
                                      </span>
                                    )}
                                  </div>
                                )}
                              </div>
                            );
                          }

                          const task = item.task;
                          return (
                            <div
                              key={`task-${task.id}`}
                              data-testid={`calendar-task-${task.id}`}
                              draggable
                              onDragStart={(e) => handleTaskDragStart(e, task)}
                              onDragEnd={handleTaskDragEnd}
                              onClick={() => onSelectTask(task)}
                              className={`absolute z-20 cursor-pointer overflow-hidden rounded-md border border-l-4 px-1.5 py-0.5 text-[11px] leading-tight shadow-2xs transition-opacity hover:shadow-sm ${
                                PRIORITY_CARD_STYLE[task.priority]
                              } ${draggedTaskId === task.id ? "opacity-50" : ""}`}
                              style={{
                                top: `${topPx}px`,
                                height: `${heightPx}px`,
                                left: `${item.leftPct}%`,
                                width: `${item.widthPct}%`,
                              }}
                              title={task.title}
                            >
                              <div className="flex items-center justify-between gap-1">
                                <span className="truncate font-medium">
                                  {task.title}
                                </span>
                                <span className="shrink-0 text-[10px] text-zinc-500">
                                  {formatMinutesAsHHMM(item.startMin)}
                                </span>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
