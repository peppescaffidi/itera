"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Repeat, Trash2, X } from "lucide-react";
import {
  useAreas,
  useDeleteTask,
  useGoals,
  useHabits,
  usePlaces,
  useUpdateTask,
} from "@/lib/hooks";
import type {
  AreaWithProjects,
  GoalOut,
  HabitOut,
  PlaceOut,
  Priority,
  ProjectNode,
  RecurrenceFrequency,
  RecurrenceRule,
  TaskOut,
  TaskStatus,
} from "@/lib/types";
import {
  buildTaskLocationPayload,
  EMPTY_LOCATION_VALUE,
  hasActiveLocation,
  LocationPicker,
  taskToLocationValue,
  type LocationPickerValue,
} from "./LocationPicker";
import { PlacesManagerDrawer } from "./PlacesManagerDrawer";
import { useToast } from "./Providers";
import { LinkedWikiNotesSection } from "./wiki/LinkedWikiNotesSection";

interface TaskDetailDrawerProps {
  task: TaskOut | null;
  onClose: () => void;
}

const EMPTY_AREAS: AreaWithProjects[] = [];
const EMPTY_GOALS: GoalOut[] = [];
const EMPTY_HABITS: HabitOut[] = [];
const EMPTY_PLACES: PlaceOut[] = [];

type RecurrencePreset =
  | "none"
  | "daily"
  | "weekdays"
  | "weekends"
  | "weekly"
  | "monthly"
  | "yearly"
  | "custom";

type EndConditionType = "never" | "end_date" | "max_occurrences";
type MonthlyMode = "day_of_month" | "ordinal";

const WEEKDAY_PILLS: Array<{ value: number; label: string }> = [
  { value: 0, label: "Lun" },
  { value: 1, label: "Mar" },
  { value: 2, label: "Mer" },
  { value: 3, label: "Gio" },
  { value: 4, label: "Ven" },
  { value: 5, label: "Sab" },
  { value: 6, label: "Dom" },
];

function detectRecurrencePreset(
  rule: RecurrenceRule | null | undefined
): RecurrencePreset {
  if (!rule) return "none";
  const isSimple =
    rule.interval === 1 &&
    !rule.end_date &&
    !rule.max_occurrences &&
    !rule.ordinal &&
    rule.ordinal_weekday == null &&
    !rule.day_of_month &&
    (!rule.weekdays || rule.weekdays.length === 0);
  if (isSimple) {
    return rule.frequency;
  }
  return "custom";
}

function flattenProjects(
  projects: ProjectNode[],
  prefix = ""
): Array<{ id: string; label: string }> {
  const result: Array<{ id: string; label: string }> = [];
  for (const p of projects) {
    if (p.is_archived) continue;
    const label = prefix ? `${prefix} / ${p.name}` : p.name;
    result.push({ id: p.id, label });
    if (p.subprojects?.length) {
      result.push(...flattenProjects(p.subprojects, label));
    }
  }
  return result;
}

