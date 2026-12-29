"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Calendar,
  ChevronDown,
  ChevronUp,
  Clock,
  Compass,
  FileText,
  History,
  Layers,
  Plus,
  Sparkles,
  Target,
  Trash2,
  Wand2,
} from "lucide-react";
import { GoalCard } from "@/components/GoalCard";
import { GoalDetailDrawer } from "@/components/GoalDetailDrawer";
import { GoalModal } from "@/components/GoalModal";
import { useAiChat, useToast } from "@/components/Providers";
import { DirectionTab } from "@/components/goals/DirectionTab";
import { OnePagerTab } from "@/components/goals/OnePagerTab";
import { QuarterlyReviewTab } from "@/components/goals/QuarterlyReviewTab";
import { RetrospectiveObstaclesTab } from "@/components/goals/RetrospectiveObstaclesTab";
import { GOAL_STATUS_META, GOAL_STATUS_ORDER } from "@/lib/goalUtils";
import {
  useAnnualPlan,
  useAreas,
  useReorderGoals,
  useUpdateGoal,
  useUpdateQuarter,
} from "@/lib/hooks";
import type {
  AreaWithProjects,
  GoalOut,
  GoalStatus,
  MicroGoalItem,
  QuarterOut,
} from "@/lib/types";

const EMPTY_AREAS: AreaWithProjects[] = [];

type GoalsPageTab =
  | "retrospective"
  | "direction"
  | "goals"
  | "review"
  | "one_pager";

