"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  CheckCircle2,
  ExternalLink,
  Plus,
  Star,
  Trash2,
  X,
} from "lucide-react";
import {
  useAreas,
  useDeleteLeisureItem,
  useGoals,
  usePromoteLeisureToTask,
  useUpdateLeisureItem,
} from "@/lib/hooks";
import {
  isSafeHttpUrl,
  LEISURE_CATEGORIES,
  LEISURE_CATEGORY_META,
  LEISURE_ENERGY_OPTIONS,
  LEISURE_SOURCE_BADGE_CLASSES,
  LEISURE_SOURCE_LABELS,
  LEISURE_STATUS_LABELS,
  normalizeTag,
} from "@/lib/leisure";
import type {
  AreaWithProjects,
  EnergyLevel,
  GoalOut,
  LeisureCategory,
  LeisureItemOut,
  LeisureStatus,
} from "@/lib/types";
import { useToast } from "./Providers";

interface LeisureDetailDrawerProps {
  item: LeisureItemOut | null;
  onClose: () => void;
  onItemUpdated?: (item: LeisureItemOut) => void;
}

const EMPTY_AREAS: AreaWithProjects[] = [];
const EMPTY_GOALS: GoalOut[] = [];
const STATUS_ORDER: LeisureStatus[] = [
  "to_consume",
  "in_progress",
  "paused",
  "completed",
  "dropped",
];

