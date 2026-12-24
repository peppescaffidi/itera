"use client";

import React, { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Clock } from "lucide-react";
import { useWeeklyReviews } from "@/lib/hooks";

export function WeeklyReviewHistory() {
  const { data: reviews = [], isLoading } = useWeeklyReviews();
  const [expandedId, setExpandedId] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="space-y-2">
        {[1, 2].map((n) => (
          <div key={n} className="h-16 animate-pulse rounded-xl bg-zinc-200/60" />
        ))}
      </div>
    );
  }

  if (reviews.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 p-8 text-center text-sm text-zinc-500">
        Nessuna revisione settimanale registrata finora.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {reviews.map((rev) => {
        const isExpanded = expandedId === rev.id;
        return (
          <div
            key={rev.id}
            className="rounded-xl border border-zinc-200 bg-white overflow-hidden"
          >
            <button
              type="button"
              onClick={() => setExpandedId(isExpanded ? null : rev.id)}
              className="flex w-full items-center justify-between px-4 py-3 text-left hover:bg-zinc-50"
            >
              <div className="flex items-center gap-2.5">
                {isExpanded ? (
                  <ChevronDown className="h-4 w-4 text-zinc-400" />
                ) : (
                  <ChevronRight className="h-4 w-4 text-zinc-400" />
                )}
                <span className="text-sm font-semibold text-zinc-900">
                  Settimana del {rev.week_start_date}
                </span>
              </div>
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
            </button>

            {isExpanded && (
              <div className="space-y-3 border-t border-zinc-100 bg-zinc-50/50 px-4 py-3 text-xs text-zinc-700">
                {rev.went_well && (
                  <div>
                    <span className="font-semibold text-zinc-900">
                      Cosa è andato bene:
                    </span>
                    <p className="mt-0.5 whitespace-pre-wrap">{rev.went_well}</p>
                  </div>
                )}
                {rev.stop_doing && (
                  <div>
                    <span className="font-semibold text-zinc-900">
                      Smettere di fare:
                    </span>
                    <p className="mt-0.5 whitespace-pre-wrap">{rev.stop_doing}</p>
                  </div>
                )}
                {rev.start_doing && (
                  <div>
                    <span className="font-semibold text-zinc-900">
                      Iniziare a fare:
                    </span>
                    <p className="mt-0.5 whitespace-pre-wrap">{rev.start_doing}</p>
                  </div>
                )}
                {rev.weekly_goals.length > 0 && (
                  <div>
                    <span className="font-semibold text-zinc-900">
                      Obiettivi della settimana:
                    </span>
                    <ul className="mt-1 space-y-1">
                      {rev.weekly_goals.map((g) => (
                        <li key={g.id}>
                          {g.completed ? "✓" : "○"} {g.text}
                        </li>
                      ))}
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
  );
}
