"use client";

import React from "react";
import Link from "next/link";
import { Calendar, Clock, MapPin, RefreshCw } from "lucide-react";
import { addDaysISO, formatDayHeadingItalian, getTodayISO } from "@/lib/date";
import { useCalendarEvents, useSyncCalendar } from "@/lib/hooks";
import type { CalendarEventOut } from "@/lib/types";
import { useToast } from "./Providers";

interface CalendarAgendaPanelProps {
  mode: "today" | "upcoming";
}

function formatTimeRange(ev: CalendarEventOut): string {
  if (ev.is_all_day) return "Tutto il giorno";
  const fmt = (iso: string) =>
    new Date(iso).toLocaleTimeString("it-IT", {
      hour: "2-digit",
      minute: "2-digit",
    });
  return `${fmt(ev.start_at)} – ${fmt(ev.end_at)}`;
}

export function CalendarAgendaPanel({ mode }: CalendarAgendaPanelProps) {
  const startDate = getTodayISO();
  const endDate = mode === "today" ? startDate : addDaysISO(6);
  const { data, isLoading } = useCalendarEvents(startDate, endDate);
  const syncCal = useSyncCalendar();
  const { showToast } = useToast();

  if (isLoading) {
    return <div className="h-16 animate-pulse rounded-xl bg-zinc-200/50" />;
  }

  if (!data || !data.connected) {
    return (
      <div className="flex items-center justify-between rounded-xl border border-dashed border-zinc-200 bg-white/60 px-4 py-2.5 text-xs text-zinc-500">
        <span className="flex items-center gap-2">
          <Calendar className="h-3.5 w-3.5 text-zinc-400" />
          Google Calendar non collegato.
        </span>
        <Link
          href="/settings"
          className="font-medium text-zinc-700 underline hover:text-zinc-900"
        >
          Collega in Impostazioni
        </Link>
      </div>
    );
  }

  const eventsByDate = new Map<string, CalendarEventOut[]>();
  for (const ev of data.events) {
    const day = ev.start_at.slice(0, 10);
    const list = eventsByDate.get(day) ?? [];
    list.push(ev);
    eventsByDate.set(day, list);
  }

  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Calendar className="h-4 w-4 text-emerald-600" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-700">
            {mode === "today"
              ? "Agenda di oggi"
              : "Impegni prossimi 7 giorni"}
          </h2>
          <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600">
            {data.events.length}
          </span>
        </div>

        <button
          type="button"
          onClick={async () => {
            try {
              const res = await syncCal.mutateAsync();
              showToast(`Sincronizzati ${res.synced_events} eventi`, "success");
            } catch {
              showToast("Errore sincronizzazione calendario", "error");
            }
          }}
          disabled={syncCal.isPending}
          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800"
        >
          <RefreshCw
            className={`h-3 w-3 ${syncCal.isPending ? "animate-spin" : ""}`}
          />
          Sync
        </button>
      </div>

      {data.events.length === 0 ? (
        <p className="text-xs text-zinc-500">
          Nessun evento in calendario per questo periodo.
        </p>
      ) : mode === "today" ? (
        <div className="space-y-1.5">
          {data.events.map((ev) => (
            <div
              key={ev.id}
              className="flex items-center justify-between gap-3 rounded-lg bg-zinc-50 px-3 py-2 text-xs"
            >
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-zinc-900">{ev.title}</p>
                {ev.location && (
                  <p className="flex items-center gap-1 truncate text-[11px] text-zinc-500">
                    <MapPin className="h-3 w-3" />
                    {ev.location}
                  </p>
                )}
              </div>
              <span className="shrink-0 font-medium tabular-nums text-emerald-700">
                {formatTimeRange(ev)}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {Array.from(eventsByDate.entries())
            .sort(([a], [b]) => a.localeCompare(b))
            .map(([day, dayEvents]) => (
              <div key={day} className="space-y-1">
                <div className="text-[11px] font-semibold text-zinc-500">
                  {formatDayHeadingItalian(day)}
                </div>
                {dayEvents.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex items-center justify-between gap-2 rounded-lg bg-zinc-50 px-3 py-1.5 text-xs"
                  >
                    <span className="truncate font-medium text-zinc-800">
                      {ev.title}
                    </span>
                    <span className="shrink-0 tabular-nums text-emerald-700">
                      {formatTimeRange(ev)}
                    </span>
                  </div>
                ))}
              </div>
            ))}
        </div>
      )}

      {/* Free Slots for Today */}
      {mode === "today" && data.free_slots.length > 0 && (
        <div className="border-t border-zinc-100 pt-2.5">
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
            <Clock className="h-3 w-3" />
            Slot liberi oggi
          </div>
          <div className="flex flex-wrap gap-1.5">
            {data.free_slots.map((slot, i) => {
              const start = new Date(slot.start_at).toLocaleTimeString("it-IT", {
                hour: "2-digit",
                minute: "2-digit",
              });
              const end = new Date(slot.end_at).toLocaleTimeString("it-IT", {
                hour: "2-digit",
                minute: "2-digit",
              });
              return (
                <span
                  key={i}
                  className="rounded-md border border-emerald-200 bg-emerald-50/70 px-2 py-0.5 text-[11px] font-medium text-emerald-800"
                >
                  {start}–{end} ({slot.duration_minutes}m)
                </span>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
