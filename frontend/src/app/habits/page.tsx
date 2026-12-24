"use client";

import React, { useMemo, useState } from "react";
import { Flame, Plus } from "lucide-react";
import { HabitCard } from "@/components/HabitCard";
import { HabitDetailDrawer } from "@/components/HabitDetailDrawer";
import { HabitModal } from "@/components/HabitModal";
import { HealthSummarySection } from "@/components/HealthSummarySection";
import { useAreas, useHabits, useHabitsToday } from "@/lib/hooks";
import type {
  AreaWithProjects,
  HabitCadence,
  HabitOut,
  HabitStatus,
} from "@/lib/types";

const EMPTY_AREAS: AreaWithProjects[] = [];
const EMPTY_HABITS: HabitOut[] = [];

const STATUS_TABS: Array<{ value: HabitStatus; label: string }> = [
  { value: "active", label: "Attive" },
  { value: "paused", label: "In pausa" },
  { value: "archived", label: "Archiviate" },
];

const CADENCE_FILTERS: Array<{ value: "all" | HabitCadence; label: string }> = [
  { value: "all", label: "Tutte" },
  { value: "daily", label: "Giornaliere" },
  { value: "weekdays", label: "Giorni fissi" },
  { value: "weekly", label: "Settimanali" },
];

export default function HabitsPage() {
  const [statusFilter, setStatusFilter] = useState<HabitStatus>("active");
  const [cadenceFilter, setCadenceFilter] = useState<"all" | HabitCadence>(
    "all"
  );
  const [areaFilter, setAreaFilter] = useState<string>("all");

  const [modalOpen, setModalOpen] = useState(false);
  const [editingHabit, setEditingHabit] = useState<HabitOut | null>(null);
  const [selectedHabitId, setSelectedHabitId] = useState<string | null>(null);

  const { data: areas = EMPTY_AREAS } = useAreas();
  const { data: todaySummary } = useHabitsToday();
  const { data: habits = EMPTY_HABITS, isLoading } = useHabits({
    status: statusFilter,
    cadence_type: cadenceFilter === "all" ? undefined : cadenceFilter,
    area_id: areaFilter === "all" ? undefined : areaFilter,
    include_archived: statusFilter === "archived",
  });

  const selectedHabit = useMemo(
    () => habits.find((h) => h.id === selectedHabitId) ?? null,
    [habits, selectedHabitId]
  );

  // KPI computations
  const activeHabits = todaySummary?.habits ?? EMPTY_HABITS;
  const completedToday = todaySummary?.completed_today_count ?? 0;
  const dueToday = todaySummary?.due_today_count ?? 0;

  const longestActiveStreak = useMemo(() => {
    if (activeHabits.length === 0) return 0;
    return Math.max(...activeHabits.map((h) => h.current_streak));
  }, [activeHabits]);

  const avgAdherence = useMemo(() => {
    if (activeHabits.length === 0) return 0;
    const sum = activeHabits.reduce((acc, h) => acc + h.adherence_30d, 0);
    return Math.round(sum / activeHabits.length);
  }, [activeHabits]);

  const openCreateModal = () => {
    setEditingHabit(null);
    setModalOpen(true);
  };

  const openEditModal = (habit: HabitOut) => {
    setEditingHabit(habit);
    setModalOpen(true);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2.5 text-2xl font-bold tracking-tight text-zinc-900">
            <Flame className="h-6 w-6 text-orange-500" />
            Abitudini
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            Costruisci continuità quotidiana, monitora le streak e proteggi i
            tuoi rituali.
          </p>
        </div>

        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 px-3.5 py-2 text-sm font-medium text-white shadow-xs transition-colors hover:bg-zinc-800"
        >
          <Plus className="h-4 w-4" />
          Nuova abitudine
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs">
          <span className="text-xs font-medium text-zinc-500">
            Completate oggi
          </span>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold tabular-nums text-zinc-900">
              {completedToday}/{dueToday}
            </span>
            {dueToday > 0 && completedToday >= dueToday && (
              <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                Tutto fatto!
              </span>
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs">
          <span className="text-xs font-medium text-zinc-500">
            Streak più lunga attiva
          </span>
          <div className="mt-1 flex items-baseline gap-1.5">
            <span className="text-2xl font-bold tabular-nums text-orange-600">
              🔥 {longestActiveStreak}
            </span>
          </div>
        </div>

        <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-xs">
          <span className="text-xs font-medium text-zinc-500">
            Aderenza media 30g
          </span>
          <div className="mt-1">
            <span className="text-2xl font-bold tabular-nums text-emerald-700">
              {avgAdherence}%
            </span>
          </div>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-200 bg-white p-3 shadow-xs">
        {/* Status tabs */}
        <div
          className="flex items-center gap-1 rounded-xl bg-zinc-100 p-1"
          role="tablist"
          aria-label="Stato abitudini"
        >
          {STATUS_TABS.map((tab) => {
            const active = statusFilter === tab.value;
            return (
              <button
                key={tab.value}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setStatusFilter(tab.value)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? "bg-white text-zinc-900 shadow-xs"
                    : "text-zinc-600 hover:text-zinc-900"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Cadence & Area filters */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1">
            {CADENCE_FILTERS.map((cf) => {
              const active = cadenceFilter === cf.value;
              return (
                <button
                  key={cf.value}
                  type="button"
                  onClick={() => setCadenceFilter(cf.value)}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "border-zinc-900 bg-zinc-900 text-white"
                      : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50"
                  }`}
                >
                  {cf.label}
                </button>
              );
            })}
          </div>

          <select
            aria-label="Filtra per area"
            value={areaFilter}
            onChange={(e) => setAreaFilter(e.target.value)}
            className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700 focus:border-zinc-900 focus:outline-none"
          >
            <option value="all">Tutte le aree</option>
            {areas.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Habits Grid / Empty State */}
      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {[1, 2, 3, 4].map((n) => (
            <div
              key={n}
              className="h-40 animate-pulse rounded-2xl border border-zinc-200 bg-zinc-100/70"
            />
          ))}
        </div>
      ) : habits.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-12 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-50 text-orange-500">
            <Flame className="h-6 w-6" />
          </div>
          <h3 className="mt-3 text-sm font-semibold text-zinc-900">
            Nessuna abitudine trovata
          </h3>
          <p className="mt-1 max-w-sm text-xs text-zinc-500">
            {statusFilter === "active"
              ? "Inizia tracciando una piccola abitudine quotidiana o un limite da rispettare."
              : "Non ci sono abitudini in questa sezione."}
          </p>
          {statusFilter === "active" && (
            <button
              type="button"
              onClick={openCreateModal}
              className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
            >
              <Plus className="h-3.5 w-3.5" />
              Crea la tua prima abitudine
            </button>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {habits.map((habit) => (
            <HabitCard
              key={habit.id}
              habit={habit}
              onSelect={(h) => setSelectedHabitId(h.id)}
            />
          ))}
        </div>
      )}

      {/* Apple Health Summary */}
      <HealthSummarySection />

      {/* Create / Edit Modal */}
      <HabitModal
        isOpen={modalOpen}
        onClose={() => {
          setModalOpen(false);
          setEditingHabit(null);
        }}
        habit={editingHabit}
      />

      {/* Detail Drawer */}
      <HabitDetailDrawer
        habit={selectedHabit}
        onClose={() => setSelectedHabitId(null)}
        onEdit={(h) => openEditModal(h)}
      />
    </div>
  );
}
