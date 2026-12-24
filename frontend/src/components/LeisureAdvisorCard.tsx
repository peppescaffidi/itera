"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  BookmarkPlus,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Play,
  Sparkles,
  Wand2,
} from "lucide-react";
import {
  useCreateLeisureItem,
  useLeisureAdvisor,
  useUpdateLeisureItem,
} from "@/lib/hooks";
import {
  LEISURE_CATEGORIES,
  LEISURE_CATEGORY_META,
  LEISURE_ENERGY_LABELS,
  LEISURE_ENERGY_OPTIONS,
} from "@/lib/leisure";
import type {
  EnergyLevel,
  LeisureAdvisorMode,
  LeisureAdvisorOut,
  LeisureCategory,
  LeisureRecommendationOut,
  LeisureRecommendationSource,
} from "@/lib/types";
import { useToast } from "./Providers";

const TIME_OPTIONS: Array<{ value: number; label: string }> = [
  { value: 20, label: "20m" },
  { value: 45, label: "45m" },
  { value: 90, label: "90m" },
  { value: 120, label: "120m (2h+)" },
];

const MODE_OPTIONS: Array<{ value: LeisureAdvisorMode; label: string }> = [
  { value: "mix", label: "Mix lista + novità" },
  { value: "backlog_only", label: "Solo dalla mia lista" },
  { value: "discover_only", label: "Nuove scoperte" },
];

const SOURCE_META: Record<
  LeisureRecommendationSource,
  { label: string; className: string }
> = {
  in_progress: {
    label: "In corso",
    className: "border-amber-200 bg-amber-50 text-amber-800",
  },
  paused: {
    label: "In pausa",
    className: "border-sky-200 bg-sky-50 text-sky-800",
  },
  backlog: {
    label: "Dalla tua lista",
    className: "border-indigo-200 bg-indigo-50 text-indigo-800",
  },
  discovery: {
    label: "Nuova proposta",
    className: "border-violet-200 bg-violet-50 text-violet-800",
  },
};

interface LeisureAdvisorCardProps {
  onOpenItem?: (itemId: string) => Promise<boolean> | boolean | void;
}

