"use client";

import React, { useState } from "react";
import { CheckCircle2, Minus, Plus } from "lucide-react";
import { getProgressDeltaSteps, parseProgressInput } from "@/lib/goalUtils";
import { useUpdateGoal } from "@/lib/hooks";
import type { GoalOut } from "@/lib/types";
import { useToast } from "./Providers";

interface GoalProgressControlProps {
  goal: GoalOut;
  className?: string;
}

export function GoalProgressControl({
  goal,
  className = "",
}: GoalProgressControlProps) {
  const [editing, setEditing] = useState(false);
  const [inputValue, setInputValue] = useState(String(goal.current_value));
  const updateGoal = useUpdateGoal();
  const { showToast } = useToast();

  if (goal.target_value === null || goal.target_value <= 0) {
    return null;
  }

  const targetValue = goal.target_value;
  const steps = getProgressDeltaSteps(targetValue);
  const smallStep = steps[0] ?? 1;
  const pct = Math.min(100, Math.round((goal.current_value / targetValue) * 100));
  const reachedTarget = goal.current_value >= targetValue && goal.status === "active";

  const commitProgress = async (nextVal: number) => {
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { current_value: nextVal },
      });
      setEditing(false);
    } catch {
      showToast("Errore nell'aggiornamento progresso", "error");
    }
  };

  const handleStep = async (delta: number) => {
    const nextVal = Math.max(
      0,
      Math.round((goal.current_value + delta) * 1000) / 1000
    );
    await commitProgress(nextVal);
  };

  const handleSaveInline = async () => {
    const parsed = parseProgressInput(inputValue, goal.current_value);
    if (parsed === null) {
      showToast("Inserisci un numero valido (es. 2500 o +500)", "error");
      return;
    }
    await commitProgress(parsed);
  };

  const handleMarkCompleted = async () => {
    try {
      await updateGoal.mutateAsync({
        id: goal.id,
        data: { status: "completed" },
      });
      showToast("Obiettivo segnato come completato", "success");
    } catch {
      showToast("Errore nell'aggiornamento stato", "error");
    }
  };

  const unitSuffix = goal.unit ? ` ${goal.unit}` : "";

  return (
    <div
      className={`space-y-1.5 ${className}`}
      onClick={(e) => e.stopPropagation()}
    >
      <div className="flex items-center justify-between gap-2 text-xs">
        <button
          type="button"
          onClick={() => {
            setInputValue(String(goal.current_value));
            setEditing((prev) => !prev);
          }}
          title="Clicca per aggiornare il progresso"
          className="rounded px-1 py-0.5 text-left font-medium text-zinc-600 transition-colors hover:bg-zinc-100 hover:text-zinc-900"
        >
          Progresso: {goal.current_value} / {targetValue}
          {unitSuffix} ({pct}%)
        </button>

        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={() => handleStep(-smallStep)}
            disabled={updateGoal.isPending}
            aria-label="Diminuisci progresso"
            title={`-${smallStep}`}
            className="rounded border border-zinc-200 p-0.5 text-zinc-600 hover:bg-zinc-100 disabled:opacity-40"
          >
            <Minus className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={() => handleStep(smallStep)}
            disabled={updateGoal.isPending}
            aria-label="Aumenta progresso"
            title={`+${smallStep}`}
            className="rounded border border-zinc-200 p-0.5 text-zinc-600 hover:bg-zinc-100 disabled:opacity-40"
          >
            <Plus className="h-3 w-3" />
          </button>
        </div>
      </div>

      <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
        <div
          className={`h-full rounded-full transition-all ${
            pct >= 100 ? "bg-emerald-600" : "bg-zinc-900"
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>

      {editing && (
        <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-2 space-y-2">
          <div className="flex items-center gap-1.5">
            <input
              type="text"
              aria-label="Aggiorna progresso"
              autoFocus
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void handleSaveInline();
                } else if (e.key === "Escape") {
                  e.preventDefault();
                  setEditing(false);
                }
              }}
              placeholder="Es. 2500 o +500 / -100"
              className="min-w-0 flex-1 rounded-md border border-zinc-300 bg-white px-2 py-1 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-500 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => void handleSaveInline()}
              disabled={updateGoal.isPending}
              className="rounded-md bg-zinc-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
            >
              Salva
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded-md px-2 py-1 text-xs font-medium text-zinc-600 hover:bg-zinc-200/70"
            >
              Annulla
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1">
            {[...steps]
              .reverse()
              .map((s) => (
                <button
                  key={`neg-${s}`}
                  type="button"
                  onClick={() => void handleStep(-s)}
                  disabled={updateGoal.isPending}
                  className="rounded border border-zinc-200 bg-white px-2 py-0.5 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-40"
                >
                  -{s}
                </button>
              ))}
            {steps.map((s) => (
              <button
                key={`pos-${s}`}
                type="button"
                onClick={() => void handleStep(s)}
                disabled={updateGoal.isPending}
                className="rounded border border-zinc-200 bg-white px-2 py-0.5 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-40"
              >
                +{s}
              </button>
            ))}
          </div>
        </div>
      )}

      {reachedTarget && (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50/70 px-2.5 py-1.5 text-xs text-emerald-800">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            Target raggiunto!
          </span>
          <button
            type="button"
            onClick={() => void handleMarkCompleted()}
            disabled={updateGoal.isPending}
            className="rounded-md bg-emerald-600 px-2 py-0.5 text-[11px] font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            Segna come Completato
          </button>
        </div>
      )}
    </div>
  );
}
