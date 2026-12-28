"use client";

import React, { useMemo, useState } from "react";
import {
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Pencil,
} from "lucide-react";
import { usePatchWeeklyReviewGoal, useWeeklyReviews } from "@/lib/hooks";
import type { WeeklyReviewOut } from "@/lib/types";

export interface WeeklyReviewHistoryProps {
  currentWeekStartDate?: string;
  onEditReview?: (review: WeeklyReviewOut) => void;
  onStartPastReview?: (referenceDate: string) => void;
  onReviewPatched?: (updated: WeeklyReviewOut) => void;
  isOpeningPastWeek?: boolean;
}

function formatLocalISO(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function parseLocalISO(isoDate: string): Date {
  const [y, m, d] = isoDate.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function getLocalMondayISO(date = new Date()): string {
  const day = date.getDay(); // 0=Sun .. 6=Sat
  const diffToMonday = day === 0 ? -6 : 1 - day;
  const monday = new Date(
    date.getFullYear(),
    date.getMonth(),
    date.getDate() + diffToMonday
  );
  return formatLocalISO(monday);
}

function addDaysISO(isoDate: string, days: number): string {
  const d = parseLocalISO(isoDate);
  d.setDate(d.getDate() + days);
  return formatLocalISO(d);
}

function getRecentMissingWeeks(
  currentWeekStart: string,
  reviews: WeeklyReviewOut[],
  maxWeeks = 8
): string[] {
  const existing = new Set(reviews.map((r) => r.week_start_date));
  const missing: string[] = [];
  for (let i = 1; i <= maxWeeks; i += 1) {
    const weekStart = addDaysISO(currentWeekStart, -7 * i);
    if (!existing.has(weekStart)) {
      missing.push(weekStart);
    }
  }
  return missing;
}

/**
 * Displays past weekly reviews, missing recent weeks to backfill,
 * a date picker for arbitrary past weeks, and inline goal completion/note editing.
 */
export function WeeklyReviewHistory({
  currentWeekStartDate,
  onEditReview,
  onStartPastReview,
  onReviewPatched,
  isOpeningPastWeek = false,
}: WeeklyReviewHistoryProps) {
  const { data: reviews = [], isLoading } = useWeeklyReviews();
  const patchGoal = usePatchWeeklyReviewGoal();

  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [editingNoteKey, setEditingNoteKey] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState<string>("");

  const effectiveCurrentWeekStart = useMemo(
    () => currentWeekStartDate || getLocalMondayISO(),
    [currentWeekStartDate]
  );

  const maxPastDate = useMemo(
    () => addDaysISO(effectiveCurrentWeekStart, -1),
    [effectiveCurrentWeekStart]
  );

  const missingWeeks = useMemo(
    () => getRecentMissingWeeks(effectiveCurrentWeekStart, reviews, 8),
    [effectiveCurrentWeekStart, reviews]
  );

  if (isLoading) {
    return (
      <div className="space-y-2">
        {[1, 2].map((n) => (
          <div key={n} className="h-16 animate-pulse rounded-xl bg-zinc-200/60" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {missingWeeks.length > 0 && (
        <section className="rounded-xl border border-zinc-200 bg-white p-4">
          <h2 className="text-sm font-semibold text-zinc-900">
            Settimane recenti da compilare
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500">
            Ultime 8 settimane precedenti senza Weekly Review registrata.
          </p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {missingWeeks.map((weekStart) => (
              <div
                key={weekStart}
                className="flex items-center justify-between rounded-lg border border-zinc-100 bg-zinc-50 px-3 py-2 text-xs"
              >
                <span className="font-medium text-zinc-700">
                  Settimana del {weekStart}
                </span>
                <button
                  type="button"
                  disabled={isOpeningPastWeek}
                  onClick={() => onStartPastReview?.(weekStart)}
                  className="rounded-md bg-teal-600 px-2.5 py-1 font-medium text-white transition-colors hover:bg-teal-700 disabled:opacity-50"
                >
                  Compila review
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="rounded-xl border border-zinc-200 bg-white p-4">
        <label
          htmlFor="past-week-date-input"
          className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900"
        >
          <Calendar className="h-4 w-4 text-teal-600" />
          Compila un&apos;altra settimana passata
        </label>
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <input
            id="past-week-date-input"
            type="date"
            max={maxPastDate}
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs text-zinc-800 focus:border-teal-500 focus:outline-none"
          />
          <button
            type="button"
            disabled={!selectedDate || isOpeningPastWeek}
            onClick={() => {
              if (selectedDate) onStartPastReview?.(selectedDate);
            }}
            className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-zinc-800 disabled:opacity-50"
          >
            Apri review
          </button>
        </div>
      </section>

      {reviews.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 p-8 text-center text-sm text-zinc-500">
          Nessuna revisione settimanale registrata finora.
        </div>
      ) : (
        <div className="space-y-3">
          {reviews.map((rev) => {
            const isExpanded = expandedId === rev.id;
            return (
              <div
                key={rev.id}
                className="overflow-hidden rounded-xl border border-zinc-200 bg-white"
              >
                <div className="flex items-center justify-between px-4 py-3 hover:bg-zinc-50">
                  <button
                    type="button"
                    onClick={() => setExpandedId(isExpanded ? null : rev.id)}
                    className="flex flex-1 items-center gap-2.5 text-left"
                  >
                    {isExpanded ? (
                      <ChevronDown className="h-4 w-4 text-zinc-400" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-zinc-400" />
                    )}
                    <span className="text-sm font-semibold text-zinc-900">
                      Settimana del {rev.week_start_date}
                    </span>
                  </button>

                  <div className="flex items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        rev.status === "completed"
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {rev.status === "completed" ? (
                        <>
                          <CheckCircle2 className="h-3 w-3" />
                          Completata
                        </>
                      ) : (
                        <>
                          <Clock className="h-3 w-3" />
                          In corso
                        </>
                      )}
                    </span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onEditReview?.(rev);
                      }}
                      className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100"
                    >
                      <Pencil className="h-3 w-3" />
                      {rev.status === "in_progress" ? "Riprendi" : "Modifica"}
                    </button>
                  </div>
                </div>

                {isExpanded && (
                  <div className="space-y-3 border-t border-zinc-100 bg-zinc-50/50 px-4 py-3 text-xs text-zinc-700">
                    {rev.went_well && (
                      <div>
                        <span className="font-semibold text-zinc-900">
                          Cosa è andato bene:
                        </span>
                        <p className="mt-0.5 whitespace-pre-wrap">
                          {rev.went_well}
                        </p>
                      </div>
                    )}
                    {rev.stop_doing && (
                      <div>
                        <span className="font-semibold text-zinc-900">
                          Smettere di fare:
                        </span>
                        <p className="mt-0.5 whitespace-pre-wrap">
                          {rev.stop_doing}
                        </p>
                      </div>
                    )}
                    {rev.start_doing && (
                      <div>
                        <span className="font-semibold text-zinc-900">
                          Iniziare a fare:
                        </span>
                        <p className="mt-0.5 whitespace-pre-wrap">
                          {rev.start_doing}
                        </p>
                      </div>
                    )}
                    {rev.weekly_goals.length > 0 && (
                      <div>
                        <span className="font-semibold text-zinc-900">
                          Obiettivi della settimana:
                        </span>
                        <ul className="mt-1.5 space-y-2">
                          {rev.weekly_goals.map((g) => {
                            const noteKey = `${rev.id}:${g.id}`;
                            const isEditingNote = editingNoteKey === noteKey;
                            return (
                              <li
                                key={g.id}
                                className="rounded-lg border border-zinc-200/80 bg-white px-3 py-2"
                              >
                                <div className="flex items-start justify-between gap-2">
                                  <label className="flex flex-1 cursor-pointer items-start gap-2">
                                    <input
                                      type="checkbox"
                                      checked={g.completed}
                                      onChange={() =>
                                        patchGoal.mutate(
                                          {
                                            reviewId: rev.id,
                                            goalId: g.id,
                                            data: { completed: !g.completed },
                                          },
                                          {
                                            onSuccess: (updated) => {
                                              onReviewPatched?.(updated);
                                            },
                                          }
                                        )
                                      }
                                      className="mt-0.5 h-3.5 w-3.5 rounded border-zinc-300 text-teal-600 focus:ring-teal-500"
                                    />
                                    <span
                                      className={
                                        g.completed
                                          ? "line-through text-zinc-400"
                                          : "text-zinc-800"
                                      }
                                    >
                                      {g.text}
                                    </span>
                                  </label>

                                  {!isEditingNote && (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setEditingNoteKey(noteKey);
                                        setNoteDraft(g.notes ?? "");
                                      }}
                                      className="shrink-0 text-[11px] font-medium text-teal-700 hover:underline"
                                    >
                                      {g.notes ? "Modifica nota" : "Aggiungi nota"}
                                    </button>
                                  )}
                                </div>

                                {!isEditingNote && g.notes && (
                                  <p className="mt-1 pl-5 text-[11px] whitespace-pre-wrap text-zinc-500">
                                    {g.notes}
                                  </p>
                                )}

                                {isEditingNote && (
                                  <div className="mt-2 space-y-1.5 pl-5">
                                    <textarea
                                      rows={2}
                                      value={noteDraft}
                                      onChange={(e) =>
                                        setNoteDraft(e.target.value)
                                      }
                                      placeholder="Aggiungi una nota..."
                                      className="w-full rounded-md border border-zinc-200 px-2 py-1 text-xs text-zinc-800 focus:border-teal-500 focus:outline-none"
                                    />
                                    <div className="flex items-center gap-2">
                                      <button
                                        type="button"
                                        onClick={() => {
                                          const trimmed = noteDraft.trim();
                                          patchGoal.mutate(
                                            {
                                              reviewId: rev.id,
                                              goalId: g.id,
                                              data: {
                                                notes: trimmed || null,
                                              },
                                            },
                                            {
                                              onSuccess: (updated) => {
                                                onReviewPatched?.(updated);
                                                setEditingNoteKey(null);
                                              },
                                            }
                                          );
                                        }}
                                        className="rounded bg-teal-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-teal-700"
                                      >
                                        Salva nota
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => setEditingNoteKey(null)}
                                        className="rounded border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-600 hover:bg-zinc-50"
                                      >
                                        Annulla
                                      </button>
                                    </div>
                                  </div>
                                )}
                              </li>
                            );
                          })}
                        </ul>
                      </div>
                    )}
                    {!rev.went_well &&
                      !rev.stop_doing &&
                      !rev.start_doing &&
                      rev.weekly_goals.length === 0 && (
                        <p className="text-zinc-400">Nessuna nota salvata.</p>
                      )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
