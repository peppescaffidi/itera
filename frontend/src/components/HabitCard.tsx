"use client";

import React, { useState } from "react";
import {
  Activity,
  Check,
  FolderKanban,
  Link2,
  Minus,
  Plus,
  Snowflake,
  Target,
} from "lucide-react";
import { useFreezeHabit, useLogHabit } from "@/lib/hooks";
import type { HabitDayCellOut, HabitOut, HabitPeriodStatus } from "@/lib/types";
import { HabitIcon } from "./HabitIcon";
import { useToast } from "./Providers";

interface HabitCardProps {
  habit: HabitOut;
  onSelect: (habit: HabitOut) => void;
}

const WEEKDAY_SHORT = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"];

function formatNumber(n: number): string {
  return Number.isInteger(n) ? String(n) : String(Number(n.toFixed(1)));
}

function formatCadenceTarget(habit: HabitOut): string {
  let cadence = "Ogni giorno";
  if (habit.cadence_type === "weekly") {
    const unit = habit.unit ? ` ${habit.unit}` : "";
    cadence = `${formatNumber(habit.target_value)}x / settimana${unit}`;
    if (habit.direction === "at_most") {
      return `Limite: ≤ ${formatNumber(habit.target_value)}${unit} / sett.`;
    }
    return cadence;
  }
  if (habit.cadence_type === "weekdays" && habit.target_weekdays?.length) {
    cadence = habit.target_weekdays
      .map((d) => WEEKDAY_SHORT[d] ?? "")
      .filter(Boolean)
      .join(", ");
  }

  const unit = habit.unit ? ` ${habit.unit}` : "";
  if (habit.direction === "at_most") {
    return `${cadence} · Limite: ≤ ${formatNumber(habit.target_value)}${unit}`;
  }
  if (habit.metric_type === "boolean") {
    return cadence;
  }
  return `${cadence} · ≥ ${formatNumber(habit.target_value)}${unit}`;
}

function dotColorClass(status: HabitPeriodStatus): string {
  switch (status) {
    case "completed":
    case "on_track":
      return "bg-emerald-500";
    case "partial":
    case "in_progress":
      return "bg-amber-400";
    case "exceeded":
      return "bg-red-500";
    case "frozen":
      return "bg-sky-400";
    case "missed":
      return "bg-rose-200";
    case "paused":
      return "bg-zinc-200 ring-1 ring-zinc-300";
    default:
      return "bg-zinc-200";
  }
}

