"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Brain,
  Calendar,
  CheckCircle2,
  Clock,
  Flame,
  Info,
  Link2,
  Mail,
  Plus,
  Save,
  ShieldAlert,
  Sparkles,
  Star,
  Trash2,
  Wand2,
} from "lucide-react";
import {
  useCompleteWeeklyReview,
  usePatchWeeklyReviewGoal,
  useQuickAddTask,
  useUpdateWeeklyReview,
  useWeeklyReviewCopilot,
  useWeeklyReviewSnapshot,
} from "@/lib/hooks";
import type {
  TaskOut,
  WeeklyGoalItem,
  WeeklyReviewChecklistState,
  WeeklyReviewCopilotOut,
  WeeklyReviewOut,
} from "@/lib/types";
import { GoalCard } from "./GoalCard";
import { HabitIcon } from "./HabitIcon";
import { useToast } from "./Providers";
import { TaskDetailDrawer } from "./TaskDetailDrawer";
import { TaskRow } from "./TaskRow";

interface WeeklyReviewWizardProps {
  review: WeeklyReviewOut;
  onReviewUpdated: (updated: WeeklyReviewOut) => void;
}

type Phase = 1 | 2 | 3;

interface StepDef {
  key: keyof WeeklyReviewChecklistState;
  label: string;
  description: string;
}

const PHASE2_STEPS: StepDef[] = [
  {
    key: "overdue_reviewed",
    label: "1. Scadute",
    description: "Completa, ripianifica a oggi/domani o sposta le attività scadute.",
  },
  {
    key: "inbox_planned",
    label: "2. In arrivo (Inbox)",
    description: "Processa l'Inbox assegnando area, progetto o scadenza.",
  },
  {
    key: "today_reviewed",
    label: "3. Oggi",
    description: "Verifica le priorità della giornata.",
  },
  {
    key: "week_reviewed",
    label: "4. Settimana (7 giorni)",
    description: "Controlla gli impegni dei prossimi 7 giorni.",
  },
  {
    key: "unscheduled_home_reviewed",
    label: "5. Non pianificate — Home",
    description: "Scegli eventuali attività Home da attivare questa settimana.",
  },
  {
    key: "unscheduled_projects_reviewed",
    label: "6. Non pianificate — Progetti",
    description: "Rivedi le attività senza data nei tuoi progetti.",
  },
  {
    key: "waiting_for_reviewed",
    label: "7. In attesa",
    description: "Verifica solleciti o risposte ricevute.",
  },
  {
    key: "someday_maybe_reviewed",
    label: "8. Someday Maybe",
    description: "Promuovi idee pronte o archivia ciò che non interessa più.",
  },
  {
    key: "annual_goals_reviewed",
    label: "9. Obiettivi dell'anno",
    description: "Allinea la settimana ai tuoi obiettivi e azioni SMART.",
  },
];

function formatHabitValue(n: number): string {
  return Number.isInteger(n) ? String(n) : String(Number(n.toFixed(1)));
}

function habitStatusBadge(status: string): { label: string; className: string } {
  switch (status) {
    case "completed":
    case "on_track":
      return {
        label: "In linea",
        className: "bg-emerald-100 text-emerald-700",
      };
    case "in_progress":
    case "partial":
      return {
        label: "In corso",
        className: "bg-amber-100 text-amber-800",
      };
    case "exceeded":
      return {
        label: "Superato",
        className: "bg-red-100 text-red-700",
      };
    case "missed":
      return {
        label: "Mancata",
        className: "bg-rose-100 text-rose-700",
      };
    default:
      return {
        label: status,
        className: "bg-zinc-100 text-zinc-600",
      };
  }
}

function InlineNoteEditor({
  value,
  onChange,
  onSave,
  onCancel,
  isPending = false,
}: {
  value: string;
  onChange: (val: string) => void;
  onSave: () => void;
  onCancel: () => void;
  isPending?: boolean;
}) {
  return (
    <div className="mt-2 space-y-1.5">
      <textarea
        rows={2}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Aggiungi una nota..."
        className="w-full rounded-lg border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
      />
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onSave}
          disabled={isPending}
          className="rounded-md bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
        >
          Salva nota
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={isPending}
          className="rounded-md border border-zinc-200 px-2.5 py-1 text-[11px] font-medium text-zinc-600 hover:bg-zinc-50"
        >
          Annulla
        </button>
      </div>
    </div>
  );
}

