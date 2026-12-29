"use client";

import React from "react";
import {
  CheckCircle2,
  Circle,
  Copy,
  Printer,
  Star,
  Wand2,
} from "lucide-react";
import { useAnnualPlanOnePager } from "@/lib/hooks";
import { useAiChat, useToast } from "../Providers";

export function OnePagerTab({ year }: { year: number }) {
  const { data: onePager, isLoading, isError } = useAnnualPlanOnePager(year);
  const { showToast } = useToast();
  const { openCoachingChat } = useAiChat();

  const handleCopy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`${label} copiato negli appunti`, "success");
    } catch {
      showToast("Impossibile copiare negli appunti", "error");
    }
  };

  if (isLoading) {
    return <div className="h-48 animate-pulse rounded-xl bg-zinc-200/60" />;
  }

  if (isError || !onePager) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        Impossibile generare il riepilogo su una pagina.
      </div>
    );
  }

  const ifPlanFailsEntries = Object.entries(onePager.if_plan_fails ?? {});

  return (
    <div className="space-y-6">
      {/* Header Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-200 bg-white px-4 py-3 print:hidden">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">
            Il mio anno {onePager.year} su una pagina
          </h2>
          <p className="text-xs text-zinc-500">
            Riepilogo rapido leggibile in 2 minuti per restare allineato.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              openCoachingChat({
                mode: "step6_one_pager",
                year: onePager.year,
                title: "Passo 6: Anno su una pagina",
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50/50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100/60"
          >
            <Wand2 className="h-3.5 w-3.5" />
            Coach AI (Passo 6)
          </button>
          <button
            type="button"
            onClick={() => void handleCopy(onePager.markdown, "Markdown")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
          >
            <Copy className="h-3.5 w-3.5" />
            Copia Markdown
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800"
          >
            <Printer className="h-3.5 w-3.5" />
            Stampa / PDF
          </button>
        </div>
      </div>

      {/* 1. Compass & Opening */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2">
        <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
          Bussola {onePager.year}
        </div>
        <h3 className="text-lg font-bold text-zinc-900">
          {onePager.year_title || `Piano Annuale ${onePager.year}`}
        </h3>
        {onePager.mission && (
          <p className="text-sm text-zinc-700">
            <span className="font-semibold">Mission: </span>
            {onePager.mission}
          </p>
        )}
        {onePager.vision_3_5y && (
          <p className="text-xs text-zinc-500">
            <span className="font-semibold">Vision 3–5 anni: </span>
            {onePager.vision_3_5y}
          </p>
        )}
      </section>

      {/* 2. Quarters */}
      <section className="grid gap-3 sm:grid-cols-4">
        {onePager.quarters.map((q) => (
          <div
            key={q.id}
            className={`rounded-xl border p-3.5 ${
              q.quarter_number === onePager.active_quarter_number
                ? "border-indigo-300 bg-indigo-50/40"
                : "border-zinc-200 bg-white"
            }`}
          >
            <div className="flex items-center justify-between text-xs font-bold text-zinc-900">
              <span>Q{q.quarter_number}</span>
              {q.review_date && (
                <span className="text-[10px] font-normal text-zinc-500">
                  Rev: {q.review_date}
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-zinc-700">
              {q.theme || "Nessun tema"}
            </p>
          </div>
        ))}
      </section>

      {/* 3. Goals & Domino */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <h3 className="text-sm font-semibold text-zinc-900">
          Obiettivi dell&apos;anno ({onePager.goals.length}/10)
        </h3>
        <div className="grid gap-2 md:grid-cols-2">
          {onePager.goals.map((g, idx) => (
            <div
              key={g.id}
              className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs ${
                g.is_domino
                  ? "border-amber-300 bg-amber-50/60"
                  : "border-zinc-200/80 bg-zinc-50/40"
              }`}
            >
              <div className="flex items-center gap-2">
                <span className="font-semibold text-zinc-400">#{idx + 1}</span>
                {g.is_domino && (
                  <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-500" />
                )}
                <span className="font-medium text-zinc-900">{g.title}</span>
              </div>
              {g.quarter_number && (
                <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-zinc-600 ring-1 ring-zinc-200">
                  Q{g.quarter_number}
                </span>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* 4. Active Quarter SMART Actions */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2.5">
        <h3 className="text-sm font-semibold text-zinc-900">
          Azioni del trimestre attivo (Q{onePager.active_quarter_number})
        </h3>
        {onePager.active_quarter_actions.length === 0 ? (
          <p className="text-xs text-zinc-400">
            Nessuna azione SMART nel trimestre attivo.
          </p>
        ) : (
          <div className="space-y-1.5">
            {onePager.active_quarter_actions.map((item) => (
              <div
                key={item.action.id}
                className="flex items-center justify-between rounded-lg border border-zinc-100 bg-zinc-50/50 px-3 py-1.5 text-xs"
              >
                <div className="flex items-center gap-2">
                  {item.action.completed ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  ) : (
                    <Circle className="h-3.5 w-3.5 text-zinc-400" />
                  )}
                  <span
                    className={
                      item.action.completed
                        ? "text-zinc-400 line-through"
                        : "text-zinc-800"
                    }
                  >
                    {item.action.text}
                  </span>
                </div>
                <span className="text-[11px] text-zinc-400">
                  {item.goal_title}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* 5. Lessons, Principles, Non-negotiables, Obstacles */}
      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2">
          <h3 className="text-sm font-semibold text-zinc-900">
            Principi & Regole non negoziabili
          </h3>
          {onePager.principles_list.length > 0 && (
            <ul className="list-disc pl-4 text-xs text-zinc-700 space-y-1">
              {onePager.principles_list.map((p, i) => (
                <li key={i}>{p}</li>
              ))}
            </ul>
          )}
          {onePager.non_negotiables.length > 0 && (
            <ul className="list-disc pl-4 text-xs text-emerald-800 space-y-1 pt-1">
              {onePager.non_negotiables.map((n) => (
                <li key={n.id}>{n.rule}</li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2">
          <h3 className="text-sm font-semibold text-zinc-900">
            Lezioni chiave & Regola anti fallimento
          </h3>
          {onePager.top_lessons.length > 0 && (
            <ul className="list-disc pl-4 text-xs text-zinc-700 space-y-1">
              {onePager.top_lessons.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          )}
          {onePager.anti_failure_rule && (
            <div className="rounded-lg border border-amber-200 bg-amber-50/50 p-2.5 text-xs text-amber-900">
              <span className="font-semibold">Regola anti fallimento: </span>
              {onePager.anti_failure_rule.rule}
            </div>
          )}
        </section>
      </div>

      {/* 6. If Plan Fails */}
      {ifPlanFailsEntries.length > 0 && (
        <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2">
          <h3 className="text-sm font-semibold text-zinc-900">
            Se il piano salta
          </h3>
          <div className="grid gap-2 sm:grid-cols-2 text-xs text-zinc-700">
            {ifPlanFailsEntries.map(([k, v]) => (
              <div key={k} className="rounded-lg bg-zinc-50 p-2.5">
                <span className="font-semibold capitalize">{k}: </span>
                <span>{String(v)}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 7. Readiness Checklist */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <h3 className="text-sm font-semibold text-zinc-900">
          Checklist &quot;Prima di partire&quot;
        </h3>
        <div className="grid gap-2 sm:grid-cols-2">
          {onePager.readiness_checklist.map((item) => (
            <div
              key={item.key}
              className="flex items-center justify-between rounded-lg border border-zinc-100 bg-zinc-50/60 px-3 py-2 text-xs"
            >
              <div className="flex items-center gap-2">
                {item.done ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <Circle className="h-4 w-4 text-zinc-300" />
                )}
                <span className="text-zinc-800">{item.label}</span>
              </div>
              <span
                className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                  item.done
                    ? "bg-emerald-100 text-emerald-800"
                    : "bg-amber-100 text-amber-800"
                }`}
              >
                {item.done ? "Fatto" : "Da fare"}
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* 8. Learnn AI Prompt Box */}
      <section className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-5 space-y-2 print:hidden">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-indigo-950">
            Prompt Learnn AI
          </h3>
          <button
            type="button"
            onClick={() =>
              void handleCopy(onePager.learnn_ai_prompt, "Prompt Learnn AI")
            }
            className="inline-flex items-center gap-1 rounded-md bg-white px-2.5 py-1 text-xs font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50"
          >
            <Copy className="h-3 w-3" />
            Copia prompt
          </button>
        </div>
        <pre className="whitespace-pre-wrap rounded-lg border border-indigo-100 bg-white p-3 text-xs text-zinc-700">
          {onePager.learnn_ai_prompt}
        </pre>
      </section>
    </div>
  );
}