export function LeisureAdvisorCard({ onOpenItem }: LeisureAdvisorCardProps) {
  const [expanded, setExpanded] = useState(true);
  const [availableMinutes, setAvailableMinutes] = useState<number | null>(null);
  const [energy, setEnergy] = useState<EnergyLevel | null>(null);
  const [mode, setMode] = useState<LeisureAdvisorMode>("mix");
  const [selectedCategories, setSelectedCategories] = useState<
    LeisureCategory[]
  >([]);
  const [moodNote, setMoodNote] = useState("");
  const [result, setResult] = useState<LeisureAdvisorOut | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [savedDiscoveryMap, setSavedDiscoveryMap] = useState<
    Record<number, "to_consume" | "in_progress">
  >({});
  const [startedItemIds, setStartedItemIds] = useState<Record<string, boolean>>(
    {}
  );

  const advisor = useLeisureAdvisor();
  const createItem = useCreateLeisureItem();
  const updateItem = useUpdateLeisureItem();
  const { showToast } = useToast();

  const toggleCategory = (cat: LeisureCategory) => {
    setSelectedCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const handleAsk = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setErrorMsg(null);
    try {
      const res = await advisor.mutateAsync({
        available_minutes: availableMinutes,
        energy_level: energy,
        mode,
        categories: selectedCategories.length > 0 ? selectedCategories : null,
        mood_note: moodNote.trim() || null,
      });
      setSavedDiscoveryMap({});
      setStartedItemIds({});
      setResult(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Errore nella generazione dei consigli AI"
      );
    }
  };

  const handleStartExisting = async (rec: LeisureRecommendationOut) => {
    if (!rec.leisure_item_id) return;
    if (rec.source === "in_progress") {
      const opened = await onOpenItem?.(rec.leisure_item_id);
      if (opened !== false) {
        showToast(`Buona continuazione con "${rec.title}"!`, "info");
      }
      return;
    }
    try {
      await updateItem.mutateAsync({
        id: rec.leisure_item_id,
        data: { status: "in_progress" },
      });
      setStartedItemIds((prev) => ({
        ...prev,
        [rec.leisure_item_id!]: true,
      }));
      showToast(
        rec.source === "paused"
          ? `"${rec.title}" ripreso in In corso!`
          : `"${rec.title}" spostato in In corso!`,
        "success"
      );
    } catch {
      showToast("Impossibile aggiornare lo stato dell'elemento", "error");
    }
  };

  const handleSaveDiscovery = async (
    idx: number,
    rec: LeisureRecommendationOut,
    targetStatus: "to_consume" | "in_progress"
  ) => {
    try {
      await createItem.mutateAsync({
        title: rec.title,
        category: rec.category,
        status: targetStatus,
        creator: rec.creator,
        estimated_minutes: rec.suggested_minutes,
        energy_level: rec.energy_level,
        tags: rec.tags,
        notes: rec.reason || null,
      });
      setSavedDiscoveryMap((prev) => ({ ...prev, [idx]: targetStatus }));
      showToast(
        targetStatus === "in_progress"
          ? `"${rec.title}" salvato e avviato!`
          : `"${rec.title}" salvato nella lista!`,
        "success"
      );
    } catch {
      showToast("Impossibile salvare la proposta", "error");
    }
  };

  return (
    <section className="rounded-xl border border-violet-200/80 bg-gradient-to-br from-violet-50/70 via-indigo-50/30 to-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Wand2 className="h-4 w-4 text-violet-600" />
          <h2 className="text-sm font-semibold text-zinc-900">
            Cosa faccio stasera?
          </h2>
          <span className="rounded-full bg-violet-100 px-2 py-0.5 text-[10px] font-semibold text-violet-700">
            Evening AI Advisor
          </span>
        </div>
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          aria-label={
            expanded
              ? "Comprimi Evening AI Advisor"
              : "Espandi Evening AI Advisor"
          }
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
          {/* Time & Energy */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-zinc-500">Tempo:</span>
            {TIME_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                aria-pressed={availableMinutes === opt.value}
                onClick={() =>
                  setAvailableMinutes((prev) =>
                    prev === opt.value ? null : opt.value
                  )
                }
                className={`rounded-md border px-2 py-1 font-medium transition-colors ${
                  availableMinutes === opt.value
                    ? "border-violet-600 bg-violet-600 text-white"
                    : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                {opt.label}
              </button>
            ))}

            <span className="ml-1 text-zinc-500">Energia:</span>
            {LEISURE_ENERGY_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                aria-pressed={energy === opt.value}
                onClick={() =>
                  setEnergy((prev) => (prev === opt.value ? null : opt.value))
                }
                className={`rounded-md border px-2 py-1 font-medium transition-colors ${
                  energy === opt.value
                    ? "border-violet-600 bg-violet-600 text-white"
                    : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {/* Mode & Categories */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-zinc-500">Modalità:</span>
            {MODE_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                aria-pressed={mode === opt.value}
                onClick={() => setMode(opt.value)}
                className={`rounded-md border px-2 py-1 font-medium transition-colors ${
                  mode === opt.value
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="mr-0.5 text-zinc-500">Categorie:</span>
            {LEISURE_CATEGORIES.map((cat) => {
              const meta = LEISURE_CATEGORY_META[cat];
              const Icon = meta.icon;
              const active = selectedCategories.includes(cat);
              return (
                <button
                  key={cat}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleCategory(cat)}
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
                    active
                      ? "border-zinc-900 bg-zinc-900 text-white"
                      : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50"
                  }`}
                >
                  <Icon
                    className={`h-3 w-3 ${active ? "text-white" : meta.iconClass}`}
                  />
                  {meta.label}
                </button>
              );
            })}
          </div>

          {/* Mood Note + CTA */}
          <form onSubmit={handleAsk} className="flex gap-2">
            <input
              type="text"
              maxLength={500}
              value={moodNote}
              onChange={(e) => setMoodNote(e.target.value)}
              placeholder="Es. sono stanco, vorrei qualcosa di leggero..."
              aria-label="Nota umore o richiesta"
              className="flex-1 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-violet-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={advisor.isPending}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-violet-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-violet-700 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {advisor.isPending ? "Analizzo..." : "Chiedi all'AI"}
            </button>
          </form>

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
            <div className="space-y-2.5 border-t border-violet-100 pt-3">
              <p className="text-xs leading-relaxed text-zinc-700">
                {result.summary}
              </p>

              {result.recommendations.length > 0 && (
                <div className="space-y-2">
                  {result.recommendations.map((rec, idx) => {
                    const catMeta = LEISURE_CATEGORY_META[rec.category];
                    const CatIcon = catMeta.icon;
                    const sourceMeta = SOURCE_META[rec.source];
                    const savedState = savedDiscoveryMap[idx];
                    const alreadyStarted = rec.leisure_item_id
                      ? startedItemIds[rec.leisure_item_id]
                      : false;

                    return (
                      <div
                        key={`${rec.leisure_item_id ?? "disc"}-${idx}-${rec.title}`}
                        className="flex flex-col gap-2.5 rounded-lg border border-zinc-200 bg-white px-3.5 py-2.5 sm:flex-row sm:items-start sm:justify-between"
                      >
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold ${sourceMeta.className}`}
                            >
                              {sourceMeta.label}
                            </span>
                            <span
                              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${catMeta.badgeClass}`}
                            >
                              <CatIcon className="h-2.5 w-2.5" />
                              {catMeta.singularLabel}
                            </span>
                            {rec.suggested_minutes && (
                              <span className="inline-flex items-center gap-0.5 rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                                <Clock className="h-2.5 w-2.5" />~
                                {rec.suggested_minutes}m
                              </span>
                            )}
                            {rec.energy_level && (
                              <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                                {LEISURE_ENERGY_LABELS[rec.energy_level]}
                              </span>
                            )}
                          </div>

                          <div className="flex flex-wrap items-baseline gap-1.5">
                            <span className="text-xs font-semibold text-zinc-900">
                              {rec.title}
                            </span>
                            {rec.creator && (
                              <span className="text-[11px] text-zinc-500">
                                · {rec.creator}
                              </span>
                            )}
                          </div>

                          <p className="text-[11px] leading-relaxed text-zinc-600">
                            {rec.reason}
                          </p>

                          {rec.tags.length > 0 && (
                            <div className="flex flex-wrap gap-1 pt-0.5">
                              {rec.tags.map((tag) => (
                                <span
                                  key={tag}
                                  className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600"
                                >
                                  #{tag}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>

                        <div className="flex shrink-0 flex-wrap items-center gap-1.5 sm:flex-col sm:items-end">
                          {rec.leisure_item_id ? (
                            rec.source === "in_progress" ? (
                              <button
                                type="button"
                                onClick={() => handleStartExisting(rec)}
                                className="inline-flex items-center gap-1 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800 hover:bg-amber-100"
                              >
                                <Play className="h-3 w-3" />
                                Continua
                              </button>
                            ) : alreadyStarted ? (
                              <span className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-700">
                                <Check className="h-3 w-3" />
                                {rec.source === "paused" ? "Ripreso" : "Iniziato"}
                              </span>
                            ) : (
                              <button
                                type="button"
                                disabled={updateItem.isPending}
                                onClick={() => handleStartExisting(rec)}
                                className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
                              >
                                <Play className="h-3 w-3" />
                                {rec.source === "paused" ? "Riprendi" : "Inizia ora"}
                              </button>
                            )
                          ) : savedState ? (
                            <span className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-700">
                              <Check className="h-3 w-3" />
                              {savedState === "in_progress"
                                ? "Salvato e iniziato"
                                : "Salvato in lista"}
                            </span>
                          ) : (
                            <>
                              <button
                                type="button"
                                disabled={createItem.isPending}
                                onClick={() =>
                                  handleSaveDiscovery(idx, rec, "to_consume")
                                }
                                className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-40"
                              >
                                <BookmarkPlus className="h-3 w-3" />
                                Salva in lista
                              </button>
                              <button
                                type="button"
                                disabled={createItem.isPending}
                                onClick={() =>
                                  handleSaveDiscovery(idx, rec, "in_progress")
                                }
                                className="inline-flex items-center gap-1 rounded-lg bg-violet-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-violet-700 disabled:opacity-40"
                              >
                                <Play className="h-3 w-3" />
                                Salva e inizia
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
