"use client";

import React, { useEffect, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Lightbulb,
  Plus,
  Save,
  ShieldAlert,
  Sparkles,
  Trash2,
  Wand2,
} from "lucide-react";
import { useUpdateAnnualPlan } from "@/lib/hooks";
import type {
  AntiFailureDayItem,
  AntiFailureRule,
  AnnualPlanOut,
  ObstacleItem,
  RetrospectiveAreaEntry,
  WishItem,
} from "@/lib/types";
import { useAiChat, useToast } from "../Providers";

const RETRO_AREAS: { key: string; label: string }[] = [
  { key: "work", label: "Lavoro" },
  { key: "finances", label: "Finanze" },
  { key: "health", label: "Salute" },
  { key: "relationships", label: "Relazioni" },
  { key: "personal_growth", label: "Crescita personale" },
];

function createDefaultDays(existing?: AntiFailureDayItem[]): AntiFailureDayItem[] {
  const map = new Map((existing ?? []).map((d) => [d.day, d]));
  return Array.from({ length: 7 }, (_, i) => {
    const day = i + 1;
    return map.get(day) ?? { day, respected: null, note: "" };
  });
}

export function RetrospectiveObstaclesTab({ plan }: { plan: AnnualPlanOut }) {
  const updatePlan = useUpdateAnnualPlan(plan.year);
  const { showToast } = useToast();
  const { openCoachingChat } = useAiChat();

  const [wishes, setWishes] = useState<WishItem[]>(plan.wishes ?? []);
  const [retroAreas, setRetroAreas] = useState<
    Record<string, RetrospectiveAreaEntry>
  >(plan.retrospective_areas ?? {});
  const [topLessons, setTopLessons] = useState<string[]>(
    plan.top_lessons && plan.top_lessons.length > 0 ? plan.top_lessons : [""]
  );
  const [obstacles, setObstacles] = useState<ObstacleItem[]>(
    plan.obstacles ?? []
  );
  const [antiFailureRule, setAntiFailureRule] = useState<AntiFailureRule>({
    rule: plan.anti_failure_rule?.rule ?? "",
    start_date: plan.anti_failure_rule?.start_date ?? "",
    days: createDefaultDays(plan.anti_failure_rule?.days),
  });
  const [showLegacyNotes, setShowLegacyNotes] = useState(false);

  useEffect(() => {
    setWishes(plan.wishes ?? []);
    setRetroAreas(plan.retrospective_areas ?? {});
    setTopLessons(
      plan.top_lessons && plan.top_lessons.length > 0 ? plan.top_lessons : [""]
    );
    setObstacles(plan.obstacles ?? []);
    setAntiFailureRule({
      rule: plan.anti_failure_rule?.rule ?? "",
      start_date: plan.anti_failure_rule?.start_date ?? "",
      days: createDefaultDays(plan.anti_failure_rule?.days),
    });
  }, [plan]);

  const legacyEntries = Object.entries(plan.retrospective ?? {}).filter(
    ([, val]) => typeof val === "string" && val.trim().length > 0
  );

  const respectedDaysCount = antiFailureRule.days.filter(
    (d) => d.respected === true
  ).length;

  const handleSave = async () => {
    try {
      await updatePlan.mutateAsync({
        wishes: wishes.filter((w) => w.text.trim().length > 0),
        retrospective_areas: retroAreas,
        top_lessons: topLessons.map((l) => l.trim()).filter(Boolean).slice(0, 3),
        obstacles: obstacles.filter((o) => o.title.trim().length > 0),
        anti_failure_rule: antiFailureRule.rule.trim()
          ? {
              rule: antiFailureRule.rule.trim(),
              start_date: antiFailureRule.start_date || null,
              days: antiFailureRule.days,
            }
          : null,
      });
      showToast("Retrospettiva & ostacoli salvati", "success");
    } catch {
      showToast("Errore nel salvataggio", "error");
    }
  };

  return (
    <div className="space-y-6">
      {/* Coaching CTA Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-200/80 bg-indigo-50/40 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">
            Passo 1 & 2 · Retrospettiva & Ostacoli
          </h2>
          <p className="text-xs text-zinc-500">
            Fai chiarezza sui tuoi desideri, sulle lezioni apprese e sulle contromisure agli ostacoli ricorrenti.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              openCoachingChat({
                mode: "step1_obstacles",
                year: plan.year,
                title: "Passo 1: Ostacoli & Regola anti fallimento",
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
          >
            <Wand2 className="h-3.5 w-3.5" />
            Coach AI (Passo 1)
          </button>
          <button
            type="button"
            onClick={() =>
              openCoachingChat({
                mode: "step2_retrospective",
                year: plan.year,
                title: "Passo 2: Retrospettiva & Lezioni",
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
          >
            <Wand2 className="h-3.5 w-3.5" />
            Coach AI (Passo 2)
          </button>
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={updatePlan.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            Salva sezione
          </button>
        </div>
      </div>

      {/* Wishes (max 3) */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-amber-500" />
            <h3 className="text-sm font-semibold text-zinc-900">
              I 3 desideri (12 mesi)
            </h3>
          </div>
          {wishes.length < 3 && (
            <button
              type="button"
              onClick={() =>
                setWishes((prev) => [
                  ...prev,
                  {
                    id: `wish-${Date.now()}`,
                    text: "",
                    motivation: 8,
                    plus_one: "",
                  },
                ])
              }
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Aggiungi desiderio
            </button>
          )}
        </div>

        {wishes.length === 0 ? (
          <p className="text-xs text-zinc-400">
            Aggiungi fino a 3 desideri concreti per i prossimi 12 mesi.
          </p>
        ) : (
          <div className="space-y-3">
            {wishes.map((w, idx) => (
              <div
                key={w.id}
                className="rounded-lg border border-zinc-200/80 bg-zinc-50/50 p-3 space-y-2"
              >
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-zinc-400">
                    #{idx + 1}
                  </span>
                  <input
                    type="text"
                    value={w.text}
                    onChange={(e) =>
                      setWishes((prev) =>
                        prev.map((item) =>
                          item.id === w.id
                            ? { ...item, text: e.target.value }
                            : item
                        )
                      )
                    }
                    placeholder="Cosa desideri realizzare nei prossimi 12 mesi?"
                    className="flex-1 rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900"
                  />
                  <button
                    type="button"
                    aria-label={`Rimuovi desiderio ${idx + 1}`}
                    onClick={() =>
                      setWishes((prev) => prev.filter((item) => item.id !== w.id))
                    }
                    className="rounded p-1 text-zinc-400 hover:text-red-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <label className="flex items-center gap-2 text-xs text-zinc-600">
                    <span>Motivazione ({w.motivation}/10):</span>
                    <input
                      type="range"
                      min={1}
                      max={10}
                      value={w.motivation}
                      onChange={(e) =>
                        setWishes((prev) =>
                          prev.map((item) =>
                            item.id === w.id
                              ? { ...item, motivation: Number(e.target.value) }
                              : item
                          )
                        )
                      }
                      className="flex-1"
                    />
                  </label>
                  <input
                    type="text"
                    value={w.plus_one ?? ""}
                    onChange={(e) =>
                      setWishes((prev) =>
                        prev.map((item) =>
                          item.id === w.id
                            ? { ...item, plus_one: e.target.value }
                            : item
                        )
                      )
                    }
                    placeholder="+1 punto: cosa lo renderebbe un 10?"
                    className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Legacy Notes Banner */}
      {legacyEntries.length > 0 && (
        <div className="rounded-xl border border-zinc-200 bg-zinc-50/80 p-3">
          <button
            type="button"
            onClick={() => setShowLegacyNotes((v) => !v)}
            className="flex w-full items-center justify-between text-xs font-medium text-zinc-700"
          >
            <span>Note {plan.year} esistenti ({legacyEntries.length} sezioni)</span>
            {showLegacyNotes ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </button>
          {showLegacyNotes && (
            <div className="mt-2 space-y-2 border-t border-zinc-200 pt-2 text-xs text-zinc-600">
              {legacyEntries.map(([k, v]) => (
                <div key={k}>
                  <span className="font-semibold capitalize">{k}: </span>
                  <span className="whitespace-pre-wrap">{v}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Retrospective by Area */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-4">
        <h3 className="text-sm font-semibold text-zinc-900">
          Retrospettiva per aree
        </h3>
        <div className="grid gap-4 md:grid-cols-2">
          {RETRO_AREAS.map(({ key, label }) => {
            const entry = retroAreas[key] ?? {};
            const updateEntry = (patch: Partial<RetrospectiveAreaEntry>) =>
              setRetroAreas((prev) => ({
                ...prev,
                [key]: { ...prev[key], ...patch },
              }));

            return (
              <div
                key={key}
                className="rounded-lg border border-zinc-200/80 p-3.5 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-zinc-900">
                    {label}
                  </span>
                  <div className="flex items-center gap-1">
                    {[1, 2, 3, 4, 5].map((rating) => (
                      <button
                        key={rating}
                        type="button"
                        onClick={() => updateEntry({ rating })}
                        aria-label={`Voto ${label} ${rating}`}
                        className={`h-6 w-6 rounded-full text-xs font-semibold transition-colors ${
                          entry.rating === rating
                            ? "bg-zinc-900 text-white"
                            : "bg-zinc-100 text-zinc-600 hover:bg-zinc-200"
                        }`}
                      >
                        {rating}
                      </button>
                    ))}
                  </div>
                </div>
                <input
                  type="text"
                  value={entry.went_well ?? ""}
                  onChange={(e) => updateEntry({ went_well: e.target.value })}
                  placeholder="Cosa ha funzionato"
                  className="w-full rounded-md border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-800"
                />
                <input
                  type="text"
                  value={entry.went_wrong ?? ""}
                  onChange={(e) => updateEntry({ went_wrong: e.target.value })}
                  placeholder="Cosa non ha funzionato"
                  className="w-full rounded-md border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-800"
                />
                <input
                  type="text"
                  value={entry.lesson ?? ""}
                  onChange={(e) => updateEntry({ lesson: e.target.value })}
                  placeholder="Cosa ho imparato (cosa cambio)"
                  className="w-full rounded-md border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-800"
                />
              </div>
            );
          })}
        </div>
      </section>

      {/* Top 3 Lessons */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-amber-500" />
            <h3 className="text-sm font-semibold text-zinc-900">
              Le 3 lezioni chiave
            </h3>
          </div>
          {topLessons.length < 3 && (
            <button
              type="button"
              onClick={() => setTopLessons((prev) => [...prev, ""])}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Aggiungi lezione
            </button>
          )}
        </div>
        <div className="space-y-2">
          {topLessons.map((lesson, idx) => (
            <div key={idx} className="flex items-center gap-2">
              <span className="text-xs font-semibold text-zinc-400">
                {idx + 1}.
              </span>
              <input
                type="text"
                value={lesson}
                onChange={(e) =>
                  setTopLessons((prev) =>
                    prev.map((l, i) => (i === idx ? e.target.value : l))
                  )
                }
                placeholder={`Lezione chiave #${idx + 1}`}
                className="flex-1 rounded-md border border-zinc-200 px-2.5 py-1.5 text-sm text-zinc-900"
              />
              {topLessons.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    setTopLessons((prev) => prev.filter((_, i) => i !== idx))
                  }
                  className="rounded p-1 text-zinc-400 hover:text-red-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Obstacles & Countermeasures */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-500" />
            <h3 className="text-sm font-semibold text-zinc-900">
              Ostacoli ricorrenti & Contromisure
            </h3>
          </div>
          {obstacles.length < 3 && (
            <button
              type="button"
              onClick={() =>
                setObstacles((prev) => [
                  ...prev,
                  {
                    id: `obs-${Date.now()}`,
                    title: "",
                    trigger: "",
                    countermeasure: "",
                    tool: "",
                  },
                ])
              }
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Aggiungi ostacolo
            </button>
          )}
        </div>
        <div className="space-y-3">
          {obstacles.map((obs, idx) => (
            <div
              key={obs.id}
              className="rounded-lg border border-zinc-200/80 bg-zinc-50/50 p-3 space-y-2"
            >
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={obs.title}
                  onChange={(e) =>
                    setObstacles((prev) =>
                      prev.map((o) =>
                        o.id === obs.id ? { ...o, title: e.target.value } : o
                      )
                    )
                  }
                  placeholder={`Ostacolo #${idx + 1} (es. Procrastinazione serale)`}
                  className="flex-1 rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900"
                />
                <button
                  type="button"
                  onClick={() =>
                    setObstacles((prev) => prev.filter((o) => o.id !== obs.id))
                  }
                  className="rounded p-1 text-zinc-400 hover:text-red-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="grid gap-2 sm:grid-cols-3">
                <input
                  type="text"
                  value={obs.trigger ?? ""}
                  onChange={(e) =>
                    setObstacles((prev) =>
                      prev.map((o) =>
                        o.id === obs.id ? { ...o, trigger: e.target.value } : o
                      )
                    )
                  }
                  placeholder="Quando si presenta"
                  className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                />
                <input
                  type="text"
                  value={obs.countermeasure ?? ""}
                  onChange={(e) =>
                    setObstacles((prev) =>
                      prev.map((o) =>
                        o.id === obs.id
                          ? { ...o, countermeasure: e.target.value }
                          : o
                      )
                    )
                  }
                  placeholder="Contromisura"
                  className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                />
                <input
                  type="text"
                  value={obs.tool ?? ""}
                  onChange={(e) =>
                    setObstacles((prev) =>
                      prev.map((o) =>
                        o.id === obs.id ? { ...o, tool: e.target.value } : o
                      )
                    )
                  }
                  placeholder="Strumento (es. Itera)"
                  className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                />
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Anti-failure rule + 7-day tracker */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-zinc-900">
              Regola anti fallimento + Tracker 7 giorni
            </h3>
            <p className="text-xs text-zinc-500">
              Metti alla prova la tua regola principale per 7 giorni consecutivi.
            </p>
          </div>
          <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
            {respectedDaysCount} / 7 giorni
          </span>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <input
            type="text"
            value={antiFailureRule.rule}
            onChange={(e) =>
              setAntiFailureRule((prev) => ({ ...prev, rule: e.target.value }))
            }
            placeholder="Es. Mai compiti importanti dopo le 20:00"
            className="sm:col-span-2 rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
          />
          <input
            type="date"
            aria-label="Data inizio regola anti fallimento"
            value={antiFailureRule.start_date ?? ""}
            onChange={(e) =>
              setAntiFailureRule((prev) => ({
                ...prev,
                start_date: e.target.value,
              }))
            }
            className="rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-700"
          />
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-7">
          {antiFailureRule.days.map((d) => (
            <div
              key={d.day}
              className={`rounded-lg border p-2 text-center space-y-1.5 ${
                d.respected === true
                  ? "border-emerald-300 bg-emerald-50/70"
                  : d.respected === false
                  ? "border-rose-300 bg-rose-50/70"
                  : "border-zinc-200 bg-zinc-50/50"
              }`}
            >
              <div className="text-[11px] font-semibold text-zinc-700">
                Giorno {d.day}
              </div>
              <div className="flex justify-center gap-1">
                <button
                  type="button"
                  onClick={() =>
                    setAntiFailureRule((prev) => ({
                      ...prev,
                      days: prev.days.map((item) =>
                        item.day === d.day
                          ? {
                              ...item,
                              respected:
                                item.respected === true ? null : true,
                            }
                          : item
                      ),
                    }))
                  }
                  className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                    d.respected === true
                      ? "bg-emerald-600 text-white"
                      : "bg-white text-zinc-600 ring-1 ring-zinc-200"
                  }`}
                >
                  Sì
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setAntiFailureRule((prev) => ({
                      ...prev,
                      days: prev.days.map((item) =>
                        item.day === d.day
                          ? {
                              ...item,
                              respected:
                                item.respected === false ? null : false,
                            }
                          : item
                      ),
                    }))
                  }
                  className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                    d.respected === false
                      ? "bg-rose-600 text-white"
                      : "bg-white text-zinc-600 ring-1 ring-zinc-200"
                  }`}
                >
                  No
                </button>
              </div>
              <input
                type="text"
                value={d.note ?? ""}
                onChange={(e) =>
                  setAntiFailureRule((prev) => ({
                    ...prev,
                    days: prev.days.map((item) =>
                      item.day === d.day
                        ? { ...item, note: e.target.value }
                        : item
                    ),
                  }))
                }
                placeholder="Nota..."
                className="w-full rounded border border-zinc-200 bg-white px-1.5 py-0.5 text-[10px] text-zinc-700"
              />
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
