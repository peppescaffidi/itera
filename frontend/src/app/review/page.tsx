"use client";

import React, { useEffect, useState } from "react";
import { ArrowLeft, History, ListChecks } from "lucide-react";
import { WeeklyReviewHistory } from "@/components/WeeklyReviewHistory";
import { WeeklyReviewWizard } from "@/components/WeeklyReviewWizard";
import { api } from "@/lib/api";
import { useOpenWeeklyReviewByDate } from "@/lib/hooks";
import type { WeeklyReviewOut } from "@/lib/types";

export default function ReviewPage() {
  const [tab, setTab] = useState<"wizard" | "history">("wizard");
  const [currentReview, setCurrentReview] = useState<WeeklyReviewOut | null>(
    null
  );
  const [activeReview, setActiveReview] = useState<WeeklyReviewOut | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [pastWeekError, setPastWeekError] = useState<string | null>(null);

  const openByDate = useOpenWeeklyReviewByDate();

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .getCurrentWeeklyReview()
      .then((res) => {
        if (!cancelled) {
          setCurrentReview(res);
          setActiveReview(res);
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

  const isPastWeek =
    Boolean(currentReview && activeReview) &&
    activeReview!.week_start_date !== currentReview!.week_start_date;

  const handleReviewUpdated = (updated: WeeklyReviewOut) => {
    setActiveReview(updated);
    if (currentReview && updated.id === currentReview.id) {
      setCurrentReview(updated);
    }
  };

  const handleEditReview = (rev: WeeklyReviewOut) => {
    setPastWeekError(null);
    setActiveReview(rev);
    setTab("wizard");
  };

  const handleStartPastReview = (referenceDate: string) => {
    setPastWeekError(null);
    openByDate.mutate(referenceDate, {
      onSuccess: (rev) => {
        setActiveReview(rev);
        setTab("wizard");
      },
      onError: () => {
        setPastWeekError(
          "Impossibile aprire la Weekly Review per la settimana selezionata."
        );
      },
    });
  };

  const handleBackToCurrent = () => {
    if (currentReview) {
      setPastWeekError(null);
      setActiveReview(currentReview);
      setTab("wizard");
    }
  };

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
            {activeReview
              ? `Settimana del ${activeReview.week_start_date} · Revisione guidata GTD`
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
            {isPastWeek ? "Settimana passata" : "Revisione corrente"}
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

      {pastWeekError && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {pastWeekError}
        </div>
      )}

      {tab === "wizard" && isPastWeek && activeReview && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-900">
          <span>
            Stai modificando la Weekly Review della settimana passata del{" "}
            <strong>{activeReview.week_start_date}</strong>.
          </span>
          <button
            type="button"
            onClick={handleBackToCurrent}
            className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-white px-2.5 py-1 font-medium text-amber-900 transition-colors hover:bg-amber-100"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Torna alla settimana corrente
          </button>
        </div>
      )}

      {tab === "history" ? (
        <WeeklyReviewHistory
          currentWeekStartDate={currentReview?.week_start_date}
          onEditReview={handleEditReview}
          onStartPastReview={handleStartPastReview}
          onReviewPatched={handleReviewUpdated}
          isOpeningPastWeek={openByDate.isPending}
        />
      ) : loading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-20 animate-pulse rounded-xl bg-zinc-200/60"
            />
          ))}
        </div>
      ) : error || !activeReview ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Impossibile avviare la Weekly Review. Verifica che il backend sia attivo.
        </div>
      ) : (
        <WeeklyReviewWizard
          key={activeReview.id}
          review={activeReview}
          onReviewUpdated={handleReviewUpdated}
        />
      )}
    </div>
  );
}
