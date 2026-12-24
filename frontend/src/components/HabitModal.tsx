"use client";

import React, { useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import {
  useAreas,
  useCreateHabit,
  useGoals,
  useUpdateHabit,
} from "@/lib/hooks";
import type {
  AreaWithProjects,
  GoalOut,
  HabitCadence,
  HabitCreate,
  HabitDirection,
  HabitMetricType,
  HabitOut,
  ProjectNode,
} from "@/lib/types";
import {
  HABIT_COLOR_SWATCHES,
  HABIT_ICON_OPTIONS,
  HabitIcon,
} from "./HabitIcon";
import { useToast } from "./Providers";

interface HabitModalProps {
  isOpen: boolean;
  onClose: () => void;
  habit?: HabitOut | null;
}

const EMPTY_AREAS: AreaWithProjects[] = [];
const EMPTY_GOALS: GoalOut[] = [];

const WEEKDAYS = [
  { value: 0, label: "Lun" },
  { value: 1, label: "Mar" },
  { value: 2, label: "Mer" },
  { value: 3, label: "Gio" },
  { value: 4, label: "Ven" },
  { value: 5, label: "Sab" },
  { value: 6, label: "Dom" },
];

const HEALTH_KEY_SUGGESTIONS = [
  "sleep_hours",
  "workout_count",
  "workout_minutes",
  "steps",
  "mindful_minutes",
];

interface PresetConfig {
  id: string;
  label: string;
  subtitle: string;
  cadence_type: HabitCadence;
  metric_type: HabitMetricType;
  direction: HabitDirection;
  target_value: number;
  unit: string;
  icon: string;
  color: string;
}

const PRESETS: PresetConfig[] = [
  {
    id: "boolean_daily",
    label: "Giornaliera sì/no",
    subtitle: "Es. Meditazione, Lettura",
    cadence_type: "daily",
    metric_type: "boolean",
    direction: "at_least",
    target_value: 1,
    unit: "",
    icon: "check-circle",
    color: "#10b981",
  },
  {
    id: "weekly_count",
    label: "Frequenza settimanale",
    subtitle: "Es. 3x allenamento",
    cadence_type: "weekly",
    metric_type: "count",
    direction: "at_least",
    target_value: 3,
    unit: "volte",
    icon: "dumbbell",
    color: "#f97316",
  },
  {
    id: "quantity_health",
    label: "Quantitativa / Salute",
    subtitle: "Es. ≥ 7.5 ore di sonno",
    cadence_type: "daily",
    metric_type: "quantity",
    direction: "at_least",
    target_value: 7.5,
    unit: "ore",
    icon: "moon",
    color: "#6366f1",
  },
  {
    id: "limit_at_most",
    label: "Limite / Da ridurre",
    subtitle: "Es. ≤ 1 caffè al giorno",
    cadence_type: "daily",
    metric_type: "count",
    direction: "at_most",
    target_value: 1,
    unit: "caffè",
    icon: "coffee",
    color: "#ef4444",
  },
];

function flattenProjects(
  projects: ProjectNode[],
  areaName: string,
  prefix = ""
): Array<{ id: string; areaId: string; label: string }> {
  const result: Array<{ id: string; areaId: string; label: string }> = [];
  for (const p of projects) {
    if (p.is_archived) continue;
    const label = prefix ? `${prefix} / ${p.name}` : `${areaName} · ${p.name}`;
    result.push({ id: p.id, areaId: p.area_id, label });
    if (p.subprojects?.length) {
      result.push(...flattenProjects(p.subprojects, areaName, label));
    }
  }
  return result;
}

export function HabitModal({ isOpen, onClose, habit }: HabitModalProps) {
  const { data: areas = EMPTY_AREAS } = useAreas();
  const { data: goals = EMPTY_GOALS } = useGoals();
  const createHabit = useCreateHabit();
  const updateHabit = useUpdateHabit();
  const { showToast } = useToast();

  const isEditing = Boolean(habit);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [icon, setIcon] = useState("flame");
  const [color, setColor] = useState("#10b981");
  const [cadenceType, setCadenceType] = useState<HabitCadence>("daily");
  const [targetWeekdays, setTargetWeekdays] = useState<number[]>([0, 2, 4]);
  const [metricType, setMetricType] = useState<HabitMetricType>("boolean");
  const [direction, setDirection] = useState<HabitDirection>("at_least");
  const [targetValue, setTargetValue] = useState("1");
  const [unit, setUnit] = useState("");
  const [freezeAllowance, setFreezeAllowance] = useState("2");
  const [startDate, setStartDate] = useState("");
  const [areaId, setAreaId] = useState("");
  const [goalId, setGoalId] = useState("");
  const [linkedProjectId, setLinkedProjectId] = useState("");
  const [healthMetricKey, setHealthMetricKey] = useState("");
  const [error, setError] = useState<string | null>(null);

  const allProjects = useMemo(() => {
    return areas.flatMap((a) => flattenProjects(a.projects, a.name));
  }, [areas]);

  useEffect(() => {
    if (!isOpen) return;
    setError(null);
    if (habit) {
      setTitle(habit.title);
      setDescription(habit.description ?? "");
      setIcon(habit.icon || "flame");
      setColor(habit.color || "#10b981");
      setCadenceType(habit.cadence_type);
      setTargetWeekdays(
        habit.target_weekdays?.length ? habit.target_weekdays : [0, 2, 4]
      );
      setMetricType(habit.metric_type);
      setDirection(habit.direction);
      setTargetValue(String(habit.target_value));
      setUnit(habit.unit ?? "");
      setFreezeAllowance(String(habit.freeze_allowance_per_month));
      setStartDate(habit.start_date ?? "");
      setAreaId(habit.area_id ?? "");
      setGoalId(habit.goal_id ?? "");
      setLinkedProjectId(habit.linked_project_id ?? "");
      setHealthMetricKey(habit.health_metric_key ?? "");
    } else {
      setTitle("");
      setDescription("");
      setIcon("flame");
      setColor("#10b981");
      setCadenceType("daily");
      setTargetWeekdays([0, 2, 4]);
      setMetricType("boolean");
      setDirection("at_least");
      setTargetValue("1");
      setUnit("");
      const now = new Date();
      const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
      setFreezeAllowance("2");
      setStartDate(todayIso);
      setAreaId("");
      setGoalId("");
      setLinkedProjectId("");
      setHealthMetricKey("");
    }
  }, [isOpen, habit]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const applyPreset = (preset: PresetConfig) => {
    setCadenceType(preset.cadence_type);
    setMetricType(preset.metric_type);
    setDirection(preset.direction);
    setTargetValue(String(preset.target_value));
    setUnit(preset.unit);
    setIcon(preset.icon);
    setColor(preset.color);
  };

  const toggleWeekday = (day: number) => {
    setTargetWeekdays((prev) =>
      prev.includes(day)
        ? prev.filter((d) => d !== day)
        : [...prev, day].sort((a, b) => a - b)
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setError("Inserisci il nome dell'abitudine");
      return;
    }

    if (cadenceType === "weekdays" && targetWeekdays.length === 0) {
      setError("Seleziona almeno un giorno della settimana");
      return;
    }

    const parsedTarget = Number(targetValue.replace(",", "."));
    if (!Number.isFinite(parsedTarget)) {
      setError("Obiettivo numerico non valido");
      return;
    }
    if (direction === "at_least" && parsedTarget <= 0) {
      setError("L'obiettivo deve essere maggiore di 0");
      return;
    }
    if (direction === "at_most" && parsedTarget < 0) {
      setError("Il limite deve essere ≥ 0");
      return;
    }

    const parsedFreeze = Math.max(0, parseInt(freezeAllowance || "0", 10) || 0);

    const payload: HabitCreate = {
      title: trimmedTitle,
      description: description.trim() || null,
      icon,
      color,
      cadence_type: cadenceType,
      target_weekdays: cadenceType === "weekdays" ? targetWeekdays : null,
      metric_type: metricType,
      direction,
      target_value: parsedTarget,
      unit: unit.trim() || null,
      freeze_allowance_per_month: parsedFreeze,
      start_date: startDate || null,
      area_id: areaId || null,
      goal_id: goalId || null,
      linked_project_id: linkedProjectId || null,
      health_metric_key: healthMetricKey.trim() || null,
    };

    try {
      if (habit) {
        await updateHabit.mutateAsync({ id: habit.id, data: payload });
        showToast("Abitudine aggiornata", "success");
      } else {
        await createHabit.mutateAsync(payload);
        showToast("Abitudine creata", "success");
      }
      onClose();
    } catch {
      setError("Errore nel salvataggio dell'abitudine");
    }
  };

  const isPending = createHabit.isPending || updateHabit.isPending;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="habit-modal-title"
        onClick={(e) => e.stopPropagation()}
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl border border-zinc-200 bg-white p-6 shadow-xl"
      >
        <div className="mb-4 flex items-center justify-between">
          <h2
            id="habit-modal-title"
            className="text-base font-bold text-zinc-900"
          >
            {isEditing ? "Modifica abitudine" : "Nuova abitudine"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi modale"
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {!isEditing && (
          <div className="mb-5">
            <p className="mb-2 text-xs font-medium text-zinc-500">
              Preset rapidi
            </p>
            <div className="grid grid-cols-2 gap-2">
              {PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => applyPreset(preset)}
                  className="flex items-start gap-2.5 rounded-xl border border-zinc-200 bg-zinc-50/70 p-2.5 text-left transition-colors hover:border-zinc-400 hover:bg-zinc-100/70"
                >
                  <span
                    className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-white"
                    style={{ backgroundColor: preset.color }}
                  >
                    <HabitIcon name={preset.icon} className="h-4 w-4" />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-xs font-semibold text-zinc-900">
                      {preset.label}
                    </span>
                    <span className="block truncate text-[11px] text-zinc-500">
                      {preset.subtitle}
                    </span>
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
              {error}
            </div>
          )}

          <div>
            <label
              htmlFor="habit-title"
              className="mb-1 block text-xs font-medium text-zinc-700"
            >
              Nome abitudine *
            </label>
            <input
              id="habit-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Es. Leggere 20 minuti, Corsa, Max 1 caffè..."
              className="w-full rounded-xl border border-zinc-300 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-900 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="habit-description"
              className="mb-1 block text-xs font-medium text-zinc-700"
            >
              Descrizione / Motivazione
            </label>
            <textarea
              id="habit-description"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Perché è importante o quando farla..."
              className="w-full rounded-xl border border-zinc-300 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-900 focus:outline-none"
            />
          </div>

          {/* Icon & Color */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <span className="mb-1.5 block text-xs font-medium text-zinc-700">
                Icona
              </span>
              <div className="flex flex-wrap gap-1.5">
                {HABIT_ICON_OPTIONS.map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    title={opt.label}
                    aria-label={`Icona ${opt.label}`}
                    onClick={() => setIcon(opt.key)}
                    className={`flex h-8 w-8 items-center justify-center rounded-lg border transition-colors ${
                      icon === opt.key
                        ? "border-zinc-900 bg-zinc-900 text-white"
                        : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-100"
                    }`}
                  >
                    <HabitIcon name={opt.key} className="h-4 w-4" />
                  </button>
                ))}
              </div>
            </div>

            <div>
              <span className="mb-1.5 block text-xs font-medium text-zinc-700">
                Colore
              </span>
              <div className="flex flex-wrap gap-2">
                {HABIT_COLOR_SWATCHES.map((swatch) => (
                  <button
                    key={swatch}
                    type="button"
                    aria-label={`Colore ${swatch}`}
                    onClick={() => setColor(swatch)}
                    className={`h-7 w-7 rounded-full transition-transform ${
                      color === swatch
                        ? "scale-110 ring-2 ring-zinc-900 ring-offset-2"
                        : "hover:scale-105"
                    }`}
                    style={{ backgroundColor: swatch }}
                  />
                ))}
              </div>
            </div>
          </div>

          {/* Cadence */}
          <div>
            <span className="mb-1.5 block text-xs font-medium text-zinc-700">
              Cadenza
            </span>
            <div className="grid grid-cols-3 gap-2">
              {[
                { value: "daily" as const, label: "Giornaliera" },
                { value: "weekdays" as const, label: "Giorni fissi" },
                { value: "weekly" as const, label: "Settimanale" },
              ].map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setCadenceType(opt.value)}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition-colors ${
                    cadenceType === opt.value
                      ? "border-zinc-900 bg-zinc-900 text-white"
                      : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {cadenceType === "weekdays" && (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {WEEKDAYS.map((day) => {
                  const selected = targetWeekdays.includes(day.value);
                  return (
                    <button
                      key={day.value}
                      type="button"
                      onClick={() => toggleWeekday(day.value)}
                      aria-pressed={selected}
                      className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                        selected
                          ? "border-zinc-900 bg-zinc-900 text-white"
                          : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-100"
                      }`}
                    >
                      {day.label}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Metric, Direction, Target, Unit */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <label
                htmlFor="habit-metric-type"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Tipo metrica
              </label>
              <select
                id="habit-metric-type"
                value={metricType}
                onChange={(e) => {
                  const next = e.target.value as HabitMetricType;
                  setMetricType(next);
                  if (next === "boolean") {
                    setTargetValue(direction === "at_most" ? "0" : "1");
                  }
                }}
                className="w-full rounded-xl border border-zinc-300 bg-white px-2.5 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              >
                <option value="boolean">Sì / No</option>
                <option value="count">Conteggio</option>
                <option value="quantity">Quantità</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="habit-direction"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Direzione
              </label>
              <select
                id="habit-direction"
                value={direction}
                onChange={(e) =>
                  setDirection(e.target.value as HabitDirection)
                }
                className="w-full rounded-xl border border-zinc-300 bg-white px-2.5 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              >
                <option value="at_least">Almeno (≥)</option>
                <option value="at_most">Al massimo (≤)</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="habit-target-value"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Obiettivo
              </label>
              <input
                id="habit-target-value"
                type="number"
                step="any"
                min={direction === "at_most" ? "0" : "0.1"}
                value={targetValue}
                onChange={(e) => setTargetValue(e.target.value)}
                className="w-full rounded-xl border border-zinc-300 px-2.5 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="habit-unit"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Unità
              </label>
              <input
                id="habit-unit"
                type="text"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                placeholder="min, ore, volte..."
                className="w-full rounded-xl border border-zinc-300 px-2.5 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              />
            </div>
          </div>

          {/* GTD Links + Freeze */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="habit-area"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Area (opzionale)
              </label>
              <select
                id="habit-area"
                value={areaId}
                onChange={(e) => setAreaId(e.target.value)}
                className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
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
                htmlFor="habit-goal"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Obiettivo annuale (opzionale)
              </label>
              <select
                id="habit-goal"
                value={goalId}
                onChange={(e) => setGoalId(e.target.value)}
                className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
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
                htmlFor="habit-project"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Progetto collegato (opzionale)
              </label>
              <select
                id="habit-project"
                value={linkedProjectId}
                onChange={(e) => {
                  const pid = e.target.value;
                  setLinkedProjectId(pid);
                  if (pid && !areaId) {
                    const match = allProjects.find((p) => p.id === pid);
                    if (match) setAreaId(match.areaId);
                  }
                }}
                className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              >
                <option value="">Nessun progetto</option>
                {allProjects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="habit-freeze"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Freeze mensili consentiti
              </label>
              <input
                id="habit-freeze"
                type="number"
                min="0"
                max="10"
                value={freezeAllowance}
                onChange={(e) => setFreezeAllowance(e.target.value)}
                className="w-full rounded-xl border border-zinc-300 px-3 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="habit-start-date"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Data inizio abitudine
              </label>
              <input
                id="habit-start-date"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full rounded-xl border border-zinc-300 px-3 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              />
            </div>
          </div>

          {/* Apple Health Metric Key */}
          <div>
            <label
              htmlFor="habit-health-key"
              className="mb-1 block text-xs font-medium text-zinc-700"
            >
              Apple Health Metric Key (opzionale)
            </label>
            <input
              id="habit-health-key"
              type="text"
              value={healthMetricKey}
              onChange={(e) => setHealthMetricKey(e.target.value)}
              placeholder="Es. sleep_hours, workout_minutes..."
              className="w-full rounded-xl border border-zinc-300 px-3 py-2 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
            />
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {HEALTH_KEY_SUGGESTIONS.map((key) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setHealthMetricKey(key)}
                  className="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600 hover:bg-zinc-200"
                >
                  {key}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 border-t border-zinc-100 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-zinc-200 px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              Annulla
            </button>
            <button
              type="submit"
              disabled={isPending}
              className="rounded-xl bg-zinc-900 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-zinc-800 disabled:opacity-50"
            >
              {isPending
                ? "Salvataggio..."
                : isEditing
                ? "Salva modifiche"
                : "Crea abitudine"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
