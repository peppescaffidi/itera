"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown, ChevronRight, X } from "lucide-react";
import {
  GOAL_STATUS_META,
  GOAL_STATUS_ORDER,
  resolveGoalWikilinkHref,
} from "@/lib/goalUtils";
import { useCreateGoal, useUpdateGoal, useWikiTree } from "@/lib/hooks";
import type {
  AreaWithProjects,
  GoalOut,
  GoalStatus,
  GoalType,
  QuarterOut,
} from "@/lib/types";
import { CompactMarkdownEditor } from "./markdown/CompactMarkdownEditor";
import { useToast } from "./Providers";

interface GoalModalProps {
  isOpen: boolean;
  onClose: () => void;
  year: number;
  areas: AreaWithProjects[];
  quarters: QuarterOut[];
  editingGoal?: GoalOut | null;
}

export function GoalModal({
  isOpen,
  onClose,
  year,
  areas,
  quarters,
  editingGoal = null,
}: GoalModalProps) {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [expectedOutcome, setExpectedOutcome] = useState("");
  const [outcomeNotes, setOutcomeNotes] = useState("");
  const [showOutcomeNotes, setShowOutcomeNotes] = useState(false);
  const [goalType, setGoalType] = useState<GoalType>("milestone");
  const [status, setStatus] = useState<GoalStatus>("active");
  const [areaId, setAreaId] = useState("");
  const [quarterId, setQuarterId] = useState("");
  const [currentValue, setCurrentValue] = useState("0");
  const [targetValue, setTargetValue] = useState("");
  const [unit, setUnit] = useState("");
  const [deadline, setDeadline] = useState("");
  const [isDomino, setIsDomino] = useState(false);

  const createGoal = useCreateGoal();
  const updateGoal = useUpdateGoal();
  const { data: wikiTree } = useWikiTree();
  const { showToast } = useToast();

  const wikiNotes = wikiTree?.notes ?? [];

  useEffect(() => {
    if (!isOpen) return;
    if (editingGoal) {
      setTitle(editingGoal.title);
      setDescription(editingGoal.description ?? "");
      setExpectedOutcome(editingGoal.expected_outcome ?? "");
      const notesVal = editingGoal.outcome_notes ?? "";
      setOutcomeNotes(notesVal);
      setShowOutcomeNotes(
        Boolean(notesVal.trim()) ||
          editingGoal.status === "completed" ||
          editingGoal.status === "partial" ||
          editingGoal.status === "failed"
      );
      setGoalType(editingGoal.goal_type);
      setStatus(editingGoal.status);
      setAreaId(editingGoal.area_id ?? "");
      setQuarterId(editingGoal.quarter_id ?? "");
      setCurrentValue(String(editingGoal.current_value ?? 0));
      setTargetValue(
        editingGoal.target_value !== null ? String(editingGoal.target_value) : ""
      );
      setUnit(editingGoal.unit ?? "");
      setDeadline(editingGoal.deadline ?? "");
      setIsDomino(Boolean(editingGoal.is_domino));
    } else {
      setTitle("");
      setDescription("");
      setExpectedOutcome("");
      setOutcomeNotes("");
      setShowOutcomeNotes(false);
      setGoalType("milestone");
      setStatus("active");
      setAreaId("");
      setQuarterId("");
      setCurrentValue("0");
      setTargetValue("");
      setUnit("");
      setDeadline("");
      setIsDomino(false);
    }
  }, [isOpen, editingGoal]);

  useEffect(() => {
    if (
      status === "completed" ||
      status === "partial" ||
      status === "failed"
    ) {
      setShowOutcomeNotes(true);
    }
  }, [status]);

  if (!isOpen) return null;

  const handleOpenWikilink = (target: string) => {
    router.push(resolveGoalWikilinkHref(target, wikiNotes));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;

    const parsedCurrent =
      currentValue.trim() === "" ? 0 : Math.max(0, Number(currentValue));
    const parsedTarget =
      targetValue.trim() === "" ? null : Number(targetValue);
    const safeTarget =
      parsedTarget !== null && Number.isFinite(parsedTarget) && parsedTarget >= 0
        ? parsedTarget
        : null;

    const payload = {
      title: title.trim(),
      description: description.trim() || null,
      expected_outcome: expectedOutcome.trim() || null,
      outcome_notes: outcomeNotes.trim() || null,
      goal_type: goalType,
      status,
      area_id: areaId || null,
      quarter_id: quarterId || null,
      current_value: Number.isFinite(parsedCurrent) ? parsedCurrent : 0,
      target_value: safeTarget,
      unit: unit.trim() || null,
      deadline: deadline || null,
      is_domino: isDomino,
    };

    try {
      if (editingGoal) {
        await updateGoal.mutateAsync({
          id: editingGoal.id,
          data: payload,
        });
        showToast("Obiettivo aggiornato", "success");
      } else {
        await createGoal.mutateAsync({
          year,
          ...payload,
        });
        showToast("Obiettivo creato", "success");
      }
      onClose();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore nel salvataggio",
        "error"
      );
    }
  };

  const isPending = createGoal.isPending || updateGoal.isPending;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-label={editingGoal ? "Modifica obiettivo" : "Nuovo obiettivo"}
        onClick={(e) => e.stopPropagation()}
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-zinc-200 bg-white p-5 shadow-2xl"
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-zinc-900">
            {editingGoal ? "Modifica obiettivo" : `Nuovo obiettivo ${year}`}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi modale"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="goal-title"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Titolo obiettivo
            </label>
            <input
              id="goal-title"
              type="text"
              required
              autoFocus
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="es. Lanciare Itera v1"
              className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="goal-desc"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Descrizione / Perché conta
            </label>
            <CompactMarkdownEditor
              id="goal-desc"
              value={description}
              onChange={setDescription}
              placeholder="Descrivi il perché e il contesto in Markdown..."
              minHeight={90}
              maxHeight={200}
              notes={wikiNotes}
              onOpenWikilink={handleOpenWikilink}
              ariaLabel="Descrizione / Perché conta"
            />
          </div>

          <div>
            <label
              htmlFor="goal-expected-outcome"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Risultato atteso
            </label>
            <CompactMarkdownEditor
              id="goal-expected-outcome"
              value={expectedOutcome}
              onChange={setExpectedOutcome}
              placeholder="Cosa significa aver raggiunto questo obiettivo..."
              minHeight={75}
              maxHeight={180}
              notes={wikiNotes}
              onOpenWikilink={handleOpenWikilink}
              ariaLabel="Risultato atteso"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="goal-type"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Tipologia
              </label>
              <select
                id="goal-type"
                value={goalType}
                onChange={(e) => setGoalType(e.target.value as GoalType)}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                <option value="milestone">Traguardo (Milestone)</option>
                <option value="habit">Abitudine (Habit)</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="goal-status"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Stato
              </label>
              <select
                id="goal-status"
                value={status}
                onChange={(e) => setStatus(e.target.value as GoalStatus)}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                {GOAL_STATUS_ORDER.map((s) => (
                  <option key={s} value={s}>
                    {GOAL_STATUS_META[s].label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="goal-area"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Area
              </label>
              <select
                id="goal-area"
                value={areaId}
                onChange={(e) => setAreaId(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                <option value="">Nessuna area</option>
                {areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="goal-quarter"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Trimestre
              </label>
              <select
                id="goal-quarter"
                value={quarterId}
                onChange={(e) => setQuarterId(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                <option value="">Tutto l&apos;anno</option>
                {quarters.map((q) => (
                  <option key={q.id} value={q.id}>
                    Q{q.quarter_number}
                    {q.theme ? ` · ${q.theme}` : ""}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-amber-200/80 bg-amber-50/40 px-3 py-2 text-xs text-zinc-800">
            <input
              type="checkbox"
              checked={isDomino}
              onChange={(e) => setIsDomino(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-amber-300 text-amber-600"
            />
            <span className="font-semibold text-amber-900">
              Tessera del domino
            </span>
            <span className="text-zinc-500">
              — L&apos;obiettivo #1 che rende più facili tutti gli altri
            </span>
          </label>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <label
                htmlFor="goal-current"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Valore attuale
              </label>
              <input
                id="goal-current"
                type="number"
                min="0"
                step="any"
                value={currentValue}
                onChange={(e) => setCurrentValue(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="goal-target"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Target (opz.)
              </label>
              <input
                id="goal-target"
                type="number"
                step="any"
                value={targetValue}
                onChange={(e) => setTargetValue(e.target.value)}
                placeholder="12"
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="goal-unit"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Unità
              </label>
              <input
                id="goal-unit"
                type="text"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                placeholder="libri, km..."
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="goal-deadline"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Scadenza
              </label>
              <input
                id="goal-deadline"
                type="date"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 px-2.5 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>
          </div>

          {/* Outcome notes (collapsible unless completed/partial/failed or non-empty) */}
          <div className="rounded-xl border border-zinc-200 bg-zinc-50/60 p-3">
            <button
              type="button"
              onClick={() => setShowOutcomeNotes((prev) => !prev)}
              className="flex w-full items-center justify-between text-xs font-medium text-zinc-700 hover:text-zinc-950"
            >
              <span>
                {showOutcomeNotes
                  ? "Risultato e considerazioni finali"
                  : "Aggiungi risultato e considerazioni finali"}
              </span>
              {showOutcomeNotes ? (
                <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5 text-zinc-500" />
              )}
            </button>

            {showOutcomeNotes && (
              <div className="mt-2">
                <CompactMarkdownEditor
                  id="goal-outcome-notes"
                  value={outcomeNotes}
                  onChange={setOutcomeNotes}
                  placeholder="Riflessioni, cosa ha funzionato, lezioni apprese..."
                  minHeight={85}
                  maxHeight={180}
                  notes={wikiNotes}
                  onOpenWikilink={handleOpenWikilink}
                  ariaLabel="Risultato e considerazioni finali"
                />
              </div>
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg px-3 py-2 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
            >
              Annulla
            </button>
            <button
              type="submit"
              disabled={!title.trim() || isPending}
              className="rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
            >
              {isPending
                ? "Salvo..."
                : editingGoal
                ? "Salva modifiche"
                : "Crea obiettivo"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