export function LeisureDetailDrawer({
  item,
  onClose,
  onItemUpdated,
}: LeisureDetailDrawerProps) {
  const { data: areas = EMPTY_AREAS } = useAreas();
  const { data: goals = EMPTY_GOALS } = useGoals();
  const updateItem = useUpdateLeisureItem();
  const deleteItem = useDeleteLeisureItem();
  const promoteToTask = usePromoteLeisureToTask();
  const { showToast } = useToast();

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<LeisureCategory>("book");
  const [status, setStatus] = useState<LeisureStatus>("to_consume");
  const [progressNote, setProgressNote] = useState("");
  const [rating, setRating] = useState<number | null>(null);
  const [notes, setNotes] = useState("");
  const [energyLevel, setEnergyLevel] = useState<EnergyLevel | "">("");
  const [estimatedMinutes, setEstimatedMinutes] = useState("");
  const [creator, setCreator] = useState("");
  const [showTitle, setShowTitle] = useState("");
  const [url, setUrl] = useState("");
  const [tags, setTags] = useState<string[]>([]);
  const [newTagInput, setNewTagInput] = useState("");
  const [areaId, setAreaId] = useState("");
  const [goalId, setGoalId] = useState("");
  const [linkedTaskId, setLinkedTaskId] = useState<string | null>(null);
  const [linkedTaskTitle, setLinkedTaskTitle] = useState<string | null>(null);
  const loadedItemIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (!item) {
      loadedItemIdRef.current = null;
      return;
    }
    setLinkedTaskId(item.linked_task_id);
    setLinkedTaskTitle(item.linked_task_title);

    if (loadedItemIdRef.current === item.id) {
      return;
    }
    loadedItemIdRef.current = item.id;

    setTitle(item.title);
    setCategory(item.category);
    setStatus(item.status);
    setProgressNote(item.progress_note ?? "");
    setRating(item.rating ?? null);
    setNotes(item.notes ?? "");
    setEnergyLevel(item.energy_level ?? "");
    setEstimatedMinutes(
      item.estimated_minutes !== null ? String(item.estimated_minutes) : ""
    );
    setCreator(item.creator ?? "");
    setShowTitle(item.show_title ?? "");
    setUrl(item.url ?? "");
    setTags(item.tags ?? []);
    setNewTagInput("");
    setAreaId(item.area_id ?? "");
    setGoalId(item.goal_id ?? "");
  }, [item]);

  useEffect(() => {
    if (!item) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [item, onClose]);

  if (!item) return null;

  const handleAddTag = () => {
    const cleaned = normalizeTag(newTagInput);
    if (!cleaned) return;
    if (!tags.some((t) => normalizeTag(t) === cleaned)) {
      setTags((prev) => [...prev, cleaned]);
    }
    setNewTagInput("");
  };

  const handleRemoveTag = (tagToRemove: string) => {
    setTags((prev) => prev.filter((t) => t !== tagToRemove));
  };

  const handlePromote = async () => {
    try {
      const trimmedTitle = title.trim();
      const promoteData =
        trimmedTitle && trimmedTitle !== item.title
          ? { title: trimmedTitle }
          : undefined;
      const res = await promoteToTask.mutateAsync({
        id: item.id,
        data: promoteData,
      });
      setLinkedTaskId(res.item.linked_task_id ?? res.task.id);
      setLinkedTaskTitle(res.item.linked_task_title ?? res.task.title);
      onItemUpdated?.(res.item);
      showToast("Promosso a Task GTD!", "success");
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Impossibile promuovere l'elemento a Task GTD",
        "error"
      );
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;

    try {
      const updated = await updateItem.mutateAsync({
        id: item.id,
        data: {
          title: title.trim(),
          category,
          status,
          progress_note: progressNote.trim() || null,
          rating,
          notes: notes.trim() || null,
          energy_level: energyLevel || null,
          estimated_minutes: estimatedMinutes.trim()
            ? Number(estimatedMinutes.trim())
            : null,
          creator: creator.trim() || null,
          show_title: showTitle.trim() || null,
          url: url.trim() || null,
          tags,
          area_id: areaId || null,
          goal_id: goalId || null,
        },
      });
      onItemUpdated?.(updated);
      showToast("Elemento aggiornato", "success");
      onClose();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore durante il salvataggio",
        "error"
      );
    }
  };

  const handleDelete = async () => {
    try {
      await deleteItem.mutateAsync(item.id);
      showToast("Elemento eliminato", "info");
      onClose();
    } catch {
      showToast("Errore durante l'eliminazione", "error");
    }
  };

  const hasValidExternalUrl = isSafeHttpUrl(url);
  const itemSource = item.source ?? "manual";

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/20 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Dettagli tempo libero"
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-md flex-col border-l border-zinc-200 bg-white shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-zinc-100 px-5 py-4">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-zinc-900">
              Dettagli tempo libero
            </h2>
            <span
              className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium ${LEISURE_SOURCE_BADGE_CLASSES[itemSource]}`}
            >
              {LEISURE_SOURCE_LABELS[itemSource]}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi pannello"
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form
          onSubmit={handleSave}
          className="flex flex-1 flex-col justify-between overflow-y-auto p-5"
        >
          <div className="space-y-4">
            <div>
              <label
                htmlFor="leisure-title"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Titolo
              </label>
              <input
                id="leisure-title"
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="leisure-category"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Categoria
                </label>
                <select
                  id="leisure-category"
                  value={category}
                  onChange={(e) =>
                    setCategory(e.target.value as LeisureCategory)
                  }
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  {LEISURE_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {LEISURE_CATEGORY_META[cat].label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="leisure-status"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Stato
                </label>
                <select
                  id="leisure-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as LeisureStatus)}
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  {(item.status === "suggested" || status === "suggested") && (
                    <option value="suggested">
                      {LEISURE_STATUS_LABELS.suggested}
                    </option>
                  )}
                  {STATUS_ORDER.map((st) => (
                    <option key={st} value={st}>
                      {LEISURE_STATUS_LABELS[st]}
                    </option>
                  ))}
                  {(item.status === "rejected" || status === "rejected") && (
                    <option value="rejected">
                      {LEISURE_STATUS_LABELS.rejected}
                    </option>
                  )}
                </select>
              </div>
            </div>

            {/* Progress Note */}
            <div
              className={`rounded-xl border p-3 ${
                status === "in_progress"
                  ? "border-amber-200 bg-amber-50/50"
                  : status === "paused"
                    ? "border-sky-200 bg-sky-50/50"
                    : "border-zinc-200 bg-zinc-50/60"
              }`}
            >
              <label
                htmlFor="leisure-progress-note"
                className="mb-1 block text-xs font-medium text-zinc-700"
              >
                Nota di avanzamento
              </label>
              <input
                id="leisure-progress-note"
                type="text"
                value={progressNote}
                onChange={(e) => setProgressNote(e.target.value)}
                placeholder="Es. Capitolo 7 · Episodio 4 (22:15) · Pagina 140..."
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            {/* Interactive Star Rating */}
            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-600">
                  Valutazione
                </span>
                {rating !== null && (
                  <button
                    type="button"
                    onClick={() => setRating(null)}
                    className="text-[11px] font-medium text-zinc-500 hover:text-zinc-800"
                  >
                    Rimuovi voto
                  </button>
                )}
              </div>
              <div
                role="group"
                aria-label="Valutazione"
                className="flex items-center gap-1.5"
              >
                {[1, 2, 3, 4, 5].map((star) => {
                  const filled = rating !== null && rating >= star;
                  return (
                    <button
                      key={star}
                      type="button"
                      aria-label={`${star} ${star === 1 ? "stella" : "stelle"}`}
                      aria-pressed={rating === star}
                      onClick={() => setRating(star)}
                      className={`rounded-lg p-1.5 transition-colors ${
                        filled
                          ? "text-amber-500 hover:bg-amber-50"
                          : "text-zinc-300 hover:bg-zinc-100 hover:text-zinc-500"
                      }`}
                    >
                      <Star
                        className={`h-5 w-5 ${filled ? "fill-amber-400" : ""}`}
                      />
                    </button>
                  );
                })}
                {rating !== null && (
                  <span className="ml-2 text-xs font-medium text-zinc-600">
                    {rating}/5
                  </span>
                )}
              </div>
            </div>

            <div>
              <label
                htmlFor="leisure-notes"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Note / Recensione
              </label>
              <textarea
                id="leisure-notes"
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Pensieri, citazioni, perché ti è stato consigliato..."
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="leisure-energy"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Livello di energia
                </label>
                <select
                  id="leisure-energy"
                  value={energyLevel}
                  onChange={(e) =>
                    setEnergyLevel(e.target.value as EnergyLevel | "")
                  }
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  <option value="">Non specificata</option>
                  {LEISURE_ENERGY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="leisure-minutes"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Minuti stimati
                </label>
                <input
                  id="leisure-minutes"
                  type="number"
                  min={1}
                  max={10000}
                  step={1}
                  value={estimatedMinutes}
                  onChange={(e) => setEstimatedMinutes(e.target.value)}
                  placeholder="45"
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>
            </div>

            {(category === "podcast" || showTitle || item.show_title) && (
              <div>
                <label
                  htmlFor="leisure-show-title"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Podcast / Show
                </label>
                <input
                  id="leisure-show-title"
                  type="text"
                  maxLength={300}
                  value={showTitle}
                  onChange={(e) => setShowTitle(e.target.value)}
                  placeholder="Es. Pulp Podcast, Tintoria, Huberman Lab..."
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label
                htmlFor="leisure-creator"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Autore / Creatore
              </label>
              <input
                id="leisure-creator"
                type="text"
                maxLength={250}
                value={creator}
                onChange={(e) => setCreator(e.target.value)}
                placeholder="Autore, regista, canale, studio..."
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="leisure-url"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Link / URL
              </label>
              <div className="flex items-center gap-2">
                <input
                  id="leisure-url"
                  type="text"
                  maxLength={1000}
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://..."
                  className="flex-1 rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
                />
                {hasValidExternalUrl && (
                  <a
                    href={url.trim()}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label="Apri link esterno"
                    title="Apri link esterno"
                    className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-zinc-200 bg-zinc-50 text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900"
                  >
                    <ExternalLink className="h-4 w-4" />
                  </a>
                )}
              </div>
            </div>

            {/* Tags */}
            <div>
              <label
                htmlFor="leisure-tag-input"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Tag
              </label>
              <div className="flex gap-2">
                <input
                  id="leisure-tag-input"
                  type="text"
                  aria-label="Nuovo tag"
                  value={newTagInput}
                  onChange={(e) => setNewTagInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      handleAddTag();
                    }
                  }}
                  placeholder="Aggiungi tag..."
                  className="flex-1 rounded-lg border border-zinc-200 px-3 py-1.5 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={handleAddTag}
                  disabled={!newTagInput.trim()}
                  className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-40"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Aggiungi tag
                </button>
              </div>
              {tags.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {tags.map((tag) => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 rounded-full border border-zinc-200 bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-700"
                    >
                      #{tag}
                      <button
                        type="button"
                        onClick={() => handleRemoveTag(tag)}
                        aria-label={`Rimuovi tag ${tag}`}
                        className="rounded-full p-0.5 text-zinc-400 hover:bg-zinc-200 hover:text-zinc-700"
                      >
                        <X className="h-2.5 w-2.5" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="leisure-area"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Area
                </label>
                <select
                  id="leisure-area"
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
                  htmlFor="leisure-goal"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Obiettivo collegato
                </label>
                <select
                  id="leisure-goal"
                  value={goalId}
                  onChange={(e) => setGoalId(e.target.value)}
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  <option value="">Nessun obiettivo</option>
                  {goals.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* GTD Bridge */}
            <div className="rounded-xl border border-indigo-200/80 bg-indigo-50/50 p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-zinc-700">
                  Ponte GTD
                </span>
                {linkedTaskId ? (
                  <span className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-white px-2.5 py-0.5 text-[11px] font-medium text-indigo-700">
                    <CheckCircle2 className="h-3 w-3" />
                    Task GTD collegato: {linkedTaskTitle || linkedTaskId}
                  </span>
                ) : (
                  <button
                    type="button"
                    disabled={promoteToTask.isPending}
                    onClick={handlePromote}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
                  >
                    <ArrowUpRight className="h-3.5 w-3.5" />
                    {promoteToTask.isPending
                      ? "Promuovo..."
                      : "Promuovi a Task GTD"}
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="mt-6 flex items-center justify-between border-t border-zinc-100 pt-4">
            <button
              type="button"
              onClick={handleDelete}
              disabled={deleteItem.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-medium text-red-600 hover:bg-red-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Elimina
            </button>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg px-3 py-2 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
              >
                Annulla
              </button>
              <button
                type="submit"
                disabled={updateItem.isPending || !title.trim()}
                className="rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
              >
                {updateItem.isPending ? "Salvo..." : "Salva modifiche"}
              </button>
            </div>
          </div>
        </form>
      </aside>
    </div>
  );
}
