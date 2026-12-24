"use client";

import React from "react";
import Link from "next/link";
import { Dumbbell, HeartPulse, Moon, Settings } from "lucide-react";
import { useHealthSummary } from "@/lib/hooks";

function formatTimeIt(iso: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleTimeString("it-IT", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatDateShortIt(dateStr: string): string {
  const parts = dateStr.split("-");
  if (parts.length !== 3) return dateStr;
  return `${parts[2]}/${parts[1]}`;
}

export function HealthSummarySection({ days = 14 }: { days?: number }) {
  const { data: summary, isLoading } = useHealthSummary(days);

  if (isLoading) {
    return (
      <div className="h-24 animate-pulse rounded-2xl border border-zinc-200 bg-zinc-100/70" />
    );
  }

  if (!summary) {
    return null;
  }

  const hasSyncedData =
    Boolean(summary.last_synced_at) ||
    Boolean(summary.latest_sleep) ||
    summary.recent_workouts.length > 0;

  if (!hasSyncedData) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-200 bg-white px-4 py-3 shadow-xs">
        <div className="flex items-center gap-2.5 text-xs text-zinc-600">
          <HeartPulse className="h-4 w-4 shrink-0 text-rose-500" />
          <span>
            <strong className="font-semibold text-zinc-900">
              Apple Salute:
            </strong>{" "}
            collega l&apos;app Itera su iOS per vedere qui sonno e allenamenti
            recenti.
          </span>
        </div>
        <Link
          href="/settings"
          className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-100"
        >
          <Settings className="h-3 w-3" />
          Impostazioni
        </Link>
      </div>
    );
  }

  const latestSleep = summary.latest_sleep;
  const bedtimeStr = latestSleep ? formatTimeIt(latestSleep.bedtime_at) : null;
  const wakeStr = latestSleep ? formatTimeIt(latestSleep.wake_at) : null;

  const sleepPassed =
    latestSleep?.meets_target ??
    (latestSleep && summary.sleep_target_hours !== null
      ? latestSleep.total_sleep_hours >= summary.sleep_target_hours
      : null);

  // Up to 7 most recent nights in chronological order for the mini bar strip
  const sleepStrip = [...summary.recent_sleep]
    .sort((a, b) => a.sleep_date.localeCompare(b.sleep_date))
    .slice(-7);

  const maxBarHours = Math.max(
    9,
    summary.sleep_target_hours ?? 8,
    ...sleepStrip.map((n) => n.total_sleep_hours)
  );

  const recentWorkouts = summary.recent_workouts.slice(0, 6);

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-zinc-900">
          <HeartPulse className="h-4 w-4 text-rose-500" />
          Apple Salute — Sonno &amp; Allenamenti
        </h2>
        {summary.last_synced_at && (
          <span className="text-[11px] text-zinc-400">
            Aggiornato{" "}
            {new Date(summary.last_synced_at).toLocaleString("it-IT", {
              day: "2-digit",
              month: "2-digit",
              hour: "2-digit",
              minute: "2-digit",
            })}
            {summary.last_device_name ? ` · ${summary.last_device_name}` : ""}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {/* Sonno Card */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs">
          <div className="mb-3 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                <Moon className="h-4 w-4" />
              </span>
              <span className="text-xs font-semibold text-zinc-900">
                Sonno
              </span>
            </div>

            {sleepPassed !== null && (
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  sleepPassed
                    ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                    : "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
                }`}
              >
                {sleepPassed
                  ? `Target raggiunto${
                      summary.sleep_target_hours
                        ? ` (≥ ${summary.sleep_target_hours}h)`
                        : ""
                    }`
                  : `Sotto target${
                      summary.sleep_target_hours
                        ? ` (< ${summary.sleep_target_hours}h)`
                        : ""
                    }`}
              </span>
            )}
          </div>

          {latestSleep ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <span className="text-2xl font-bold tabular-nums text-zinc-900">
                    {latestSleep.total_sleep_hours.toFixed(1)} h
                  </span>
                  <span className="ml-2 text-xs text-zinc-500">
                    {formatDateShortIt(latestSleep.sleep_date)}
                    {bedtimeStr && wakeStr
                      ? ` · ${bedtimeStr} → ${wakeStr}`
                      : ""}
                  </span>
                </div>

                {summary.sleep_avg_hours !== null && (
                  <span className="text-xs font-medium text-zinc-500">
                    Media {summary.days}g:{" "}
                    <strong className="text-zinc-800">
                      {summary.sleep_avg_hours.toFixed(1)} h
                    </strong>
                    {summary.sleep_nights_total > 0 &&
                      ` (${summary.sleep_nights_passed}/${summary.sleep_nights_total} ok)`}
                  </span>
                )}
              </div>

              {sleepStrip.length > 0 && (
                <div
                  className="flex h-12 items-end gap-1.5 rounded-xl bg-zinc-50/80 px-2.5 py-2"
                  aria-label="Andamento sonno ultimi 7 giorni"
                >
                  {sleepStrip.map((night) => {
                    const pct = Math.max(
                      15,
                      Math.min(
                        100,
                        Math.round((night.total_sleep_hours / maxBarHours) * 100)
                      )
                    );
                    const barColor =
                      night.meets_target === true
                        ? "bg-emerald-500"
                        : night.meets_target === false
                        ? "bg-amber-400"
                        : "bg-zinc-300";

                    return (
                      <div
                        key={night.id}
                        title={`${night.sleep_date}: ${night.total_sleep_hours.toFixed(1)} h`}
                        className="flex h-full flex-1 flex-col items-center justify-end gap-1"
                      >
                        <div
                          className={`w-full rounded-sm transition-all ${barColor}`}
                          style={{ height: `${pct}%` }}
                        />
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-zinc-400">
              Nessun dato sul sonno sincronizzato negli ultimi {summary.days}{" "}
              giorni.
            </p>
          )}
        </div>

        {/* Allenamenti recenti Card */}
        <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-orange-50 text-orange-600">
                <Dumbbell className="h-4 w-4" />
              </span>
              <span className="text-xs font-semibold text-zinc-900">
                Allenamenti recenti
              </span>
            </div>

            <span className="text-xs font-medium text-zinc-600">
              <strong className="tabular-nums text-zinc-900">
                {summary.workouts_counted_count}
              </strong>{" "}
              allenamenti ·{" "}
              <strong className="tabular-nums text-zinc-900">
                {Math.round(summary.workouts_total_minutes)}
              </strong>{" "}
              min negli ultimi {summary.days}g
            </span>
          </div>

          {recentWorkouts.length === 0 ? (
            <p className="text-xs text-zinc-400">
              Nessun allenamento sincronizzato negli ultimi {summary.days}{" "}
              giorni.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {recentWorkouts.map((w) => (
                <li
                  key={w.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-zinc-100 bg-zinc-50/70 px-3 py-1.5 text-xs"
                >
                  <div className="min-w-0">
                    <span className="font-medium text-zinc-900">
                      {w.activity_name}
                    </span>
                    <span className="ml-2 text-[11px] text-zinc-500">
                      {formatDateShortIt(w.workout_date)} ·{" "}
                      {Math.round(w.duration_minutes)} min
                      {w.active_energy_kcal != null
                        ? ` · ${Math.round(w.active_energy_kcal)} kcal`
                        : ""}
                    </span>
                  </div>

                  {w.matched_task_title ? (
                    <span className="shrink-0 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                      Task: {w.matched_task_title}
                    </span>
                  ) : w.counts_for_habits ? (
                    <span className="shrink-0 rounded-full bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-700 ring-1 ring-sky-200">
                      Conteggiato
                    </span>
                  ) : (
                    <span className="shrink-0 rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-500">
                      Escluso
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