export function TaskDetailDrawer({ task, onClose }: TaskDetailDrawerProps) {
  const { data: areas = EMPTY_AREAS } = useAreas();
  const { data: goals = EMPTY_GOALS } = useGoals();
  const { data: habits = EMPTY_HABITS } = useHabits({ include_archived: true });
  const { data: places = EMPTY_PLACES } = usePlaces();
  const updateTask = useUpdateTask();
  const deleteTask = useDeleteTask();
  const { showToast } = useToast();

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState<TaskStatus>("inbox");
  const [priority, setPriority] = useState<Priority>(4);
  const [dueDate, setDueDate] = useState("");
  const [dueTime, setDueTime] = useState("");
  const [estimatedMinutes, setEstimatedMinutes] = useState("");
  const [areaId, setAreaId] = useState("");
  const [projectId, setProjectId] = useState("");
  const [goalId, setGoalId] = useState("");
  const [habitId, setHabitId] = useState("");
  const [location, setLocation] = useState<LocationPickerValue>(
    EMPTY_LOCATION_VALUE
  );
  const [placesDrawerOpen, setPlacesDrawerOpen] = useState(false);

  // Recurrence state
  const [recurrencePreset, setRecurrencePreset] =
    useState<RecurrencePreset>("none");
  const [recFrequency, setRecFrequency] =
    useState<RecurrenceFrequency>("weekly");
  const [recInterval, setRecInterval] = useState("1");
  const [recWeekdays, setRecWeekdays] = useState<number[]>([]);
  const [recMonthlyMode, setRecMonthlyMode] =
    useState<MonthlyMode>("day_of_month");
  const [recDayOfMonth, setRecDayOfMonth] = useState("");
  const [recOrdinal, setRecOrdinal] = useState("1");
  const [recOrdinalWeekday, setRecOrdinalWeekday] = useState("0");
  const [recEndType, setRecEndType] = useState<EndConditionType>("never");
  const [recEndDate, setRecEndDate] = useState("");
  const [recMaxOccurrences, setRecMaxOccurrences] = useState("");

  useEffect(() => {
    if (!task) return;
    setTitle(task.title);
    setDescription(task.description ?? "");
    setStatus(task.status);
    setPriority(task.priority);
    setDueDate(task.due_date ?? "");
    setDueTime(task.due_time ? task.due_time.slice(0, 5) : "");
    setEstimatedMinutes(
      task.estimated_minutes !== null ? String(task.estimated_minutes) : ""
    );
    setAreaId(task.area_id ?? "");
    setProjectId(task.project_id ?? "");
    setGoalId(task.goal_id ?? "");
    setHabitId(task.habit_id ?? "");
    setLocation(taskToLocationValue(task));

    const rule = task.recurrence_rule ?? null;
    const preset = detectRecurrencePreset(rule);
    setRecurrencePreset(preset);
    if (rule) {
      setRecFrequency(rule.frequency);
      setRecInterval(String(rule.interval || 1));
      setRecWeekdays(rule.weekdays ?? []);
      if (rule.ordinal !== null && rule.ordinal !== undefined) {
        setRecMonthlyMode("ordinal");
        setRecOrdinal(String(rule.ordinal));
        setRecOrdinalWeekday(
          rule.ordinal_weekday !== null && rule.ordinal_weekday !== undefined
            ? String(rule.ordinal_weekday)
            : ""
        );
        setRecDayOfMonth("");
      } else {
        setRecMonthlyMode("day_of_month");
        setRecDayOfMonth(
          rule.day_of_month !== null && rule.day_of_month !== undefined
            ? String(rule.day_of_month)
            : ""
        );
        setRecOrdinal("1");
        setRecOrdinalWeekday("0");
      }
      if (rule.end_date) {
        setRecEndType("end_date");
        setRecEndDate(rule.end_date);
        setRecMaxOccurrences("");
      } else if (rule.max_occurrences) {
        setRecEndType("max_occurrences");
        setRecMaxOccurrences(String(rule.max_occurrences));
        setRecEndDate("");
      } else {
        setRecEndType("never");
        setRecEndDate("");
        setRecMaxOccurrences("");
      }
    } else {
      setRecFrequency("weekly");
      setRecInterval("1");
      setRecWeekdays([]);
      setRecMonthlyMode("day_of_month");
      setRecDayOfMonth("");
      setRecOrdinal("1");
      setRecOrdinalWeekday("0");
      setRecEndType("never");
      setRecEndDate("");
      setRecMaxOccurrences("");
    }
  }, [task]);

  const availableProjects = useMemo(() => {
    if (!areaId) return [];
    const area = areas.find((a) => a.id === areaId);
    return area ? flattenProjects(area.projects) : [];
  }, [areas, areaId]);

  const selectableHabits = useMemo(
    () =>
      habits.filter(
        (h) => h.status !== "archived" || h.id === task?.habit_id
      ),
    [habits, task?.habit_id]
  );

  if (!task) return null;

  const buildRecurrenceRule = (): RecurrenceRule | null => {
    if (recurrencePreset === "none") return null;
    if (recurrencePreset !== "custom") {
      return {
        frequency: recurrencePreset,
        interval: 1,
      };
    }

    const interval = Math.max(1, parseInt(recInterval, 10) || 1);
    const rule: RecurrenceRule = {
      frequency: recFrequency,
      interval,
    };

    if (recFrequency === "weekly" && recWeekdays.length > 0) {
      rule.weekdays = [...recWeekdays].sort((a, b) => a - b);
    }

    if (recFrequency === "monthly") {
      if (recMonthlyMode === "day_of_month" && recDayOfMonth) {
        const dom = parseInt(recDayOfMonth, 10);
        if (dom >= 1 && dom <= 31) {
          rule.day_of_month = dom;
        }
      } else if (recMonthlyMode === "ordinal") {
        rule.ordinal = parseInt(recOrdinal, 10);
        rule.ordinal_weekday =
          recOrdinalWeekday === "" ? null : parseInt(recOrdinalWeekday, 10);
      }
    }

    if (recEndType === "end_date" && recEndDate) {
      rule.end_date = recEndDate;
    } else if (recEndType === "max_occurrences" && recMaxOccurrences) {
      const maxOcc = parseInt(recMaxOccurrences, 10);
      if (maxOcc >= 1) {
        rule.max_occurrences = maxOcc;
      }
    }

    return rule;
  };

  const toggleWeekday = (day: number) => {
    setRecWeekdays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day]
    );
  };

  const handlePresetChange = (next: RecurrencePreset) => {
    setRecurrencePreset(next);
    if (next !== "none" && next !== "custom") {
      setRecFrequency(next);
      setRecInterval("1");
      setRecWeekdays([]);
      setRecEndType("never");
      setRecEndDate("");
      setRecMaxOccurrences("");
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;

    const hadLocation = Boolean(
      task.place_id ||
        (task.location_lat !== null &&
          task.location_lat !== undefined &&
          task.location_lng !== null &&
          task.location_lng !== undefined)
    );
    const includeLocation = hadLocation || hasActiveLocation(location);

    try {
      await updateTask.mutateAsync({
        id: task.id,
        data: {
          title: title.trim(),
          description: description.trim() || null,
          status,
          priority,
          due_date: dueDate || null,
          due_time: dueTime || null,
          estimated_minutes: estimatedMinutes
            ? Number(estimatedMinutes)
            : null,
          area_id: areaId || null,
          project_id: projectId || null,
          goal_id: goalId || null,
          habit_id: habitId || null,
          recurrence_rule: buildRecurrenceRule(),
          ...(includeLocation
            ? buildTaskLocationPayload(location, places, task.place)
            : {}),
        },
      });
      showToast("Attività aggiornata", "success");
      onClose();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore durante il salvataggio",
        "error"
      );
    }
  };

  const handleDelete = async () => {
    try {
      await deleteTask.mutateAsync(task.id);
      showToast("Attività eliminata", "info");
      onClose();
    } catch {
      showToast("Errore durante l'eliminazione", "error");
    }
  };

  return (
    <>
      <div
        className="fixed inset-0 z-50 flex justify-end bg-black/20 backdrop-blur-[1px]"
        onClick={onClose}
      >
      <aside
        role="dialog"
        aria-label="Dettagli attività"
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-md flex-col border-l border-zinc-200 bg-white shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-zinc-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-zinc-900">
            Dettagli attività
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi pannello"
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form
          onSubmit={handleSave}
          className="flex flex-1 flex-col justify-between overflow-y-auto p-5"
        >
          <div className="space-y-4">
            <div>
              <label
                htmlFor="task-title"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Titolo
              </label>
              <input
                id="task-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="task-description"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Note / Descrizione
              </label>
              <textarea
                id="task-description"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Dettagli aggiuntivi, link, contesto..."
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="task-status"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Stato GTD
                </label>
                <select
                  id="task-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as TaskStatus)}
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  <option value="inbox">Inbox</option>
                  <option value="active">Attiva</option>
                  <option value="waiting_for">In attesa</option>
                  <option value="someday_maybe">Someday Maybe</option>
                  <option value="done">Completata</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="task-priority"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Priorità
                </label>
                <select
                  id="task-priority"
                  value={priority}
                  onChange={(e) =>
                    setPriority(Number(e.target.value) as Priority)
                  }
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  <option value={1}>P1 · Urgente</option>
                  <option value={2}>P2 · Alta</option>
                  <option value={3}>P3 · Media</option>
                  <option value={4}>P4 · Normale</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="task-area"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Area
                </label>
                <select
                  id="task-area"
                  value={areaId}
                  onChange={(e) => {
                    setAreaId(e.target.value);
                    setProjectId("");
                  }}
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  <option value="">Nessuna area</option>
                  {areas.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="task-project"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Progetto
                </label>
                <select
                  id="task-project"
                  value={projectId}
                  onChange={(e) => setProjectId(e.target.value)}
                  disabled={!areaId}
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none disabled:bg-zinc-50 disabled:text-zinc-400"
                >
                  <option value="">Nessun progetto</option>
                  {availableProjects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label
                  htmlFor="task-due-date"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Scadenza
                </label>
                <input
                  id="task-due-date"
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                  className="w-full rounded-lg border border-zinc-200 px-2.5 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>
              <div>
                <label
                  htmlFor="task-due-time"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Ora
                </label>
                <input
                  id="task-due-time"
                  type="time"
                  value={dueTime}
                  onChange={(e) => setDueTime(e.target.value)}
                  className="w-full rounded-lg border border-zinc-200 px-2.5 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>
              <div>
                <label
                  htmlFor="task-minutes"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Minuti (~)
                </label>
                <input
                  id="task-minutes"
                  type="number"
                  min={1}
                  step={1}
                  value={estimatedMinutes}
                  onChange={(e) => setEstimatedMinutes(e.target.value)}
                  placeholder="30"
                  className="w-full rounded-lg border border-zinc-200 px-2.5 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="task-goal"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Obiettivo collegato
              </label>
              <select
                id="task-goal"
                value={goalId}
                onChange={(e) => setGoalId(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                <option value="">Nessun obiettivo</option>
                {goals.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.title}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="task-habit"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Abitudine collegata
              </label>
              <select
                id="task-habit"
                value={habitId}
                onChange={(e) => setHabitId(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                <option value="">Nessuna abitudine</option>
                {selectableHabits.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.title}
                  </option>
                ))}
              </select>
            </div>

            {/* Ricorrenza */}
            <div className="rounded-xl border border-zinc-200 bg-zinc-50/70 p-3 space-y-3">
              <div className="flex items-center justify-between">
                <label
                  htmlFor="task-recurrence-preset"
                  className="flex items-center gap-1.5 text-xs font-medium text-zinc-700"
                >
                  <Repeat className="h-3.5 w-3.5 text-indigo-600" />
                  Ricorrenza
                </label>
                {recurrencePreset !== "none" && (
                  <button
                    type="button"
                    onClick={() => handlePresetChange("none")}
                    className="text-[11px] font-medium text-zinc-500 hover:text-red-600"
                  >
                    Rimuovi ricorrenza
                  </button>
                )}
              </div>

              <select
                id="task-recurrence-preset"
                value={recurrencePreset}
                onChange={(e) =>
                  handlePresetChange(e.target.value as RecurrencePreset)
                }
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                <option value="none">Nessuna</option>
                <option value="daily">Ogni giorno</option>
                <option value="weekdays">Giorni feriali (lun-ven)</option>
                <option value="weekends">Ogni weekend</option>
                <option value="weekly">Ogni settimana</option>
                <option value="monthly">Ogni mese</option>
                <option value="yearly">Ogni anno</option>
                <option value="custom">Personalizzata</option>
              </select>

              {recurrencePreset === "custom" && (
                <div className="space-y-3 border-t border-zinc-200/80 pt-3">
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label
                        htmlFor="recurrence-interval"
                        className="mb-1 block text-[11px] font-medium text-zinc-600"
                      >
                        Ogni
                      </label>
                      <input
                        id="recurrence-interval"
                        type="number"
                        min={1}
                        value={recInterval}
                        onChange={(e) => setRecInterval(e.target.value)}
                        className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="recurrence-frequency"
                        className="mb-1 block text-[11px] font-medium text-zinc-600"
                      >
                        Frequenza
                      </label>
                      <select
                        id="recurrence-frequency"
                        value={recFrequency}
                        onChange={(e) =>
                          setRecFrequency(e.target.value as RecurrenceFrequency)
                        }
                        className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                      >
                        <option value="daily">Giorni</option>
                        <option value="weekdays">Giorni feriali</option>
                        <option value="weekends">Weekend</option>
                        <option value="weekly">Settimane</option>
                        <option value="monthly">Mesi</option>
                        <option value="yearly">Anni</option>
                      </select>
                    </div>
                  </div>

                  {recFrequency === "weekly" && (
                    <div>
                      <span className="mb-1.5 block text-[11px] font-medium text-zinc-600">
                        Giorni della settimana
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {WEEKDAY_PILLS.map((pill) => {
                          const active = recWeekdays.includes(pill.value);
                          return (
                            <button
                              key={pill.value}
                              type="button"
                              aria-pressed={active}
                              onClick={() => toggleWeekday(pill.value)}
                              className={`rounded-md px-2 py-1 text-xs font-medium transition-colors ${
                                active
                                  ? "bg-indigo-600 text-white"
                                  : "border border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-100"
                              }`}
                            >
                              {pill.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {recFrequency === "monthly" && (
                    <div className="space-y-2">
                      <div>
                        <label
                          htmlFor="recurrence-monthly-mode"
                          className="mb-1 block text-[11px] font-medium text-zinc-600"
                        >
                          Modalità mensile
                        </label>
                        <select
                          id="recurrence-monthly-mode"
                          value={recMonthlyMode}
                          onChange={(e) =>
                            setRecMonthlyMode(e.target.value as MonthlyMode)
                          }
                          className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                        >
                          <option value="day_of_month">Giorno del mese</option>
                          <option value="ordinal">Giorno ordinale</option>
                        </select>
                      </div>

                      {recMonthlyMode === "day_of_month" ? (
                        <div>
                          <label
                            htmlFor="recurrence-day-of-month"
                            className="mb-1 block text-[11px] font-medium text-zinc-600"
                          >
                            Giorno (1-31)
                          </label>
                          <input
                            id="recurrence-day-of-month"
                            type="number"
                            min={1}
                            max={31}
                            value={recDayOfMonth}
                            onChange={(e) => setRecDayOfMonth(e.target.value)}
                            placeholder="es. 15"
                            className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                          />
                        </div>
                      ) : (
                        <div className="grid grid-cols-2 gap-2">
                          <div>
                            <label
                              htmlFor="recurrence-ordinal"
                              className="mb-1 block text-[11px] font-medium text-zinc-600"
                            >
                              Ordine
                            </label>
                            <select
                              id="recurrence-ordinal"
                              value={recOrdinal}
                              onChange={(e) => setRecOrdinal(e.target.value)}
                              className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                            >
                              <option value="1">Primo</option>
                              <option value="2">Secondo</option>
                              <option value="3">Terzo</option>
                              <option value="4">Quarto</option>
                              <option value="-1">Ultimo</option>
                            </select>
                          </div>
                          <div>
                            <label
                              htmlFor="recurrence-ordinal-weekday"
                              className="mb-1 block text-[11px] font-medium text-zinc-600"
                            >
                              Giorno
                            </label>
                            <select
                              id="recurrence-ordinal-weekday"
                              value={recOrdinalWeekday}
                              onChange={(e) =>
                                setRecOrdinalWeekday(e.target.value)
                              }
                              className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                            >
                              <option value="">Giorno del mese</option>
                              <option value="0">Lunedì</option>
                              <option value="1">Martedì</option>
                              <option value="2">Mercoledì</option>
                              <option value="3">Giovedì</option>
                              <option value="4">Venerdì</option>
                              <option value="5">Sabato</option>
                              <option value="6">Domenica</option>
                            </select>
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label
                        htmlFor="recurrence-end-type"
                        className="mb-1 block text-[11px] font-medium text-zinc-600"
                      >
                        Fine ricorrenza
                      </label>
                      <select
                        id="recurrence-end-type"
                        value={recEndType}
                        onChange={(e) =>
                          setRecEndType(e.target.value as EndConditionType)
                        }
                        className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                      >
                        <option value="never">Mai</option>
                        <option value="end_date">Fino al</option>
                        <option value="max_occurrences">Max volte</option>
                      </select>
                    </div>

                    {recEndType === "end_date" && (
                      <div>
                        <label
                          htmlFor="recurrence-end-date"
                          className="mb-1 block text-[11px] font-medium text-zinc-600"
                        >
                          Data fine
                        </label>
                        <input
                          id="recurrence-end-date"
                          type="date"
                          value={recEndDate}
                          onChange={(e) => setRecEndDate(e.target.value)}
                          className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                        />
                      </div>
                    )}

                    {recEndType === "max_occurrences" && (
                      <div>
                        <label
                          htmlFor="recurrence-max-occurrences"
                          className="mb-1 block text-[11px] font-medium text-zinc-600"
                        >
                          Numero massimo
                        </label>
                        <input
                          id="recurrence-max-occurrences"
                          type="number"
                          min={1}
                          value={recMaxOccurrences}
                          onChange={(e) =>
                            setRecMaxOccurrences(e.target.value)
                          }
                          placeholder="es. 10"
                          className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                        />
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Luogo / Missione */}
            <LocationPicker
              value={location}
              onChange={setLocation}
              defaultAreaId={areaId || null}
              fallbackPlace={task.place}
              onManagePlaces={() => setPlacesDrawerOpen(true)}
            />

            {/* Note Wiki collegate */}
            <LinkedWikiNotesSection
              entityType="task"
              entityId={task.id}
              defaultNoteTitle={task.title}
            />
          </div>

          <div className="mt-6 flex items-center justify-between border-t border-zinc-100 pt-4">
            <button
              type="button"
              onClick={handleDelete}
              disabled={deleteTask.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-medium text-red-600 hover:bg-red-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Elimina
            </button>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg px-3 py-2 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
              >
                Annulla
              </button>
              <button
                type="submit"
                disabled={updateTask.isPending || !title.trim()}
                className="rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
              >
                {updateTask.isPending ? "Salvo..." : "Salva modifiche"}
              </button>
            </div>
          </div>
        </form>
      </aside>
    </div>

    <PlacesManagerDrawer
      open={placesDrawerOpen}
      onClose={() => setPlacesDrawerOpen(false)}
      onPlaceCreated={(created) => {
        setLocation({
          place_id: created.id,
          location_name: null,
          location_address: null,
          location_lat: null,
          location_lng: null,
          location_radius_meters: created.radius_meters,
          location_monogram: created.monogram,
        });
      }}
    />
    </>
  );
}
