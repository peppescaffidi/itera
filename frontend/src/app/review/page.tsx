"use client";

import React, { useEffect, useState } from "react";
import { History, ListChecks } from "lucide-react";
import { WeeklyReviewHistory } from "@/components/WeeklyReviewHistory";
import { WeeklyReviewWizard } from "@/components/WeeklyReviewWizard";
import { api } from "@/lib/api";
import type { WeeklyReviewOut } from "@/lib/types";

export default function ReviewPage() {
  const [tab, setTab] = useState<"wizard" | "history">("wizard");
  const [review, setReview] = useState<WeeklyReviewOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .getCurrentWeeklyReview()
      .then((res) => {
        if (!cancelled) {
          setReview(res);
          setError(false);
        }
      })
      .catch(() => {
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <ListChecks className="h-6 w-6 text-teal-600" />
            <h1 className="text-2xl font-bold tracking-tight text-zinc-900">
              Weekly Review
            </h1>
          </div>
          <p className="mt-1 text-sm text-zinc-500">
            {review
              ? `Settimana del ${review.week_start_date} · Revisione guidata GTD`
              : "Revisione settimanale guidata in 3 fasi."}
          </p>
        </div>

        <div className="flex rounded-lg border border-zinc-200 bg-white p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setTab("wizard")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition-colors ${
              tab === "wizard"
                ? "bg-zinc-900 text-white"
                : "text-zinc-600 hover:bg-zinc-100"
            }`}
          >
            <ListChecks className="h-3.5 w-3.5" />
            Revisione corrente
          </button>
          <button
            type="button"
            onClick={() => setTab("history")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition-colors ${
              tab === "history"
                ? "bg-zinc-900 text-white"
                : "text-zinc-600 hover:bg-zinc-100"
            }`}
          >
            <History className="h-3.5 w-3.5" />
            Storico
          </button>
        </div>
      </div>

      {tab === "history" ? (
        <WeeklyReviewHistory />
      ) : loading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-20 animate-pulse rounded-xl bg-zinc-200/60"
            />
          ))}
        </div>
      ) : error || !review ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Impossibile avviare la Weekly Review. Verifica che il backend sia attivo.
        </div>
      ) : (
        <WeeklyReviewWizard review={review} onReviewUpdated={setReview} />
      )}
    </div>
  );
}