function QuarterCard({
  quarter,
  year,
  quarterGoals,
  selected,
  onSelect,
}: {
  quarter: QuarterOut;
  year: number;
  quarterGoals: GoalOut[];
  selected: boolean;
  onSelect: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [theme, setTheme] = useState(quarter.theme ?? "");
  const [notes, setNotes] = useState(quarter.notes ?? "");
  const [reviewDate, setReviewDate] = useState(quarter.review_date ?? "");
  const [budget, setBudget] = useState(
    quarter.weekly_hours_budget != null
      ? String(quarter.weekly_hours_budget)
      : ""
  );
  const [primaryGoalId, setPrimaryGoalId] = useState(
    quarter.primary_goal_id ?? ""
  );

  const updateQuarter = useUpdateQuarter(year);
  const { showToast } = useToast();

  const goalsCount = quarter.goals_count ?? quarterGoals.length;
  const weeklyNeeded = quarter.weekly_hours_needed ?? 0;
  const weeklyBudget = quarter.weekly_hours_budget ?? null;
  const isOverBudget =
    weeklyBudget !== null && weeklyBudget > 0 && weeklyNeeded > weeklyBudget;
  const primaryGoal = quarterGoals.find(
    (g) => g.id === quarter.primary_goal_id
  );

  const handleSave = async () => {
    setEditing(false);
    const parsedBudget = budget.trim() === "" ? null : Number(budget);
    try {
      await updateQuarter.mutateAsync({
        quarterNumber: quarter.quarter_number,
        data: {
          theme: theme.trim() || null,
          notes: notes.trim() || null,
          review_date: reviewDate || null,
          weekly_hours_budget:
            parsedBudget !== null && Number.isFinite(parsedBudget)
              ? parsedBudget
              : null,
          primary_goal_id: primaryGoalId || null,
        },
      });
      showToast(`Q${quarter.quarter_number} aggiornato`, "success");
    } catch {
      showToast("Errore nell'aggiornamento trimestre", "error");
    }
  };

  return (
    <div
      onClick={onSelect}
      className={`cursor-pointer rounded-xl border p-3.5 transition-all space-y-2 ${
        selected
          ? "border-zinc-900 bg-zinc-900/5"
          : "border-zinc-200 bg-white hover:border-zinc-300"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <span className="text-xs font-bold text-zinc-900">
            Q{quarter.quarter_number}
          </span>
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
              goalsCount > 3
                ? "bg-amber-100 text-amber-800"
                : "bg-zinc-100 text-zinc-600"
            }`}
          >
            {goalsCount} / 3 obiettivi
          </span>
        </div>

        {!editing && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setTheme(quarter.theme ?? "");
              setNotes(quarter.notes ?? "");
              setReviewDate(quarter.review_date ?? "");
              setBudget(
                quarter.weekly_hours_budget != null
                  ? String(quarter.weekly_hours_budget)
                  : ""
              );
              setPrimaryGoalId(quarter.primary_goal_id ?? "");
              setEditing(true);
            }}
            className="text-[11px] text-zinc-400 hover:text-zinc-700"
          >
            Modifica
          </button>
        )}
      </div>

      {editing ? (
        <div
          className="space-y-2 pt-1"
          onClick={(e) => e.stopPropagation()}
        >
          <input
            type="text"
            autoFocus
            value={theme}
            onChange={(e) => setTheme(e.target.value)}
            placeholder="Tema trimestre..."
            aria-label={`Tema Q${quarter.quarter_number}`}
            className="w-full rounded border border-zinc-300 bg-white px-2 py-1 text-xs text-zinc-900"
          />
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Perché questo focus adesso..."
            aria-label={`Note Q${quarter.quarter_number}`}
            className="w-full rounded border border-zinc-300 bg-white px-2 py-1 text-xs text-zinc-700"
          />
          <div className="grid grid-cols-2 gap-1.5">
            <input
              type="date"
              value={reviewDate}
              onChange={(e) => setReviewDate(e.target.value)}
              aria-label={`Data review Q${quarter.quarter_number}`}
              className="rounded border border-zinc-300 bg-white px-1.5 py-1 text-[11px] text-zinc-700"
            />
            <input
              type="number"
              min={0}
              step={0.5}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="Ore/sett"
              aria-label={`Budget ore Q${quarter.quarter_number}`}
              className="rounded border border-zinc-300 bg-white px-1.5 py-1 text-[11px] text-zinc-700"
            />
          </div>
          <select
            value={primaryGoalId}
            onChange={(e) => setPrimaryGoalId(e.target.value)}
            aria-label={`Obiettivo principale Q${quarter.quarter_number}`}
            className="w-full rounded border border-zinc-300 bg-white px-1.5 py-1 text-[11px] text-zinc-700"
          >
            <option value="">Obiettivo principale...</option>
            {quarterGoals.map((g) => (
              <option key={g.id} value={g.id}>
                {g.title}
              </option>
            ))}
          </select>
          <div className="flex justify-end gap-1.5">
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded px-2 py-0.5 text-[11px] text-zinc-500 hover:bg-zinc-100"
            >
              Annulla
            </button>
            <button
              type="button"
              onClick={() => void handleSave()}
              className="rounded bg-zinc-900 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-zinc-800"
            >
              Salva
            </button>
          </div>
        </div>
      ) : (
        <div className="space-y-1">
          <p className="truncate text-xs font-medium text-zinc-800">
            {quarter.theme || "Nessun tema"}
          </p>
          {quarter.notes && (
            <p className="line-clamp-2 text-[11px] text-zinc-500">
              {quarter.notes}
            </p>
          )}
          {primaryGoal && (
            <div className="truncate text-[10px] font-medium text-indigo-700">
              Focus: {primaryGoal.title}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[10px] text-zinc-500">
            <span
              className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-medium ${
                isOverBudget
                  ? "bg-amber-100 text-amber-800"
                  : "bg-zinc-100 text-zinc-600"
              }`}
            >
              <Clock className="h-2.5 w-2.5" />
              {weeklyNeeded} h/sett.
              {weeklyBudget !== null ? ` / ${weeklyBudget} h/sett.` : ""}
            </span>
            {quarter.review_date && (
              <span className="inline-flex items-center gap-0.5">
                <Calendar className="h-2.5 w-2.5" />
                {quarter.review_date}
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function QuarterMicroGoalsCard({
  quarter,
  year,
}: {
  quarter: QuarterOut;
  year: number;
}) {
  const [newText, setNewText] = useState("");
  const [newMetric, setNewMetric] = useState("");
  const updateQuarter = useUpdateQuarter(year);
  const { showToast } = useToast();

  const microGoals: MicroGoalItem[] = quarter.micro_goals ?? [];

  const persist = async (updated: MicroGoalItem[]) => {
    try {
      await updateQuarter.mutateAsync({
        quarterNumber: quarter.quarter_number,
        data: { micro_goals: updated },
      });
    } catch {
      showToast("Errore aggiornamento micro-obiettivi", "error");
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newText.trim()) return;
    await persist([
      ...microGoals,
      {
        id: `mg-${Date.now()}`,
        text: newText.trim(),
        metric: newMetric.trim() || null,
        completed: false,
      },
    ]);
    setNewText("");
    setNewMetric("");
  };

  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
          Micro-obiettivi del trimestre Q{quarter.quarter_number}
        </h3>
        <span className="text-xs text-zinc-400">
          {microGoals.filter((m) => m.completed).length}/{microGoals.length}
        </span>
      </div>

      {microGoals.length > 0 && (
        <div className="space-y-1.5">
          {microGoals.map((mg) => (
            <div
              key={mg.id}
              className="flex items-center justify-between gap-2 rounded-lg border border-zinc-100 bg-zinc-50/50 px-3 py-1.5 text-xs"
            >
              <label className="flex flex-1 cursor-pointer items-center gap-2 text-zinc-800">
                <input
                  type="checkbox"
                  checked={mg.completed}
                  onChange={() =>
                    void persist(
                      microGoals.map((item) =>
                        item.id === mg.id
                          ? { ...item, completed: !item.completed }
                          : item
                      )
                    )
                  }
                  className="h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
                />
                <span className={mg.completed ? "text-zinc-400 line-through" : ""}>
                  {mg.text}
                </span>
                {mg.metric && (
                  <span className="rounded bg-white px-1.5 py-0.5 text-[10px] text-zinc-500 ring-1 ring-zinc-200">
                    {mg.metric}
                  </span>
                )}
              </label>
              <button
                type="button"
                aria-label={`Rimuovi micro-obiettivo ${mg.text}`}
                onClick={() =>
                  void persist(microGoals.filter((item) => item.id !== mg.id))
                }
                className="rounded p-0.5 text-zinc-400 hover:text-red-600"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      <form onSubmit={handleAdd} className="flex flex-wrap gap-2">
        <input
          type="text"
          value={newText}
          onChange={(e) => setNewText(e.target.value)}
          placeholder="+ Nuovo micro-obiettivo..."
          className="flex-1 rounded-md border border-zinc-200 px-2.5 py-1 text-xs text-zinc-900"
        />
        <input
          type="text"
          value={newMetric}
          onChange={(e) => setNewMetric(e.target.value)}
          placeholder="Metrica (opzionale)"
          className="w-40 rounded-md border border-zinc-200 px-2.5 py-1 text-xs text-zinc-700"
        />
        <button
          type="submit"
          disabled={!newText.trim()}
          className="rounded-md bg-zinc-900 px-3 py-1 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
        >
          Aggiungi
        </button>
      </form>
    </div>
  );
}

export default function GoalsPage() {
  const [year, setYear] = useState(2026);
  const [activeTab, setActiveTab] = useState<GoalsPageTab>("goals");
  const [quarterFilter, setQuarterFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<GoalStatus | "all">("all");
  const [areaFilter, setAreaFilter] = useState<string>("all");
  const [somedayOpen, setSomedayOpen] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingGoal, setEditingGoal] = useState<GoalOut | null>(null);
  const [selectedGoal, setSelectedGoal] = useState<{
    id: string;
    section: "overview" | "linked";
  } | null>(null);

  const { data: plan, isLoading, isError } = useAnnualPlan(year);
  const { data: areas = EMPTY_AREAS } = useAreas();
  const reorderGoals = useReorderGoals();
  const updateGoal = useUpdateGoal();
  const { showToast } = useToast();
  const { openCoachingChat } = useAiChat();

  const mainGoals = useMemo(
    () => (plan ? plan.goals.filter((g) => g.status !== "someday") : []),
    [plan]
  );

  const somedayGoals = useMemo(
    () => (plan ? plan.goals.filter((g) => g.status === "someday") : []),
    [plan]
  );

  const statusCounts = useMemo(() => {
    const counts: Record<GoalStatus, number> = {
      active: 0,
      completed: 0,
      partial: 0,
      failed: 0,
      paused: 0,
      someday: 0,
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
      Object.entries(statusCounts).reduce(
        (acc, [status, count]) => (status === "someday" ? acc : acc + count),
        0
      ),
    [statusCounts]
  );

  const filteredGoals = useMemo(() => {
    const source = statusFilter === "someday" ? somedayGoals : mainGoals;
    return source.filter((g) => {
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
  }, [mainGoals, somedayGoals, quarterFilter, statusFilter, areaFilter]);

  const totalGoalsCount = mainGoals.length;
  const selectedQuarter = useMemo(
    () =>
      quarterFilter !== "all" && plan
        ? plan.quarters.find((q) => q.id === quarterFilter) ?? null
        : null,
    [plan, quarterFilter]
  );

  const handleMoveGoal = async (goalId: string, direction: "up" | "down") => {
    if (!plan) return;
    const idx = filteredGoals.findIndex((g) => g.id === goalId);
    if (idx === -1) return;
    const targetIdx = direction === "up" ? idx - 1 : idx + 1;
    if (targetIdx < 0 || targetIdx >= filteredGoals.length) return;

    const reordered = [...filteredGoals];
    const [moved] = reordered.splice(idx, 1);
    reordered.splice(targetIdx, 0, moved);

    const remainingIds = plan.goals
      .filter((g) => !reordered.some((r) => r.id === g.id))
      .map((g) => g.id);

    try {
      await reorderGoals.mutateAsync([
        ...reordered.map((g) => g.id),
        ...remainingIds,
      ]);
    } catch {
      showToast("Errore nel riordino obiettivi", "error");
    }
  };

  const handlePromoteSomeday = async (goalId: string) => {
    try {
      await updateGoal.mutateAsync({
        id: goalId,
        data: { status: "active" },
      });
      showToast("Obiettivo promosso ad attivo!", "success");
    } catch {
      showToast("Errore nella promozione obiettivo", "error");
    }
  };

  const tabs: {
    id: GoalsPageTab;
    label: string;
    icon: React.ReactNode;
  }[] = [
    {
      id: "retrospective",
      label: "1. Retrospettiva & Ostacoli",
      icon: <History className="h-3.5 w-3.5" />,
    },
    {
      id: "direction",
      label: "2. Direzione",
      icon: <Compass className="h-3.5 w-3.5" />,
    },
    {
      id: "goals",
      label: "3. Obiettivi & Trimestri",
      icon: <Target className="h-3.5 w-3.5" />,
    },
    {
      id: "review",
      label: "4. Review Trimestrale",
      icon: <Layers className="h-3.5 w-3.5" />,
    },
    {
      id: "one_pager",
      label: "5. Anno su una pagina",
      icon: <FileText className="h-3.5 w-3.5" />,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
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

        <div className="flex flex-wrap items-center gap-2">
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

      {/* 5 Guided Tabs */}
      <div className="flex flex-wrap gap-1.5 rounded-xl border border-zinc-200 bg-white p-1 text-xs">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition-colors ${
              activeTab === tab.id
                ? "bg-zinc-900 text-white"
                : "text-zinc-600 hover:bg-zinc-100"
            }`}
          >
            {tab.icon}
            {tab.label}
          </button>
        ))}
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
          Impossibile caricare il piano annuale. Verifica che il backend sia
          attivo.
        </div>
      ) : activeTab === "retrospective" ? (
        <RetrospectiveObstaclesTab plan={plan} />
      ) : activeTab === "direction" ? (
        <DirectionTab plan={plan} />
      ) : activeTab === "review" ? (
        <QuarterlyReviewTab plan={plan} />
      ) : activeTab === "one_pager" ? (
        <OnePagerTab year={year} />
      ) : (
        <div className="space-y-6">
          {/* Coach AI Banner for Step 4 & 5 */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-indigo-200/80 bg-indigo-50/40 px-4 py-2.5">
            <span className="text-xs font-medium text-indigo-950">
              Passo 4 & 5 · Obiettivi annuali, Trimestri & Azioni SMART
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  openCoachingChat({
                    mode: "step4_goals",
                    year,
                    title: "Passo 4: Obiettivi & Trimestri",
                  })
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
              >
                <Wand2 className="h-3 w-3" />
                Coach AI — Obiettivi (Passo 4)
              </button>
              <button
                type="button"
                onClick={() =>
                  openCoachingChat({
                    mode: "step5_smart_actions",
                    year,
                    quarterNumber: selectedQuarter?.quarter_number,
                    title: "Passo 5: Azioni SMART",
                  })
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
              >
                <Sparkles className="h-3 w-3" />
                Azioni SMART (Passo 5)
              </button>
            </div>
          </div>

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
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {plan.quarters.map((q) => (
                <QuarterCard
                  key={q.id}
                  quarter={q}
                  year={year}
                  quarterGoals={mainGoals.filter((g) => g.quarter_id === q.id)}
                  selected={quarterFilter === q.id}
                  onSelect={() =>
                    setQuarterFilter((prev) => (prev === q.id ? "all" : q.id))
                  }
                />
              ))}
            </div>
          </section>

          {/* Selected Quarter Micro-goals */}
          {selectedQuarter && (
            <QuarterMicroGoalsCard quarter={selectedQuarter} year={year} />
          )}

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
                {filteredGoals.map((goal, idx) => (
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
                    onMoveUp={
                      idx > 0
                        ? () => void handleMoveGoal(goal.id, "up")
                        : undefined
                    }
                    onMoveDown={
                      idx < filteredGoals.length - 1
                        ? () => void handleMoveGoal(goal.id, "down")
                        : undefined
                    }
                  />
                ))}
              </div>
            )}
          </section>

          {/* Collapsible "Un giorno forse" Shelf */}
          {somedayGoals.length > 0 && (
            <section className="rounded-xl border border-violet-200/80 bg-violet-50/30 p-4 space-y-3">
              <button
                type="button"
                onClick={() => setSomedayOpen((v) => !v)}
                className="flex w-full items-center justify-between text-xs font-semibold text-violet-900"
              >
                <span>
                  Un giorno forse ({somedayGoals.length} obiettivi in parcheggio)
                </span>
                {somedayOpen ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
              </button>

              {somedayOpen && (
                <div className="grid gap-3 md:grid-cols-2">
                  {somedayGoals.map((g) => (
                    <div
                      key={g.id}
                      className="flex items-center justify-between gap-3 rounded-lg border border-violet-200 bg-white p-3"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-zinc-900">
                          {g.title}
                        </div>
                        {g.area_name && (
                          <div className="text-[11px] text-zinc-500">
                            {g.area_name}
                          </div>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => void handlePromoteSomeday(g.id)}
                        className="inline-flex shrink-0 items-center gap-1 rounded-md bg-violet-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-violet-700"
                      >
                        <ArrowUpRight className="h-3.5 w-3.5" />
                        Promuovi ad attivo
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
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
        onEdit={(goal) => {
          setSelectedGoal(null);
          setEditingGoal(goal);
          setModalOpen(true);
        }}
      />
    </div>
  );
}
