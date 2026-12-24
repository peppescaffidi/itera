"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  Check,
  ChevronDown,
  ChevronUp,
  Flame,
  Plus,
  Snowflake,
} from "lucide-react";
import { useFreezeHabit, useHabitsToday, useLogHabit } from "@/lib/hooks";
import type { HabitOut } from "@/lib/types";
import { HabitIcon } from "./HabitIcon";
import { useToast } from "./Providers";

function formatNumber(n: number): string {
  return Number.isInteger(n) ? String(n) : String(Number(n.toFixed(1)));
}

function formatStreak(habit: HabitOut): string {
  return habit.streak_unit === "weeks"
    ? `${habit.current_streak} sett.`
    : `${habit.current_streak}g`;
}

export function TodayHabitsWidget() {
  const { data: summary, isLoading } = useHabitsToday();
  const logHabit = useLogHabit();
  const freezeHabit = useFreezeHabit();
  const { showToast } = useToast();
  const [expanded, setExpanded] = useState(true);
  const [editingHabitId, setEditingHabitId] = useState<string | null>(null);
  const [customValue, setCustomValue] = useState("");

  if (isLoading || !summary || summary.habits.length === 0) {
    return null;
  }

  const allDone =
    summary.due_today_count > 0 &&
    summary.completed_today_count >= summary.due_today_count;

  const handleToggleBoolean = async (habit: HabitOut) => {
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

  const handleIncrement = async (habit: HabitOut) => {
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "increment", value: 1 },
      });
    } catch {
      showToast("Errore nella registrazione", "error");
    }
  };

  const handleConfirmZero = async (habit: HabitOut) => {
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "set", value: 0 },
      });
    } catch {
      showToast("Errore nella registrazione", "error");
    }
  };

  const handleCustomSubmit = async (e: React.FormEvent, habit: HabitOut) => {
    e.preventDefault();
    const parsed = Number(customValue.replace(",", "."));
    if (!Number.isFinite(parsed) || parsed < 0) return;
    try {
      await logHabit.mutateAsync({
        id: habit.id,
        data: { mode: "set", value: parsed },
      });
      setEditingHabitId(null);
      setCustomValue("");
    } catch {
      showToast("Errore nel salvataggio valore", "error");
    }
  };

  const handleFreeze = async (habit: HabitOut) => {
    if (!habit.previous_missed_date) return;
    try {
      await freezeHabit.mutateAsync({
        id: habit.id,
        data: { log_date: habit.previous_missed_date },
      });
      showToast("Freeze applicato! Streak protetta.", "success");
    } catch {
      showToast("Impossibile applicare il freeze", "error");
    }
  };

  return (
    <section className="rounded-2xl border border-zinc-200/90 bg-gradient-to-br from-orange-50/40 via-white to-emerald-50/30 p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Flame className="h-4 w-4 text-orange-500" />
          <h2 className="text-sm font-semibold text-zinc-900">
            Abitudini di oggi
          </h2>
          <span
            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
              allDone
                ? "bg-emerald-100 text-emerald-700"
                : "bg-amber-100 text-amber-800"
            }`}
          >
            {summary.completed_today_count}/{summary.due_today_count}
          </span>
          {summary.at_risk_streak_count > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 text-[11px] font-medium text-sky-800">
              <Snowflake className="h-3 w-3" />
              {summary.at_risk_streak_count} a rischio
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/habits"
            className="text-xs font-medium text-emerald-700 hover:text-emerald-800 hover:underline"
          >
            Apri tracker
          </Link>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            aria-label={
              expanded
                ? "Comprimi Abitudini di oggi"
                : "Espandi Abitudini di oggi"
            }
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600"
          >
            {expanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </button>
        </div>
      </div>

      {expanded && (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {summary.habits.map((habit) => {
            const isBooleanPositive =
              habit.metric_type === "boolean" && habit.direction === "at_least";
            const isAtMost = habit.direction === "at_most";
            const isQuantitativePositive = !isBooleanPositive && !isAtMost;

            const isDone =
              habit.today_status === "completed" ||
              habit.current_period_status === "completed";
            const limitStatus =
              habit.cadence_type === "weekly"
                ? habit.current_period_status
                : habit.today_status;
            const isLimitSafe =
              limitStatus === "completed" || limitStatus === "on_track";
            const isLimitExceeded = limitStatus === "exceeded";

            const currentVal =
              habit.cadence_type === "weekly"
                ? habit.current_period_value
                : habit.today_value;
            const targetVal =
              habit.cadence_type === "weekly"
                ? habit.current_period_target
                : habit.target_value;
            const unitSuffix = habit.unit ? ` ${habit.unit}` : "";

            return (
              <div
                key={habit.id}
                className={`flex flex-col gap-2 rounded-xl border bg-white/90 px-3 py-2.5 transition-colors ${
                  isLimitExceeded
                    ? "border-red-200 bg-red-50/40"
                    : isDone || (isAtMost && isLimitSafe)
                    ? "border-emerald-200/80 bg-emerald-50/20"
                    : "border-zinc-200/80"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <div
                      className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-white"
                      style={{ backgroundColor: habit.color || "#10b981" }}
                    >
                      <HabitIcon name={habit.icon} className="h-3.5 w-3.5" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="truncate text-xs font-semibold text-zinc-900">
                          {habit.title}
                        </span>
                        {habit.today_has_task_log && (
                          <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">
                            via Task
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                        <span className="inline-flex items-center gap-0.5 font-medium text-orange-600">
                          <span aria-hidden="true">🔥</span>
                          {formatStreak(habit)}
                        </span>
                        {isQuantitativePositive && (
                          <span>
                            {formatNumber(currentVal)}/{formatNumber(targetVal)}
                            {unitSuffix}
                          </span>
                        )}
                        {isAtMost && (
                          <span
                            className={
                              isLimitExceeded
                                ? "font-medium text-red-600"
                                : isLimitSafe
                                ? "font-medium text-emerald-700"
                                : ""
                            }
                          >
                            {formatNumber(currentVal)}/
                            {formatNumber(targetVal)}
                            {unitSuffix}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1">
                    {habit.can_freeze_previous_period &&
                      habit.previous_missed_date && (
                        <button
                          type="button"
                          onClick={() => handleFreeze(habit)}
                          disabled={freezeHabit.isPending}
                          aria-label={`Freeze ${habit.title}`}
                          title="Usa freeze per proteggere la streak"
                          className="inline-flex items-center gap-1 rounded-lg border border-sky-200 bg-sky-50 px-2 py-1 text-[11px] font-medium text-sky-700 hover:bg-sky-100 disabled:opacity-50"
                        >
                          <span aria-hidden="true">❄️</span>
                          Freeze
                        </button>
                      )}

                    {isBooleanPositive && (
                      <button
                        type="button"
                        onClick={() => handleToggleBoolean(habit)}
                        disabled={logHabit.isPending}
                        aria-label={
                          habit.today_status === "completed"
                            ? `Annulla completamento ${habit.title}`
                            : `Completa ${habit.title}`
                        }
                        aria-pressed={habit.today_status === "completed"}
                        className={`flex h-7 w-7 items-center justify-center rounded-lg border transition-colors ${
                          habit.today_status === "completed"
                            ? "border-emerald-600 bg-emerald-600 text-white"
                            : "border-zinc-200 bg-white text-zinc-400 hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-600"
                        }`}
                      >
                        <Check className="h-3.5 w-3.5" strokeWidth={2.5} />
                      </button>
                    )}

                    {isQuantitativePositive && (
                      <>
                        {habit.metric_type === "quantity" &&
                          habit.target_value !== 1 && (
                            <button
                              type="button"
                              onClick={() => {
                                setEditingHabitId(
                                  editingHabitId === habit.id ? null : habit.id
                                );
                                setCustomValue(String(habit.today_value || ""));
                              }}
                              className="rounded-lg border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-50"
                            >
                              Valore
                            </button>
                          )}
                        <button
                          type="button"
                          onClick={() => handleIncrement(habit)}
                          disabled={logHabit.isPending}
                          aria-label={`Aumenta ${habit.title}`}
                          className="inline-flex h-7 items-center gap-0.5 rounded-lg bg-zinc-900 px-2 text-[11px] font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
                        >
                          <Plus className="h-3 w-3" />1
                        </button>
                      </>
                    )}

                    {isAtMost && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleConfirmZero(habit)}
                          disabled={logHabit.isPending}
                          aria-label="Rispettato (0)"
                          className={`rounded-lg border px-2 py-1 text-[11px] font-semibold transition-colors ${
                            isLimitSafe
                              ? "border-emerald-600 bg-emerald-600 text-white"
                              : isLimitExceeded
                              ? "border-red-200 bg-white text-red-700 hover:bg-red-50"
                              : "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                          }`}
                        >
                          0 ✓
                        </button>
                        <button
                          type="button"
                          onClick={() => handleIncrement(habit)}
                          disabled={logHabit.isPending}
                          aria-label={`Aumenta ${habit.title}`}
                          className={`rounded-lg border px-2 py-1 text-[11px] font-semibold transition-colors ${
                            isLimitExceeded
                              ? "border-red-300 bg-red-100 text-red-800 hover:bg-red-200"
                              : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                          }`}
                        >
                          +1
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {editingHabitId === habit.id && (
                  <form
                    onSubmit={(e) => handleCustomSubmit(e, habit)}
                    className="flex items-center gap-1.5 border-t border-zinc-100 pt-2"
                  >
                    <input
                      type="number"
                      step="any"
                      min={0}
                      value={customValue}
                      onChange={(e) => setCustomValue(e.target.value)}
                      placeholder={String(targetVal)}
                      className="w-24 rounded-md border border-zinc-200 px-2 py-1 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                    />
                    <button
                      type="submit"
                      disabled={logHabit.isPending}
                      className="rounded-md bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-700"
                    >
                      Salva
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await logHabit.mutateAsync({
                            id: habit.id,
                            data: { mode: "set", value: targetVal },
                          });
                          setEditingHabitId(null);
                        } catch {
                          showToast("Errore nel salvataggio valore", "error");
                        }
                      }}
                      className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-1 text-[11px] font-medium text-emerald-700 hover:bg-emerald-100"
                    >
                      Target ({formatNumber(targetVal)})
                    </button>
                  </form>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