export function HabitCard({ habit, onSelect }: HabitCardProps) {
  const logHabit = useLogHabit();
  const freezeHabit = useFreezeHabit();
  const { showToast } = useToast();
  const [quantityInput, setQuantityInput] = useState("");
  const [showQuantityEditor, setShowQuantityEditor] = useState(false);

  const isBooleanPositive =
    habit.metric_type === "boolean" && habit.direction === "at_least";
  const isAtMost = habit.direction === "at_most";
  const isQuantitativePositive =
    !isBooleanPositive && !isAtMost;

  const isDoneToday =
    habit.today_status === "completed" ||
    habit.current_period_status === "completed";
  const isPausedOrArchived = habit.status !== "active";

  const handleBooleanToggle = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (habit.today_status === "completed" && habit.today_has_task_log) {
      showToast(
        "Completata tramite task: riapri il task per annullare",
        "info"
      );
      return;
    }
    const nextValue = habit.today_status === "completed" ? 0 : 1;
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "set", value: nextValue },
      });
    } catch {
      showToast("Errore nell'aggiornamento abitudine", "error");
    }
  };

  const handleIncrement = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "increment", value: 1 },
      });
    } catch {
      showToast("Errore nella registrazione", "error");
    }
  };

  const handleDecrement = async (e: React.MouseEvent) => {
    e.stopPropagation();
    const nextValue = Math.max(0, habit.today_value - 1);
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "set", value: nextValue },
      });
    } catch {
      showToast("Errore nella registrazione", "error");
    }
  };

  const handleConfirmZero = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "set", value: 0 },
      });
    } catch {
      showToast("Errore nella registrazione", "error");
    }
  };

  const handleQuantitySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const parsed = Number(quantityInput.replace(",", "."));
    if (!Number.isFinite(parsed) || parsed < 0) return;
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "set", value: parsed },
      });
      setShowQuantityEditor(false);
      setQuantityInput("");
    } catch {
      showToast("Errore nel salvataggio valore", "error");
    }
  };

  const handleFreeze = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await freezeHabit.mutateAsync({
        id: habit.id,
        data: {
          log_date: habit.previous_missed_date ?? undefined,
        },
      });
      showToast("Freeze applicato! Streak protetta.", "success");
    } catch {
      showToast("Impossibile applicare il freeze", "error");
    }
  };

  const streakLabel =
    habit.streak_unit === "weeks"
      ? `${habit.current_streak} sett.`
      : `${habit.current_streak}g`;

  const progressPct = Math.min(
    100,
    Math.round(habit.current_period_progress * 100)
  );

  const limitStatus =
    habit.cadence_type === "weekly"
      ? habit.current_period_status
      : habit.today_status;
  const limitValue =
    habit.cadence_type === "weekly"
      ? habit.current_period_value
      : habit.today_value;
  const limitTarget =
    habit.cadence_type === "weekly"
      ? habit.current_period_target
      : habit.target_value;

  // Limit habit status styling
  const limitStatusPill = (() => {
    if (!isAtMost) return null;
    if (limitStatus === "exceeded") {
      return (
        <span className="rounded-full bg-red-100 px-2 py-0.5 text-[11px] font-semibold text-red-700">
          Superato ({formatNumber(limitValue)}/{formatNumber(limitTarget)})
        </span>
      );
    }
    if (limitStatus === "completed" || limitStatus === "on_track") {
      return (
        <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
          Rispettato ({formatNumber(limitValue)}/{formatNumber(limitTarget)})
        </span>
      );
    }
    return (
      <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600">
        Da confermare
      </span>
    );
  })();

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={`Apri dettagli ${habit.title}`}
      onClick={() => onSelect(habit)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(habit);
        }
      }}
      className={`group flex flex-col justify-between gap-3 rounded-2xl border bg-white p-4 text-left shadow-xs transition-all hover:border-zinc-300 hover:shadow-sm ${
        limitStatus === "exceeded"
          ? "border-red-200 bg-red-50/20"
          : isDoneToday
          ? "border-emerald-200/80"
          : "border-zinc-200"
      } ${isPausedOrArchived ? "opacity-75" : ""}`}
    >
      {/* Top row: Icon + Title + Inline Action */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <div
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white shadow-xs"
            style={{ backgroundColor: habit.color || "#10b981" }}
          >
            <HabitIcon name={habit.icon} className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <h3 className="truncate text-sm font-semibold text-zinc-900">
                {habit.title}
              </h3>
              {habit.today_has_task_log && (
                <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-medium text-indigo-700">
                  via Task
                </span>
              )}
              {habit.status === "paused" && (
                <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] font-medium text-zinc-600">
                  In pausa
                </span>
              )}
              {habit.status === "archived" && (
                <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] font-medium text-zinc-500">
                  Archiviata
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-zinc-500">
              {formatCadenceTarget(habit)}
            </p>
          </div>
        </div>

        {/* Inline Quick Check-in Controls */}
        {!isPausedOrArchived && (
          <div
            className="flex shrink-0 items-center gap-1.5"
            onClick={(e) => e.stopPropagation()}
          >
            {isBooleanPositive && (
              <button
                type="button"
                onClick={handleBooleanToggle}
                disabled={logHabit.isPending}
                aria-label={
                  habit.today_status === "completed"
                    ? `Annulla completamento ${habit.title}`
                    : `Completa ${habit.title}`
                }
                aria-pressed={habit.today_status === "completed"}
                className={`flex h-9 w-9 items-center justify-center rounded-xl border transition-all ${
                  habit.today_status === "completed"
                    ? "border-emerald-600 bg-emerald-600 text-white shadow-xs"
                    : "border-zinc-200 bg-zinc-50 text-zinc-400 hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-600"
                }`}
              >
                <Check className="h-4 w-4" strokeWidth={2.5} />
              </button>
            )}

            {isQuantitativePositive && (
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={handleDecrement}
                  disabled={logHabit.isPending || habit.today_value <= 0}
                  aria-label={`Diminuisci ${habit.title}`}
                  className="flex h-8 w-8 items-center justify-center rounded-lg border border-zinc-200 bg-white text-zinc-600 transition-colors hover:bg-zinc-100 disabled:opacity-40"
                >
                  <Minus className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={handleIncrement}
                  disabled={logHabit.isPending}
                  aria-label={`Aumenta ${habit.title}`}
                  className="flex h-8 w-8 items-center justify-center rounded-lg border border-zinc-900 bg-zinc-900 text-white transition-colors hover:bg-zinc-800 disabled:opacity-40"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            {isAtMost && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleConfirmZero}
                  disabled={logHabit.isPending}
                  className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                    limitStatus === "completed" || limitStatus === "on_track"
                      ? "border-emerald-600 bg-emerald-600 text-white"
                      : "border-zinc-200 bg-white text-zinc-700 hover:border-emerald-400 hover:bg-emerald-50"
                  }`}
                >
                  Rispettato (0)
                </button>
                <button
                  type="button"
                  onClick={handleIncrement}
                  disabled={logHabit.isPending}
                  aria-label={`Registra +1 ${habit.title}`}
                  className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-700 transition-colors hover:border-red-300 hover:bg-red-50 hover:text-red-700"
                >
                  +1
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Quantitative Progress Bar + Quick Numeric Input */}
      {isQuantitativePositive && (
        <div className="space-y-1.5" onClick={(e) => e.stopPropagation()}>
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium tabular-nums text-zinc-700">
              {formatNumber(habit.current_period_value)} /{" "}
              {formatNumber(habit.current_period_target)}
              {habit.unit ? ` ${habit.unit}` : ""}
            </span>
            {habit.metric_type === "quantity" && !isPausedOrArchived && (
              <button
                type="button"
                onClick={() => {
                  setQuantityInput(
                    habit.today_value > 0 ? String(habit.today_value) : ""
                  );
                  setShowQuantityEditor((v) => !v);
                }}
                className="text-[11px] font-medium text-zinc-500 underline-offset-2 hover:text-zinc-900 hover:underline"
              >
                {showQuantityEditor ? "Chiudi" : "Inserisci valore"}
              </button>
            )}
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
            <div
              className="h-full rounded-full transition-all duration-300"
              style={{
                width: `${progressPct}%`,
                backgroundColor:
                  habit.current_period_status === "completed"
                    ? "#10b981"
                    : habit.color || "#10b981",
              }}
            />
          </div>
          {showQuantityEditor && (
            <form
              onSubmit={handleQuantitySubmit}
              className="mt-1.5 flex items-center gap-1.5"
            >
              <input
                type="number"
                step="any"
                min="0"
                value={quantityInput}
                onChange={(e) => setQuantityInput(e.target.value)}
                placeholder={habit.unit ? `Es. ${habit.target_value} ${habit.unit}` : "Valore"}
                aria-label={`Valore giornaliero ${habit.title}`}
                className="w-28 rounded-lg border border-zinc-300 px-2 py-1 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
              />
              <button
                type="submit"
                disabled={logHabit.isPending}
                className="rounded-lg bg-zinc-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-zinc-800"
              >
                Salva
              </button>
            </form>
          )}
        </div>
      )}

      {/* Limit status pill row */}
      {isAtMost && limitStatusPill && (
        <div className="flex items-center gap-2">{limitStatusPill}</div>
      )}

      {/* Context Pills: Area / Goal / Linked Project / Linked Tasks / Apple Health */}
      {(habit.area_name ||
        habit.goal_title ||
        habit.linked_project_name ||
        habit.linked_tasks_count > 0 ||
        habit.health_metric_key) && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          {habit.area_name && (
            <span className="rounded-full bg-zinc-100 px-2 py-0.5 font-medium text-zinc-600">
              {habit.area_name}
            </span>
          )}
          {habit.goal_title && (
            <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 font-medium text-rose-700">
              <Target className="h-3 w-3" />
              {habit.goal_title}
            </span>
          )}
          {habit.linked_project_name && (
            <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 font-medium text-blue-700">
              <FolderKanban className="h-3 w-3" />
              Progetto: {habit.linked_project_name}
            </span>
          )}
          {habit.linked_tasks_count > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700">
              <Link2 className="h-3 w-3" />
              {habit.linked_tasks_count} task
            </span>
          )}
          {habit.health_metric_key && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
              <Activity className="h-3 w-3" />
              Apple Health
            </span>
          )}
        </div>
      )}

      {/* Footer: Streak, 30d Adherence, 7-day dots, Freeze CTA */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-zinc-100 pt-2.5 text-xs">
        <div className="flex items-center gap-2.5">
          <span
            className={`inline-flex items-center gap-1 font-semibold tabular-nums ${
              habit.current_streak > 0 ? "text-orange-600" : "text-zinc-400"
            }`}
          >
            🔥 {streakLabel}
          </span>
          <span className="text-zinc-400">·</span>
          <span className="tabular-nums text-zinc-500">
            {Math.round(habit.adherence_30d)}% (30g)
          </span>
        </div>

        <div className="flex items-center gap-2">
          {habit.can_freeze_previous_period && !isPausedOrArchived && (
            <button
              type="button"
              onClick={handleFreeze}
              disabled={freezeHabit.isPending}
              className="inline-flex items-center gap-1 rounded-full bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-700 transition-colors hover:bg-sky-100"
            >
              <Snowflake className="h-3 w-3" />
              Usa Freeze ❄️
            </button>
          )}
          <div
            className="flex items-center gap-1"
            aria-label="Ultimi 7 giorni"
          >
            {habit.recent_history.slice(-7).map((cell: HabitDayCellOut) => (
              <span
                key={cell.date}
                title={`${cell.date}: ${cell.status}`}
                className={`h-2 w-2 rounded-full ${dotColorClass(cell.status)}`}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
