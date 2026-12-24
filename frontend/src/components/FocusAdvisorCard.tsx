"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Sparkles,
  Wand2,
} from "lucide-react";
import { useCompleteTask, useFocusAdvisor } from "@/lib/hooks";
import type { EnergyLevel, FocusAdvisorOut } from "@/lib/types";
import { useToast } from "./Providers";

const TIME_OPTIONS = [15, 30, 60, 90];
const ENERGY_OPTIONS: Array<{ value: EnergyLevel; label: string }> = [
  { value: "low", label: "Bassa" },
  { value: "medium", label: "Media" },
  { value: "high", label: "Alta" },
];

export function FocusAdvisorCard() {
  const [expanded, setExpanded] = useState(true);
  const [availableMinutes, setAvailableMinutes] = useState<number | null>(null);
  const [energy, setEnergy] = useState<EnergyLevel | null>(null);
  const [note, setNote] = useState("");
  const [result, setResult] = useState<FocusAdvisorOut | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const advisor = useFocusAdvisor();
  const completeTask = useCompleteTask();
  const { showToast } = useToast();

  const handleAsk = async () => {
    setErrorMsg(null);
    try {
      const res = await advisor.mutateAsync({
        available_minutes: availableMinutes,
        energy_level: energy,
        focus_note: note.trim() || null,
      });
      setResult(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Errore nella generazione dei consigli AI"
      );
    }
  };

  const handleCompleteRecommended = async (taskId: string) => {
    try {
      await completeTask.mutateAsync(taskId);
      showToast("Attività completata!", "success");
    } catch {
      showToast("Impossibile completare l'attività", "error");
    }
  };

  return (
    <section className="rounded-xl border border-indigo-200/80 bg-gradient-to-br from-indigo-50/60 via-white to-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Wand2 className="h-4 w-4 text-indigo-600" />
          <h2 className="text-sm font-semibold text-zinc-900">
            Cosa faccio adesso?
          </h2>
          <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
            AI Focus Advisor
          </span>
        </div>
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          aria-label={expanded ? "Comprimi Focus Advisor" : "Espandi Focus Advisor"}
          className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600"
        >
          {expanded ? (
            <ChevronUp className="h-4 w-4" />
          ) : (
            <ChevronDown className="h-4 w-4" />
          )}
        </button>
      </div>

      {expanded && (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-zinc-500">Tempo:</span>
            {TIME_OPTIONS.map((m) => (
              <button
                key={m}
                type="button"
                onClick={() =>
                  setAvailableMinutes((prev) => (prev === m ? null : m))
                }
                className={`rounded-md border px-2 py-1 font-medium transition-colors ${
                  availableMinutes === m
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                {m}m
              </button>
            ))}

            <span className="ml-1 text-zinc-500">Energia:</span>
            {ENERGY_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() =>
                  setEnergy((prev) => (prev === opt.value ? null : opt.value))
                }
                className={`rounded-md border px-2 py-1 font-medium transition-colors ${
                  energy === opt.value
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Nota opzionale (es. prima della riunione delle 15...)"
              className="flex-1 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-indigo-400 focus:outline-none"
            />
            <button
              type="button"
              onClick={handleAsk}
              disabled={advisor.isPending}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {advisor.isPending ? "Analizzo..." : "Chiedi all'AI"}
            </button>
          </div>

          {errorMsg && (
            <div className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
              <span className="flex items-center gap-1.5">
                <AlertCircle className="h-3.5 w-3.5 shrink-0 text-red-600" />
                {errorMsg}
              </span>
              <Link
                href="/settings"
                className="font-semibold underline hover:text-red-950"
              >
                Impostazioni
              </Link>
            </div>
          )}

          {result && (
            <div className="space-y-2.5 border-t border-indigo-100 pt-3">
              <p className="text-xs leading-relaxed text-zinc-700">
                {result.summary}
              </p>

              {result.recommendations.length > 0 && (
                <div className="space-y-2">
                  {result.recommendations.map((rec, idx) => (
                    <div
                      key={idx}
                      className="flex items-start justify-between gap-3 rounded-lg border border-zinc-200 bg-white px-3 py-2"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-[10px] font-bold text-indigo-700">
                            {idx + 1}
                          </span>
                          <span className="text-xs font-semibold text-zinc-900">
                            {rec.title}
                          </span>
                          {rec.suggested_minutes && (
                            <span className="inline-flex items-center gap-0.5 rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                              <Clock className="h-2.5 w-2.5" />~
                              {rec.suggested_minutes}m
                            </span>
                          )}
                        </div>
                        <p className="mt-0.5 pl-6 text-[11px] text-zinc-500">
                          {rec.reason}
                        </p>
                      </div>

                      {rec.task_id && (
                        <button
                          type="button"
                          onClick={() => handleCompleteRecommended(rec.task_id!)}
                          title="Completa attività"
                          aria-label={`Completa ${rec.title}`}
                          className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-zinc-300 text-zinc-500 hover:border-emerald-500 hover:bg-emerald-50 hover:text-emerald-600"
                        >
                          <Check className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
