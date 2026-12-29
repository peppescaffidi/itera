"use client";

import React, { useEffect, useState } from "react";
import {
  Compass,
  Flame,
  Plus,
  Save,
  ShieldCheck,
  Trash2,
  Wand2,
} from "lucide-react";
import { useAreas, useHabits, useUpdateAnnualPlan } from "@/lib/hooks";
import type {
  AnnualGuidelines,
  AnnualPlanOut,
  NonNegotiableItem,
} from "@/lib/types";
import { useAiChat, useToast } from "../Providers";

const GUIDELINE_SPHERES: { key: keyof AnnualGuidelines; label: string }[] = [
  { key: "work", label: "Lavoro" },
  { key: "emotional", label: "Sfera emotiva" },
  { key: "finances", label: "Soldi" },
  { key: "health", label: "Salute" },
];

export function DirectionTab({ plan }: { plan: AnnualPlanOut }) {
  const updatePlan = useUpdateAnnualPlan(plan.year);
  const { data: areas = [] } = useAreas();
  const { data: habits = [] } = useHabits({ status: "active" });
  const { showToast } = useToast();
  const { openCoachingChat } = useAiChat();

  const [yearTitle, setYearTitle] = useState(plan.year_title ?? "");
  const [mission, setMission] = useState(plan.mission ?? "");
  const [vision, setVision] = useState(plan.vision_3_5y ?? "");
  const [moneyNoObject, setMoneyNoObject] = useState(plan.money_no_object ?? "");
  const [principlesList, setPrinciplesList] = useState<string[]>(
    plan.principles_list && plan.principles_list.length > 0
      ? plan.principles_list
      : [""]
  );
  const [nonNegotiables, setNonNegotiables] = useState<NonNegotiableItem[]>(
    plan.non_negotiables ?? []
  );
  const [guidelines, setGuidelines] = useState<AnnualGuidelines>(
    plan.guidelines ?? {}
  );

  useEffect(() => {
    setYearTitle(plan.year_title ?? "");
    setMission(plan.mission ?? "");
    setVision(plan.vision_3_5y ?? "");
    setMoneyNoObject(plan.money_no_object ?? "");
    setPrinciplesList(
      plan.principles_list && plan.principles_list.length > 0
        ? plan.principles_list
        : [""]
    );
    setNonNegotiables(plan.non_negotiables ?? []);
    setGuidelines(plan.guidelines ?? {});
  }, [plan]);

  const handleSave = async () => {
    try {
      await updatePlan.mutateAsync({
        year_title: yearTitle.trim() || null,
        mission: mission.trim() || null,
        vision_3_5y: vision.trim() || null,
        money_no_object: moneyNoObject.trim() || null,
        principles_list: principlesList.map((p) => p.trim()).filter(Boolean),
        non_negotiables: nonNegotiables
          .filter((n) => n.rule.trim().length > 0)
          .map((n) => ({
            id: n.id,
            rule: n.rule.trim(),
            area_id: n.area_id || null,
            reason: n.reason?.trim() || null,
            habit_id: n.habit_id || null,
          })),
        guidelines,
      });
      showToast("Direzione salvata", "success");
    } catch {
      showToast("Errore nel salvataggio della direzione", "error");
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-200/80 bg-indigo-50/40 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">
            Passo 3 · Direzione & Regole non negoziabili
          </h2>
          <p className="text-xs text-zinc-500">
            Definisci titolo dell&apos;anno, mission, principi, regole non negoziabili e linee guida.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              openCoachingChat({
                mode: "step3_direction",
                year: plan.year,
                title: "Passo 3: Direzione & Bussola",
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
          >
            <Wand2 className="h-3.5 w-3.5" />
            Coach AI — Direzione (Passo 3)
          </button>
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={updatePlan.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            Salva direzione
          </button>
        </div>
      </div>

      {/* Compass Core */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Compass className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-semibold text-zinc-900">
            Identità & Bussola {plan.year}
          </h3>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="dir-year-title"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Titolo dell&apos;anno
            </label>
            <input
              id="dir-year-title"
              type="text"
              value={yearTitle}
              onChange={(e) => setYearTitle(e.target.value)}
              placeholder="Es. L'anno della costruzione silenziosa"
              className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
            />
          </div>

          <div>
            <label
              htmlFor="dir-mission"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Mission statement
            </label>
            <input
              id="dir-mission"
              type="text"
              value={mission}
              onChange={(e) => setMission(e.target.value)}
              placeholder="La tua missione in una frase..."
              className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
            />
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="dir-vision"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Visione 3–5 anni
            </label>
            <textarea
              id="dir-vision"
              rows={3}
              value={vision}
              onChange={(e) => setVision(e.target.value)}
              placeholder="Dove vuoi essere tra 3–5 anni..."
              className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
            />
          </div>

          <div>
            <label
              htmlFor="dir-money"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Se il denaro non fosse un problema
            </label>
            <textarea
              id="dir-money"
              rows={3}
              value={moneyNoObject}
              onChange={(e) => setMoneyNoObject(e.target.value)}
              placeholder="Cosa faresti se il denaro non fosse un vincolo..."
              className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
            />
          </div>
        </div>
      </section>

      {/* Principles */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-zinc-900">
            I tuoi Principi (3–4)
          </h3>
          {principlesList.length < 4 && (
            <button
              type="button"
              onClick={() => setPrinciplesList((prev) => [...prev, ""])}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Aggiungi principio
            </button>
          )}
        </div>

        {plan.principles &&
          (!plan.principles_list || plan.principles_list.length === 0) && (
            <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-xs text-zinc-600">
              <span className="font-semibold">Principi esistenti: </span>
              {plan.principles}
            </div>
          )}

        <div className="space-y-2">
          {principlesList.map((p, idx) => (
            <div key={idx} className="flex items-center gap-2">
              <span className="text-xs font-semibold text-zinc-400">
                {idx + 1}.
              </span>
              <input
                type="text"
                value={p}
                onChange={(e) =>
                  setPrinciplesList((prev) =>
                    prev.map((item, i) => (i === idx ? e.target.value : item))
                  )
                }
                placeholder={`Principio #${idx + 1}`}
                className="flex-1 rounded-md border border-zinc-200 px-2.5 py-1.5 text-sm text-zinc-900"
              />
              {principlesList.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    setPrinciplesList((prev) =>
                      prev.filter((_, i) => i !== idx)
                    )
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

      {/* Non-Negotiables (3-5) */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            <h3 className="text-sm font-semibold text-zinc-900">
              Regole non negoziabili (3–5)
            </h3>
          </div>
          {nonNegotiables.length < 5 && (
            <button
              type="button"
              onClick={() =>
                setNonNegotiables((prev) => [
                  ...prev,
                  {
                    id: `nn-${Date.now()}`,
                    rule: "",
                    area_id: null,
                    reason: "",
                    habit_id: null,
                  },
                ])
              }
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Aggiungi regola
            </button>
          )}
        </div>

        <div className="space-y-3">
          {nonNegotiables.map((item, idx) => (
            <div
              key={item.id}
              className="rounded-lg border border-zinc-200/80 bg-zinc-50/50 p-3 space-y-2"
            >
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={item.rule}
                  onChange={(e) =>
                    setNonNegotiables((prev) =>
                      prev.map((n) =>
                        n.id === item.id ? { ...n, rule: e.target.value } : n
                      )
                    )
                  }
                  placeholder={`Regola non negoziabile #${idx + 1}`}
                  className="flex-1 rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-sm text-zinc-900"
                />
                <button
                  type="button"
                  onClick={() =>
                    setNonNegotiables((prev) =>
                      prev.filter((n) => n.id !== item.id)
                    )
                  }
                  className="rounded p-1 text-zinc-400 hover:text-red-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="grid gap-2 sm:grid-cols-3">
                <select
                  aria-label={`Area regola ${idx + 1}`}
                  value={item.area_id ?? ""}
                  onChange={(e) =>
                    setNonNegotiables((prev) =>
                      prev.map((n) =>
                        n.id === item.id
                          ? { ...n, area_id: e.target.value || null }
                          : n
                      )
                    )
                  }
                  className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                >
                  <option value="">Tutte le aree</option>
                  {areas.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>

                <input
                  type="text"
                  value={item.reason ?? ""}
                  onChange={(e) =>
                    setNonNegotiables((prev) =>
                      prev.map((n) =>
                        n.id === item.id ? { ...n, reason: e.target.value } : n
                      )
                    )
                  }
                  placeholder="Perché è non negoziabile"
                  className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                />

                <select
                  aria-label={`Collega abitudine regola ${idx + 1}`}
                  value={item.habit_id ?? ""}
                  onChange={(e) =>
                    setNonNegotiables((prev) =>
                      prev.map((n) =>
                        n.id === item.id
                          ? { ...n, habit_id: e.target.value || null }
                          : n
                      )
                    )
                  }
                  className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                >
                  <option value="">Collega ad Abitudine (opzionale)</option>
                  {habits.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.title}
                    </option>
                  ))}
                </select>
              </div>

              {item.habit_summary && (
                <div className="inline-flex items-center gap-2 rounded-md bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800">
                  <Flame className="h-3 w-3 text-orange-500" />
                  <span>{item.habit_summary.title}</span>
                  <span>· Streak: {item.habit_summary.current_streak}</span>
                  <span>
                    · Aderenza 30gg:{" "}
                    {Math.round(item.habit_summary.adherence_30d)}%
                  </span>
                  <span>· Oggi: {item.habit_summary.today_status}</span>
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Annual Guidelines (4 spheres) */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <h3 className="text-sm font-semibold text-zinc-900">
          Linee guida dell&apos;anno
        </h3>
        <div className="grid gap-4 sm:grid-cols-2">
          {GUIDELINE_SPHERES.map(({ key, label }) => (
            <div key={key} className="space-y-1">
              <label
                htmlFor={`guideline-${key}`}
                className="block text-xs font-semibold text-zinc-700"
              >
                {label}
              </label>
              <textarea
                id={`guideline-${key}`}
                rows={2}
                value={guidelines[key] ?? ""}
                onChange={(e) =>
                  setGuidelines((prev) => ({
                    ...prev,
                    [key]: e.target.value,
                  }))
                }
                placeholder={`Linea guida per ${label.toLowerCase()}...`}
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-xs text-zinc-900"
              />
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
