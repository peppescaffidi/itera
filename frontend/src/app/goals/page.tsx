"use client";

import React, { useMemo, useState } from "react";
import { AlertTriangle, Compass, Plus, Target } from "lucide-react";
import { GoalCard } from "@/components/GoalCard";
import { GoalDetailDrawer } from "@/components/GoalDetailDrawer";
import { GoalModal } from "@/components/GoalModal";
import { GoalsCompass } from "@/components/GoalsCompass";
import { useToast } from "@/components/Providers";
import { GOAL_STATUS_META, GOAL_STATUS_ORDER } from "@/lib/goalUtils";
import { useAnnualPlan, useAreas, useUpdateQuarter } from "@/lib/hooks";
import type {
  AreaWithProjects,
  GoalOut,
  GoalStatus,
  QuarterOut,
} from "@/lib/types";

const EMPTY_AREAS: AreaWithProjects[] = [];

function QuarterCard({
  quarter,
  year,
  selected,
  onSelect,
}: {
  quarter: QuarterOut;
  year: number;
  selected: boolean;
  onSelect: () => void;
}) {
  const [theme, setTheme] = useState(quarter.theme ?? "");
  const [editing, setEditing] = useState(false);
  const updateQuarter = useUpdateQuarter(year);
  const { showToast } = useToast();

  const handleSaveTheme = async () => {
    setEditing(false);
    if (theme === (quarter.theme ?? "")) return;
    try {
      await updateQuarter.mutateAsync({
        quarterNumber: quarter.quarter_number,
        data: { theme: theme.trim() || null },
      });
      showToast(`Tema Q${quarter.quarter_number} aggiornato`, "success");
    } catch {
      showToast("Errore nell'aggiornamento trimestre", "error");
    }
  };

  return (
    <div
      onClick={onSelect}
      className={`cursor-pointer rounded-xl border p-3 transition-all ${
        selected
          ? "border-zinc-900 bg-zinc-900/5"
          : "border-zinc-200 bg-white hover:border-zinc-300"
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold text-zinc-900">
          Q{quarter.quarter_number}
        </span>
        {!editing && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setTheme(quarter.theme ?? "");
              setEditing(true);
            }}
            className="text-[11px] text-zinc-400 hover:text-zinc-700"
          >
            Modifica tema
          </button>
        )}
      </div>

      {editing ? (
        <input
          type="text"
          autoFocus
          value={theme}
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => setTheme(e.target.value)}
          onBlur={handleSaveTheme}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleSaveTheme();
            if (e.key === "Escape") setEditing(false);
          }}
          placeholder="Tema trimestre..."
          className="mt-1.5 w-full rounded border border-zinc-300 bg-white px-2 py-1 text-xs text-zinc-900 focus:outline-none"
        />
      ) : (
        <p className="mt-1 truncate text-xs text-zinc-500">
          {quarter.theme || "Nessun tema"}
        </p>
      )}
    </div>
  );
}

export default function GoalsPage() {
  const [year, setYear] = useState(2026);
  const [activeTab, setActiveTab] = useState<"goals" | "compass">("goals");
  const [quarterFilter, setQuarterFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<GoalStatus | "all">("all");
  const [areaFilter, setAreaFilter] = useState<string>("all");
  const [modalOpen, setModalOpen] = useState(false);
  const [editingGoal, setEditingGoal] = useState<GoalOut | null>(null);
  const [selectedGoal, setSelectedGoal] = useState<{
    id: string;
    section: "overview" | "linked";
  } | null>(null);

  const { data: plan, isLoading, isError } = useAnnualPlan(year);
  const { data: areas = EMPTY_AREAS } = useAreas();

  const statusCounts = useMemo(() => {
    const counts: Record<GoalStatus, number> = {
      active: 0,
      completed: 0,
      partial: 0,
      failed: 0,
      paused: 0,
    };
    if (!plan) return counts;
    for (const g of plan.goals) {
      if (quarterFilter !== "all" && g.quarter_id !== quarterFilter) continue;
      if (areaFilter !== "all" && g.area_id !== areaFilter) continue;
      counts[g.status] = (counts[g.status] ?? 0) + 1;
    }
    return counts;
  }, [plan, quarterFilter, areaFilter]);

  const totalMatchingStatusPool = useMemo(
    () =>
      Object.values(statusCounts).reduce((acc, count) => acc + count, 0),
    [statusCounts]
  );

  const filteredGoals = useMemo(() => {
    if (!plan) return [];
    return plan.goals.filter((g) => {
      if (quarterFilter !== "all" && g.quarter_id !== quarterFilter) {
        return false;
      }
      if (statusFilter !== "all" && g.status !== statusFilter) {
        return false;
      }
      if (areaFilter !== "all" && g.area_id !== areaFilter) {
        return false;
      }
      return true;
    });
  }, [plan, quarterFilter, statusFilter, areaFilter]);

  const totalGoalsCount = plan?.goals.length ?? 0;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <Target className="h-6 w-6 text-rose-600" />
            <h1 className="text-2xl font-bold tracking-tight text-zinc-900">
              Obiettivi {year}
            </h1>
            <select
              aria-label="Seleziona anno"
              value={year}
              onChange={(e) => {
                setYear(Number(e.target.value));
                setQuarterFilter("all");
                setStatusFilter("all");
                setAreaFilter("all");
              }}
              className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700"
            >
              {[2025, 2026, 2027, 2028].map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>
          {plan?.year_title && (
            <p className="mt-1 text-sm font-medium text-rose-700">
              {plan.year_title}
            </p>
          )}
        </div>

        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-zinc-200 bg-white p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setActiveTab("goals")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition-colors ${
                activeTab === "goals"
                  ? "bg-zinc-900 text-white"
                  : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              <Target className="h-3.5 w-3.5" />
              Obiettivi & Trimestri
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("compass")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition-colors ${
                activeTab === "compass"
                  ? "bg-zinc-900 text-white"
                  : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              <Compass className="h-3.5 w-3.5" />
              Bussola
            </button>
          </div>

          <button
            type="button"
            onClick={() => {
              setEditingGoal(null);
              setModalOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800"
          >
            <Plus className="h-3.5 w-3.5" />
            Nuovo obiettivo
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-24 animate-pulse rounded-xl bg-zinc-200/60"
            />
          ))}
        </div>
      ) : isError || !plan ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Impossibile caricare il piano annuale. Verifica che il backend sia attivo.
        </div>
      ) : activeTab === "compass" ? (
        <GoalsCompass plan={plan} />
      ) : (
        <div className="space-y-6">
          {/* Quarters Strip */}
          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Trimestri {year}
              </h2>
              {quarterFilter !== "all" && (
                <button
                  type="button"
                  onClick={() => setQuarterFilter("all")}
                  className="text-xs font-medium text-zinc-600 hover:text-zinc-900"
                >
                  Mostra tutti
                </button>
              )}
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {plan.quarters.map((q) => (
                <QuarterCard
                  key={q.id}
                  quarter={q}
                  year={year}
                  selected={quarterFilter === q.id}
                  onSelect={() =>
                    setQuarterFilter((prev) => (prev === q.id ? "all" : q.id))
                  }
                />
              ))}
            </div>
          </section>

          {/* Goals Counter & Gentle Warning */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                  Obiettivi annuali
                </h2>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-semibold tabular-nums ${
                    totalGoalsCount > 10
                      ? "bg-amber-100 text-amber-800"
                      : "bg-zinc-100 text-zinc-700"
                  }`}
                >
                  {totalGoalsCount} / 10 obiettivi
                </span>
              </div>

              {totalGoalsCount > 10 && (
                <span className="inline-flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Consigliati max 10 obiettivi annuali per mantenere il focus.
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-200/80 bg-white px-3 py-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setStatusFilter("all")}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    statusFilter === "all"
                      ? "bg-zinc-900 text-white"
                      : "bg-zinc-100 text-zinc-600 hover:bg-zinc-200/70"
                  }`}
                >
                  Tutti {totalMatchingStatusPool}
                </button>
                {GOAL_STATUS_ORDER.map((s) => {
                  const meta = GOAL_STATUS_META[s];
                  const active = statusFilter === s;
                  return (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setStatusFilter(s)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                        active
                          ? "bg-zinc-900 text-white"
                          : `${meta.badgeClass} opacity-85 hover:opacity-100`
                      }`}
                    >
                      {meta.label} {statusCounts[s]}
                    </button>
                  );
                })}
              </div>

              <select
                aria-label="Filtra per area"
                value={areaFilter}
                onChange={(e) => setAreaFilter(e.target.value)}
                className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 focus:border-zinc-400 focus:outline-none"
              >
                <option value="all">Tutte le aree</option>
                {areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>

            {filteredGoals.length === 0 ? (
              <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 px-6 py-12 text-center">
                <p className="text-sm text-zinc-500">
                  Nessun obiettivo per questo filtro. Inizia definendo i tuoi
                  traguardi e abitudini!
                </p>
              </div>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {filteredGoals.map((goal) => (
                  <GoalCard
                    key={goal.id}
                    goal={goal}
                    onEdit={(g) => {
                      setEditingGoal(g);
                      setModalOpen(true);
                    }}
                    onOpenDetail={(g, section = "overview") =>
                      setSelectedGoal({ id: g.id, section })
                    }
                  />
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {plan && (
        <GoalModal
          isOpen={modalOpen}
          onClose={() => setModalOpen(false)}
          year={year}
          areas={areas}
          quarters={plan.quarters}
          editingGoal={editingGoal}
        />
      )}

      <GoalDetailDrawer
        goalId={selectedGoal?.id ?? null}
        initialSection={selectedGoal?.section ?? "overview"}
        onClose={() => setSelectedGoal(null)}
        onEdit={(g) => {
          setEditingGoal(g);
          setModalOpen(true);
        }}
      />
    </div>
  );
}