export function WeeklyReviewWizard({
  review,
  onReviewUpdated,
}: WeeklyReviewWizardProps) {
  const [phase, setPhase] = useState<Phase>(1);
  const [activeStepIdx, setActiveStepIdx] = useState(0);
  const [brainDumpInput, setBrainDumpInput] = useState("");
  const [capturedTasks, setCapturedTasks] = useState<TaskOut[]>([]);
  const [selectedTask, setSelectedTask] = useState<TaskOut | null>(null);
  const [showAllYearGoals, setShowAllYearGoals] = useState(false);

  // Post-review state
  const [wentWell, setWentWell] = useState(review.went_well ?? "");
  const [stopDoing, setStopDoing] = useState(review.stop_doing ?? "");
  const [startDoing, setStartDoing] = useState(review.start_doing ?? "");
  const [weeklyGoals, setWeeklyGoals] = useState<WeeklyGoalItem[]>(
    review.weekly_goals ?? []
  );
  const [newWeeklyGoal, setNewWeeklyGoal] = useState("");
  const [copilotResult, setCopilotResult] =
    useState<WeeklyReviewCopilotOut | null>(null);

  // Step 3 inline note & previous-week goal state
  const [editingPrevGoalId, setEditingPrevGoalId] = useState<string | null>(
    null
  );
  const [prevGoalNoteDraft, setPrevGoalNoteDraft] = useState("");
  const [editingNextGoalId, setEditingNextGoalId] = useState<string | null>(
    null
  );
  const [nextGoalNoteDraft, setNextGoalNoteDraft] = useState("");
  const [prevGoalOverrides, setPrevGoalOverrides] = useState<
    Record<string, Partial<Pick<WeeklyGoalItem, "completed" | "notes">>>
  >({});

  useEffect(() => {
    setWentWell(review.went_well ?? "");
    setStopDoing(review.stop_doing ?? "");
    setStartDoing(review.start_doing ?? "");
    setWeeklyGoals(review.weekly_goals ?? []);
  }, [review]);

  const prevReviewIdRef = useRef(review.id);

  useEffect(() => {
    if (prevReviewIdRef.current === review.id) return;
    prevReviewIdRef.current = review.id;
    setPhase(1);
    setActiveStepIdx(0);
    setCopilotResult(null);
    setEditingPrevGoalId(null);
    setPrevGoalNoteDraft("");
    setEditingNextGoalId(null);
    setNextGoalNoteDraft("");
    setPrevGoalOverrides({});
  }, [review.id]);

  const { data: snapshot, isLoading: snapshotLoading } =
    useWeeklyReviewSnapshot(review.id);
  const isPastWeek = Boolean(snapshot?.is_past_week);
  const updateReview = useUpdateWeeklyReview();
  const completeReview = useCompleteWeeklyReview();
  const patchGoal = usePatchWeeklyReviewGoal(review.id);
  const copilot = useWeeklyReviewCopilot();
  const quickAdd = useQuickAddTask();
  const { showToast } = useToast();

  const handleGenerateCopilot = async () => {
    try {
      const res = await copilot.mutateAsync(review.id);
      setCopilotResult(res);
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Errore generazione bozza AI Copilot",
        "error"
      );
    }
  };

  const handleApplyCopilot = () => {
    if (!copilotResult) return;
    if (copilotResult.went_well_draft) setWentWell(copilotResult.went_well_draft);
    if (copilotResult.stop_doing_draft)
      setStopDoing(copilotResult.stop_doing_draft);
    if (copilotResult.start_doing_draft)
      setStartDoing(copilotResult.start_doing_draft);
    if (copilotResult.suggested_weekly_goals.length > 0) {
      const existingTexts = new Set(
        weeklyGoals.map((g) => g.text.toLowerCase())
      );
      const added: WeeklyGoalItem[] = copilotResult.suggested_weekly_goals
        .filter((t) => !existingTexts.has(t.toLowerCase()))
        .map((t, i) => ({
          id: `wg-ai-${Date.now()}-${i}`,
          text: t,
          completed: false,
        }));
      if (added.length > 0) {
        setWeeklyGoals((prev) => [...prev, ...added]);
      }
    }
    showToast("Bozze AI applicate ai campi", "success");
  };

  const toggleChecklist = async (key: keyof WeeklyReviewChecklistState) => {
    const nextVal = !review.checklist_state[key];
    try {
      const updated = await updateReview.mutateAsync({
        id: review.id,
        data: { checklist_state: { [key]: nextVal } },
      });
      onReviewUpdated(updated);
    } catch {
      showToast("Errore nel salvataggio checklist", "error");
    }
  };

  const handleBrainDumpSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!brainDumpInput.trim() || quickAdd.isPending) return;
    try {
      const res = await quickAdd.mutateAsync(brainDumpInput.trim());
      setCapturedTasks((prev) => [res.task, ...prev]);
      setBrainDumpInput("");
      showToast("Aggiunta in Inbox", "success");
    } catch {
      showToast("Errore nella cattura Brain Dump", "error");
    }
  };

  const handleSavePostReview = async () => {
    try {
      const updated = await updateReview.mutateAsync({
        id: review.id,
        data: {
          went_well: wentWell || null,
          stop_doing: stopDoing || null,
          start_doing: startDoing || null,
          weekly_goals: weeklyGoals,
        },
      });
      onReviewUpdated(updated);
      showToast("Riflessioni salvate", "success");
    } catch {
      showToast("Errore nel salvataggio", "error");
    }
  };

  const handleComplete = async () => {
    try {
      await updateReview.mutateAsync({
        id: review.id,
        data: {
          went_well: wentWell || null,
          stop_doing: stopDoing || null,
          start_doing: startDoing || null,
          weekly_goals: weeklyGoals,
        },
      });
      const completed = await completeReview.mutateAsync(review.id);
      onReviewUpdated(completed);
      showToast("Weekly Review completata! Ottimo lavoro.", "success");
    } catch {
      showToast("Errore nel completamento della review", "error");
    }
  };

  const handleAddWeeklyGoal = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWeeklyGoal.trim()) return;
    setWeeklyGoals((prev) => [
      ...prev,
      { id: `wg-${Date.now()}`, text: newWeeklyGoal.trim(), completed: false },
    ]);
    setNewWeeklyGoal("");
  };

  const handleTogglePrevGoal = async (goal: WeeklyGoalItem) => {
    const prevReviewId = snapshot?.previous_week_review_id;
    if (!prevReviewId) return;
    const nextCompleted = !goal.completed;
    setPrevGoalOverrides((prev) => ({
      ...prev,
      [goal.id]: { ...prev[goal.id], completed: nextCompleted },
    }));
    try {
      await patchGoal.mutateAsync({
        reviewId: prevReviewId,
        goalId: goal.id,
        data: { completed: nextCompleted },
      });
    } catch {
      setPrevGoalOverrides((prev) => ({
        ...prev,
        [goal.id]: { ...prev[goal.id], completed: goal.completed },
      }));
      showToast("Errore nell'aggiornamento dell'obiettivo", "error");
    }
  };

  const handleSavePrevGoalNote = async (goalId: string) => {
    const prevReviewId = snapshot?.previous_week_review_id;
    if (!prevReviewId) return;
    const trimmed = prevGoalNoteDraft.trim() || null;
    try {
      await patchGoal.mutateAsync({
        reviewId: prevReviewId,
        goalId,
        data: { notes: trimmed },
      });
      setPrevGoalOverrides((prev) => ({
        ...prev,
        [goalId]: { ...prev[goalId], notes: trimmed },
      }));
      setEditingPrevGoalId(null);
      setPrevGoalNoteDraft("");
    } catch {
      showToast("Errore nel salvataggio della nota", "error");
    }
  };

  const handleCarryOverGoal = (goal: WeeklyGoalItem) => {
    const trimmedLower = goal.text.trim().toLowerCase();
    if (
      weeklyGoals.some((g) => g.text.trim().toLowerCase() === trimmedLower)
    ) {
      return;
    }
    const newId =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `wg-${Date.now()}`;
    setWeeklyGoals((prev) => [
      ...prev,
      { id: newId, text: goal.text, completed: false, notes: null },
    ]);
  };

  const handleSaveNextGoalNote = (goalId: string) => {
    const trimmed = nextGoalNoteDraft.trim() || null;
    setWeeklyGoals((prev) =>
      prev.map((item) =>
        item.id === goalId ? { ...item, notes: trimmed } : item
      )
    );
    setEditingNextGoalId(null);
    setNextGoalNoteDraft("");
  };

  const getStepTasks = (key: keyof WeeklyReviewChecklistState): TaskOut[] => {
    if (!snapshot) return [];
    switch (key) {
      case "overdue_reviewed":
        return snapshot.overdue_tasks;
      case "inbox_planned":
        return snapshot.inbox_tasks;
      case "today_reviewed":
        return snapshot.today_tasks;
      case "week_reviewed":
        return snapshot.week_tasks;
      case "unscheduled_home_reviewed":
        return snapshot.unscheduled_home_tasks;
      case "unscheduled_projects_reviewed":
        return snapshot.unscheduled_project_tasks;
      case "waiting_for_reviewed":
        return snapshot.waiting_for_tasks;
      case "someday_maybe_reviewed":
        return snapshot.someday_maybe_tasks;
      default:
        return [];
    }
  };

  const getStepCount = (key: keyof WeeklyReviewChecklistState): number => {
    if (!snapshot) return 0;
    if (key === "annual_goals_reviewed") return snapshot.annual_goals.length;
    return getStepTasks(key).length;
  };

  const currentStep = PHASE2_STEPS[activeStepIdx];

  return (
    <div className="space-y-6">
      {/* Completed Banner */}
      {review.status === "completed" && (
        <div className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
          <div>
            <span className="font-semibold">
              Revisione della settimana ({review.week_start_date}) completata!
            </span>{" "}
            Puoi comunque rileggere o aggiornare i tuoi appunti qui sotto.
          </div>
        </div>
      )}

      {/* 3-Phase Stepper Nav */}
      <div className="grid grid-cols-3 gap-2 rounded-xl border border-zinc-200 bg-white p-1.5">
        {[
          { num: 1 as Phase, label: "Fase 1 · Pre-revisione" },
          { num: 2 as Phase, label: "Fase 2 · Durante (9 step)" },
          { num: 3 as Phase, label: "Fase 3 · Post-revisione" },
        ].map((p) => {
          const active = phase === p.num;
          return (
            <button
              key={p.num}
              type="button"
              onClick={() => setPhase(p.num)}
              className={`rounded-lg px-3 py-2 text-xs font-semibold transition-colors ${
                active
                  ? "bg-zinc-900 text-white"
                  : "text-zinc-600 hover:bg-zinc-100"
              }`}
            >
              {p.label}
            </button>
          );
        })}
      </div>

      {/* PHASE 1: Pre-revisione */}
      {phase === 1 && (
        <div className="space-y-4">
          <div className="rounded-xl border border-zinc-200 bg-white p-4">
            <label className="flex cursor-pointer items-center gap-3 text-sm font-medium text-zinc-900">
              <input
                type="checkbox"
                checked={review.checklist_state.email_reviewed}
                onChange={() => toggleChecklist("email_reviewed")}
                className="h-4 w-4 rounded border-zinc-300 text-zinc-900"
              />
              <Mail className="h-4 w-4 text-blue-600" />
              Revisionare le e-mail e svuotare eventuali inbox esterne
            </label>
          </div>

          <div className="rounded-xl border border-zinc-200 bg-white p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Brain className="h-4 w-4 text-purple-600" />
                <h3 className="text-sm font-semibold text-zinc-900">
                  Brain Dump rapido
                </h3>
              </div>
              <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-zinc-600">
                <input
                  type="checkbox"
                  checked={review.checklist_state.brain_dump_done}
                  onChange={() => toggleChecklist("brain_dump_done")}
                  className="h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
                />
                Brain dump completato
              </label>
            </div>
            <p className="text-xs text-zinc-500">
              Libera la mente scrivendo tutto ciò che non hai ancora censito:
              finirà subito in Inbox.
            </p>

            <form onSubmit={handleBrainDumpSubmit} className="flex gap-2">
              <input
                type="text"
                value={brainDumpInput}
                onChange={(e) => setBrainDumpInput(e.target.value)}
                placeholder="Brain dump: scrivi un'attività e premi Invio..."
                className="flex-1 rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
              <button
                type="submit"
                disabled={!brainDumpInput.trim() || quickAdd.isPending}
                className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
              >
                <Plus className="h-3.5 w-3.5" />
                Cattura
              </button>
            </form>

            {capturedTasks.length > 0 && (
              <div className="space-y-1.5 pt-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                  Appena catturate ({capturedTasks.length})
                </span>
                {capturedTasks.map((t) => (
                  <TaskRow key={t.id} task={t} onSelect={setSelectedTask} />
                ))}
              </div>
            )}
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setPhase(2)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800"
            >
              Vai alla Fase 2
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* PHASE 2: 9 Operational Steps */}
      {phase === 2 && (
        <div className="space-y-4">
          {isPastWeek && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <div>
                <span className="font-semibold">
                  Settimana passata ({review.week_start_date}):
                </span>{" "}
                le liste attività GTD qui sotto riflettono lo stato attuale
                (live) dei tuoi task, mentre il conteggio completate e
                l&apos;aderenza alle abitudini nella Fase 3 riflettono la
                settimana selezionata.
              </div>
            </div>
          )}
          <div className="grid gap-5 lg:grid-cols-[240px_1fr]">
          {/* Step Sidebar */}
          <div className="space-y-1 rounded-xl border border-zinc-200 bg-white p-2">
            {PHASE2_STEPS.map((step, idx) => {
              const checked = review.checklist_state[step.key];
              const active = idx === activeStepIdx;
              const count = getStepCount(step.key);

              return (
                <button
                  key={step.key}
                  type="button"
                  onClick={() => setActiveStepIdx(idx)}
                  className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                    active
                      ? "bg-zinc-900 font-semibold text-white"
                      : "text-zinc-700 hover:bg-zinc-100"
                  }`}
                >
                  <span className="flex items-center gap-2 truncate">
                    <span
                      className={`h-2 w-2 shrink-0 rounded-full ${
                        checked
                          ? "bg-emerald-500"
                          : active
                          ? "bg-white/40"
                          : "bg-zinc-300"
                      }`}
                    />
                    <span className="truncate">{step.label}</span>
                  </span>
                  <span
                    className={`ml-1 rounded px-1.5 py-0.5 text-[10px] tabular-nums ${
                      active
                        ? "bg-white/15 text-white"
                        : "bg-zinc-100 text-zinc-500"
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Step Content */}
          <div className="space-y-4">
            <div className="flex flex-col gap-2 rounded-xl border border-zinc-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-sm font-semibold text-zinc-900">
                  {currentStep.label}
                </h3>
                <p className="text-xs text-zinc-500">
                  {currentStep.description}
                </p>
              </div>
              <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-zinc-200 px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50">
                <input
                  type="checkbox"
                  checked={review.checklist_state[currentStep.key]}
                  onChange={() => toggleChecklist(currentStep.key)}
                  className="h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
                />
                Step completato
              </label>
            </div>

            {snapshotLoading ? (
              <div className="h-32 animate-pulse rounded-xl bg-zinc-200/60" />
            ) : currentStep.key === "annual_goals_reviewed" ? (
              <div className="space-y-4">
                {snapshot?.active_quarter_focus && (
                  <div className="space-y-3">
                    {/* Focus del Trimestre Attivo */}
                    <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/40 p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="rounded-md bg-indigo-600 px-2 py-0.5 text-xs font-bold text-white">
                            Q{snapshot.active_quarter_focus.quarter_number}
                          </span>
                          <h4 className="text-sm font-semibold text-zinc-900">
                            Focus del Trimestre Attivo
                            {snapshot.active_quarter_focus.theme
                              ? ` · ${snapshot.active_quarter_focus.theme}`
                              : ""}
                          </h4>
                        </div>
                        <div className="flex items-center gap-2 text-xs text-zinc-600">
                          <span className="inline-flex items-center gap-1 rounded bg-white px-2 py-0.5 font-medium ring-1 ring-zinc-200">
                            <Clock className="h-3 w-3" />
                            {snapshot.active_quarter_focus.weekly_hours_needed}{" "}
                            h/sett.
                            {snapshot.active_quarter_focus
                              .weekly_hours_budget !== null
                              ? ` / ${snapshot.active_quarter_focus.weekly_hours_budget} h`
                              : ""}
                          </span>
                          {snapshot.active_quarter_focus.review_date && (
                            <span className="inline-flex items-center gap-1 text-[11px]">
                              <Calendar className="h-3 w-3" />
                              Review: {snapshot.active_quarter_focus.review_date}
                            </span>
                          )}
                        </div>
                      </div>

                      {snapshot.active_quarter_focus.notes && (
                        <p className="text-xs text-zinc-600">
                          {snapshot.active_quarter_focus.notes}
                        </p>
                      )}

                      <div className="flex flex-wrap gap-2">
                        {snapshot.active_quarter_focus.domino_goal && (
                          <span className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2.5 py-1 text-xs font-semibold text-amber-900">
                            <Star className="h-3 w-3 fill-amber-500 text-amber-600" />
                            Domino:{" "}
                            {snapshot.active_quarter_focus.domino_goal.title}
                          </span>
                        )}
                        {snapshot.active_quarter_focus.primary_goal && (
                          <span className="inline-flex items-center gap-1 rounded-md bg-white px-2.5 py-1 text-xs font-semibold text-indigo-800 ring-1 ring-indigo-200">
                            Focus principale:{" "}
                            {snapshot.active_quarter_focus.primary_goal.title}
                          </span>
                        )}
                      </div>

                      {snapshot.active_quarter_focus.micro_goals.length > 0 && (
                        <div className="space-y-1 border-t border-indigo-100 pt-2">
                          <div className="text-[11px] font-semibold uppercase tracking-wider text-indigo-900/70">
                            Micro-obiettivi Q
                            {snapshot.active_quarter_focus.quarter_number}
                          </div>
                          <div className="grid gap-1 sm:grid-cols-2">
                            {snapshot.active_quarter_focus.micro_goals.map(
                              (mg) => (
                                <div
                                  key={mg.id}
                                  className="flex items-center gap-1.5 text-xs text-zinc-700"
                                >
                                  <CheckCircle2
                                    className={`h-3.5 w-3.5 shrink-0 ${
                                      mg.completed
                                        ? "text-emerald-600"
                                        : "text-zinc-300"
                                    }`}
                                  />
                                  <span
                                    className={
                                      mg.completed
                                        ? "text-zinc-400 line-through"
                                        : ""
                                    }
                                  >
                                    {mg.text}
                                  </span>
                                </div>
                              )
                            )}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Azioni SMART del trimestre */}
                    {snapshot.active_quarter_focus.smart_actions.length > 0 && (
                      <div className="rounded-xl border border-zinc-200 bg-white p-3.5 space-y-2">
                        <div className="flex items-center justify-between">
                          <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                            Azioni SMART del trimestre (
                            {snapshot.active_quarter_focus.smart_actions.length})
                          </h4>
                          {snapshot.active_quarter_focus.stale_actions_count >
                            0 && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                              <AlertTriangle className="h-3 w-3" />
                              {
                                snapshot.active_quarter_focus
                                  .stale_actions_count
                              }{" "}
                              ferme &gt;14 gg
                            </span>
                          )}
                        </div>
                        <div className="space-y-1.5">
                          {snapshot.active_quarter_focus.smart_actions.map(
                            (item) => (
                              <div
                                key={item.action.id}
                                className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-xs ${
                                  item.is_stale
                                    ? "border-amber-200 bg-amber-50/50"
                                    : "border-zinc-100 bg-zinc-50/50"
                                }`}
                              >
                                <div className="flex items-center gap-2">
                                  <CheckCircle2
                                    className={`h-3.5 w-3.5 shrink-0 ${
                                      item.action.completed
                                        ? "text-emerald-600"
                                        : "text-zinc-300"
                                    }`}
                                  />
                                  <span
                                    className={
                                      item.action.completed
                                        ? "text-zinc-400 line-through"
                                        : "text-zinc-800"
                                    }
                                  >
                                    {item.action.text}
                                  </span>
                                  <span className="text-[11px] text-zinc-400">
                                    ({item.goal_title})
                                  </span>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  {item.action.due_date && (
                                    <span className="rounded bg-white px-1.5 py-0.5 text-[10px] text-zinc-600 ring-1 ring-zinc-200">
                                      {item.action.due_date}
                                    </span>
                                  )}
                                  {item.action.linked_task_id && (
                                    <span className="inline-flex items-center gap-0.5 rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">
                                      <Link2 className="h-2.5 w-2.5" />
                                      Task
                                    </span>
                                  )}
                                  {item.is_stale && (
                                    <span className="inline-flex items-center gap-0.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                                      <AlertTriangle className="h-2.5 w-2.5" />
                                      Ferma &gt;14 gg
                                    </span>
                                  )}
                                </div>
                              </div>
                            )
                          )}
                        </div>
                      </div>
                    )}

                    {/* Check Regola anti fallimento */}
                    {snapshot.active_quarter_focus.anti_failure_rule && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200/80 bg-amber-50/40 px-3.5 py-2.5 text-xs">
                        <div className="flex items-center gap-2 text-zinc-800">
                          <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
                          <span className="font-semibold">
                            Regola anti fallimento:
                          </span>
                          <span>
                            {
                              snapshot.active_quarter_focus.anti_failure_rule
                                .rule
                            }
                          </span>
                        </div>
                        <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-semibold text-amber-800 ring-1 ring-amber-200">
                          {
                            snapshot.active_quarter_focus.anti_failure_rule.days.filter(
                              (d) => d.respected === true
                            ).length
                          }{" "}
                          / 7 giorni
                        </span>
                      </div>
                    )}
                  </div>
                )}

                {snapshot?.habit_summary &&
                  snapshot.habit_summary.active_habits_count > 0 && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-orange-200/70 bg-orange-50/40 px-3.5 py-2.5 text-xs">
                      <div className="flex items-center gap-2 text-zinc-800">
                        <Flame className="h-3.5 w-3.5 text-orange-500" />
                        <span className="font-medium">
                          Aderenza abitudini questa settimana:
                        </span>
                        <span className="font-semibold text-zinc-900">
                          {Math.round(
                            snapshot.habit_summary.overall_adherence_pct
                          )}
                          %
                        </span>
                        <span className="text-zinc-500">
                          ({snapshot.habit_summary.active_habits_count} attive)
                        </span>
                      </div>
                      <Link
                        href="/habits"
                        className="font-medium text-emerald-700 hover:underline"
                      >
                        Apri tracker
                      </Link>
                    </div>
                  )}

                {snapshot && snapshot.annual_goals.length > 0 ? (
                  (() => {
                    const activeQId = snapshot.active_quarter_focus?.quarter_id;
                    const nonSomeday = snapshot.annual_goals.filter(
                      (g) => g.status !== "someday"
                    );
                    const displayedGoals =
                      !showAllYearGoals && activeQId
                        ? nonSomeday.filter((g) => g.quarter_id === activeQId)
                        : nonSomeday;
                    return (
                      <div className="space-y-2.5">
                        {activeQId && (
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-medium text-zinc-500">
                              {showAllYearGoals
                                ? `Tutti gli obiettivi dell'anno (${nonSomeday.length})`
                                : `Obiettivi Q${snapshot.active_quarter_focus?.quarter_number} (${displayedGoals.length})`}
                            </span>
                            <button
                              type="button"
                              onClick={() => setShowAllYearGoals((v) => !v)}
                              className="text-xs font-medium text-indigo-600 hover:underline"
                            >
                              {showAllYearGoals
                                ? `Mostra solo Q${snapshot.active_quarter_focus?.quarter_number}`
                                : "Mostra tutti gli obiettivi dell'anno"}
                            </button>
                          </div>
                        )}
                        {displayedGoals.length > 0 ? (
                          <div className="grid gap-3 md:grid-cols-2">
                            {displayedGoals.map((g) => (
                              <GoalCard key={g.id} goal={g} compact />
                            ))}
                          </div>
                        ) : (
                          <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 p-6 text-center text-xs text-zinc-500">
                            Nessun obiettivo assegnato a questo trimestre.
                          </div>
                        )}
                      </div>
                    );
                  })()
                ) : (
                  <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 p-8 text-center text-xs text-zinc-500">
                    Nessun obiettivo annuale definito.
                  </div>
                )}
              </div>
            ) : getStepTasks(currentStep.key).length === 0 ? (
              <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 p-8 text-center text-xs text-zinc-500">
                Nessuna attività in questo step!
              </div>
            ) : (
              <div className="space-y-2">
                {getStepTasks(currentStep.key).map((t) => (
                  <TaskRow key={t.id} task={t} onSelect={setSelectedTask} />
                ))}
              </div>
            )}

            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={() =>
                  activeStepIdx > 0
                    ? setActiveStepIdx((i) => i - 1)
                    : setPhase(1)
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Precedente
              </button>
              <button
                type="button"
                onClick={() =>
                  activeStepIdx < PHASE2_STEPS.length - 1
                    ? setActiveStepIdx((i) => i + 1)
                    : setPhase(3)
                }
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800"
              >
                {activeStepIdx < PHASE2_STEPS.length - 1
                  ? "Prossimo step"
                  : "Vai alla Fase 3"}
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
          </div>
        </div>
      )}

      {/* PHASE 3: Post-revisione */}
      {phase === 3 && (
        <div className="space-y-5">
          {/* AI Weekly Review Copilot */}
          <div className="rounded-xl border border-indigo-200/80 bg-gradient-to-br from-indigo-50/60 via-white to-white p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Wand2 className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-semibold text-zinc-900">
                  AI Weekly Review Copilot
                </h3>
              </div>
              <button
                type="button"
                onClick={handleGenerateCopilot}
                disabled={copilot.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {copilot.isPending
                  ? "Analizzo la settimana..."
                  : "Genera bozza con AI Copilot"}
              </button>
            </div>

            {copilotResult && (
              <div className="space-y-3 border-t border-indigo-100 pt-3 text-xs">
                <p className="leading-relaxed text-zinc-700">
                  {copilotResult.summary}
                </p>

                {copilotResult.chronic_postponed_tasks.length > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-2.5 space-y-1">
                    <div className="flex items-center gap-1.5 font-semibold text-amber-900">
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                      Task rimandati spesso
                    </div>
                    <ul className="space-y-1">
                      {copilotResult.chronic_postponed_tasks.map((t) => (
                        <li
                          key={t.id}
                          className="flex items-center justify-between text-amber-900"
                        >
                          <span>{t.title}</span>
                          <span className="rounded bg-amber-200/70 px-1.5 py-0.5 text-[10px] font-semibold">
                            {t.postpone_count} rinvii
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <button
                  type="button"
                  onClick={handleApplyCopilot}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-300 bg-white px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-50"
                >
                  Applica bozze ai campi
                </button>
              </div>
            )}
          </div>

          {/* Weekly Summary */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-zinc-200 bg-white p-4">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
                Riepilogo settimana
              </div>
              <p className="mt-2 text-sm font-semibold text-zinc-900">
                {snapshot?.completed_this_week_count ?? 0}{" "}
                {isPastWeek
                  ? "attività completate nella settimana"
                  : "attività completate questa settimana"}
              </p>
            </div>

            <div className="rounded-xl border border-zinc-200 bg-white p-4">
              <div className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Obiettivi settimana precedente
              </div>
              {snapshot?.previous_week_start_date && (
                <p className="mt-0.5 text-[11px] text-zinc-400">
                  Settimana del {snapshot.previous_week_start_date}
                </p>
              )}
              {snapshot?.previous_week_goals &&
              snapshot.previous_week_goals.length > 0 ? (
                <ul className="mt-2 space-y-2.5 text-xs text-zinc-700">
                  {snapshot.previous_week_goals.map((pg) => {
                    const effectiveGoal: WeeklyGoalItem = {
                      ...pg,
                      ...prevGoalOverrides[pg.id],
                    };
                    const canPatch = Boolean(snapshot.previous_week_review_id);
                    const isEditing = editingPrevGoalId === effectiveGoal.id;
                    const alreadyCarried = weeklyGoals.some(
                      (g) =>
                        g.text.trim().toLowerCase() ===
                        effectiveGoal.text.trim().toLowerCase()
                    );
                    const showCarryOver =
                      !effectiveGoal.completed || Boolean(effectiveGoal.notes);

                    return (
                      <li
                        key={effectiveGoal.id}
                        className="rounded-lg border border-zinc-100 bg-zinc-50/50 p-2"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <label className="flex flex-1 cursor-pointer items-start gap-2">
                            <input
                              type="checkbox"
                              checked={effectiveGoal.completed}
                              disabled={!canPatch || patchGoal.isPending}
                              onChange={() =>
                                handleTogglePrevGoal(effectiveGoal)
                              }
                              className="mt-0.5 h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900 disabled:opacity-50"
                            />
                            <div className="min-w-0 flex-1">
                              <span
                                className={
                                  effectiveGoal.completed
                                    ? "line-through text-zinc-400"
                                    : "text-zinc-800"
                                }
                              >
                                {effectiveGoal.text}
                              </span>
                              {effectiveGoal.notes && (
                                <p className="mt-0.5 text-[11px] text-zinc-500">
                                  {effectiveGoal.notes}
                                </p>
                              )}
                            </div>
                          </label>
                        </div>

                        {!isEditing && (
                          <div className="mt-1.5 flex flex-wrap items-center gap-2 pl-5">
                            {canPatch && (
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingPrevGoalId(effectiveGoal.id);
                                  setPrevGoalNoteDraft(
                                    effectiveGoal.notes ?? ""
                                  );
                                }}
                                className="text-[11px] font-medium text-zinc-500 hover:text-zinc-800 hover:underline"
                              >
                                {effectiveGoal.notes
                                  ? "Modifica nota"
                                  : "Aggiungi nota"}
                              </button>
                            )}
                            {showCarryOver &&
                              (alreadyCarried ? (
                                <button
                                  type="button"
                                  disabled
                                  className="text-[11px] font-medium text-zinc-400 cursor-not-allowed"
                                >
                                  Già riportato
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleCarryOverGoal(effectiveGoal)
                                  }
                                  className="text-[11px] font-medium text-emerald-700 hover:text-emerald-800 hover:underline"
                                >
                                  Riporta nella prossima settimana
                                </button>
                              ))}
                          </div>
                        )}

                        {isEditing && (
                          <div className="pl-5">
                            <InlineNoteEditor
                              value={prevGoalNoteDraft}
                              onChange={setPrevGoalNoteDraft}
                              onSave={() =>
                                handleSavePrevGoalNote(effectiveGoal.id)
                              }
                              onCancel={() => {
                                setEditingPrevGoalId(null);
                                setPrevGoalNoteDraft("");
                              }}
                              isPending={patchGoal.isPending}
                            />
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="mt-2 text-xs text-zinc-400">
                  Nessun obiettivo dalla settimana scorsa.
                </p>
              )}
            </div>
          </div>

          {/* Habit Adherence Summary */}
          {snapshot?.habit_summary &&
            snapshot.habit_summary.active_habits_count > 0 && (
              <div className="rounded-xl border border-zinc-200 bg-white p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Flame className="h-4 w-4 text-orange-500" />
                    <h3 className="text-sm font-semibold text-zinc-900">
                      Aderenza Abitudini della Settimana
                    </h3>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        snapshot.habit_summary.overall_adherence_pct >= 80
                          ? "bg-emerald-100 text-emerald-700"
                          : snapshot.habit_summary.overall_adherence_pct >= 50
                          ? "bg-amber-100 text-amber-800"
                          : "bg-rose-100 text-rose-700"
                      }`}
                    >
                      {Math.round(snapshot.habit_summary.overall_adherence_pct)}%
                    </span>
                  </div>
                  <Link
                    href="/habits"
                    className="text-xs font-medium text-emerald-700 hover:text-emerald-800 hover:underline"
                  >
                    Apri tracker
                  </Link>
                </div>

                <div className="grid gap-2 sm:grid-cols-2">
                  {snapshot.habit_summary.items.map((item) => {
                    const badge = habitStatusBadge(item.status);
                    const progressLabel =
                      item.cadence_type === "weekly"
                        ? `${formatHabitValue(item.week_value)}/${formatHabitValue(
                            item.week_target
                          )}${item.unit ? ` ${item.unit}` : ""}`
                        : `${item.completed_periods}/${item.scheduled_periods}`;
                    const streakLabel =
                      item.streak_unit === "weeks"
                        ? `${item.current_streak} sett.`
                        : `${item.current_streak}g`;

                    return (
                      <div
                        key={item.habit_id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-zinc-200/80 bg-zinc-50/50 px-3 py-2 text-xs"
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          <div
                            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-white"
                            style={{ backgroundColor: item.color || "#10b981" }}
                          >
                            <HabitIcon
                              name={item.icon}
                              className="h-3.5 w-3.5"
                            />
                          </div>
                          <div className="min-w-0">
                            <div className="truncate font-semibold text-zinc-900">
                              {item.title}
                            </div>
                            <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                              <span>{progressLabel}</span>
                              <span className="text-orange-600 font-medium">
                                🔥 {streakLabel}
                              </span>
                            </div>
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1.5">
                          <span className="font-semibold text-zinc-700">
                            {Math.round(item.adherence_pct)}%
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${badge.className}`}
                          >
                            {badge.label}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

          {/* Reflection Fields */}
          <div className="grid gap-4 md:grid-cols-3">
            <div className="rounded-xl border border-zinc-200 bg-white p-4">
              <label
                htmlFor="wr-went-well"
                className="mb-1.5 block text-xs font-semibold text-zinc-700"
              >
                Cosa è andato bene?
              </label>
              <textarea
                id="wr-went-well"
                rows={4}
                value={wentWell}
                onChange={(e) => setWentWell(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div className="rounded-xl border border-zinc-200 bg-white p-4">
              <label
                htmlFor="wr-stop-doing"
                className="mb-1.5 block text-xs font-semibold text-zinc-700"
              >
                Cosa dovrei smettere di fare?
              </label>
              <textarea
                id="wr-stop-doing"
                rows={4}
                value={stopDoing}
                onChange={(e) => setStopDoing(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div className="rounded-xl border border-zinc-200 bg-white p-4">
              <label
                htmlFor="wr-start-doing"
                className="mb-1.5 block text-xs font-semibold text-zinc-700"
              >
                Cosa dovrei iniziare a fare?
              </label>
              <textarea
                id="wr-start-doing"
                rows={4}
                value={startDoing}
                onChange={(e) => setStartDoing(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>
          </div>

          {/* Weekly Goals */}
          <div className="rounded-xl border border-zinc-200 bg-white p-4 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
              Obiettivi della prossima settimana
            </h3>
            <div className="space-y-2">
              {weeklyGoals.map((wg) => {
                const isEditing = editingNextGoalId === wg.id;
                return (
                  <div
                    key={wg.id}
                    className="rounded-lg border border-zinc-100 bg-zinc-50/50 p-2 text-sm"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <label className="flex flex-1 cursor-pointer items-start gap-2 text-zinc-800">
                        <input
                          type="checkbox"
                          checked={wg.completed}
                          onChange={() =>
                            setWeeklyGoals((prev) =>
                              prev.map((item) =>
                                item.id === wg.id
                                  ? { ...item, completed: !item.completed }
                                  : item
                              )
                            )
                          }
                          className="mt-1 h-4 w-4 rounded border-zinc-300 text-zinc-900"
                        />
                        <div className="min-w-0 flex-1">
                          <span
                            className={
                              wg.completed ? "line-through text-zinc-400" : ""
                            }
                          >
                            {wg.text}
                          </span>
                          {wg.notes && (
                            <p className="mt-0.5 text-xs text-zinc-500">
                              {wg.notes}
                            </p>
                          )}
                        </div>
                      </label>
                      <div className="flex items-center gap-1">
                        {!isEditing && (
                          <button
                            type="button"
                            onClick={() => {
                              setEditingNextGoalId(wg.id);
                              setNextGoalNoteDraft(wg.notes ?? "");
                            }}
                            className="rounded px-1.5 py-0.5 text-[11px] font-medium text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800"
                          >
                            {wg.notes ? "Modifica nota" : "Aggiungi nota"}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() =>
                            setWeeklyGoals((prev) =>
                              prev.filter((x) => x.id !== wg.id)
                            )
                          }
                          aria-label="Rimuovi obiettivo settimanale"
                          className="rounded p-1 text-zinc-400 hover:text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                    {isEditing && (
                      <div className="pl-6">
                        <InlineNoteEditor
                          value={nextGoalNoteDraft}
                          onChange={setNextGoalNoteDraft}
                          onSave={() => handleSaveNextGoalNote(wg.id)}
                          onCancel={() => {
                            setEditingNextGoalId(null);
                            setNextGoalNoteDraft("");
                          }}
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <form onSubmit={handleAddWeeklyGoal} className="flex gap-2">
              <input
                type="text"
                value={newWeeklyGoal}
                onChange={(e) => setNewWeeklyGoal(e.target.value)}
                placeholder="+ Aggiungi obiettivo della settimana..."
                className="flex-1 rounded-lg border border-zinc-200 px-3 py-1.5 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
              <button
                type="submit"
                disabled={!newWeeklyGoal.trim()}
                className="rounded-lg border border-zinc-200 px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-40"
              >
                Aggiungi
              </button>
            </form>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={handleSavePostReview}
              disabled={updateReview.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              <Save className="h-3.5 w-3.5" />
              Salva bozza
            </button>

            <button
              type="button"
              onClick={handleComplete}
              disabled={completeReview.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-5 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              {completeReview.isPending
                ? "Completamento..."
                : "Completa Revisione Settimanale"}
            </button>
          </div>
        </div>
      )}

      <TaskDetailDrawer
        task={selectedTask}
        onClose={() => setSelectedTask(null)}
      />
    </div>
  );
}
