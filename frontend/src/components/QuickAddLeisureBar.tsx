"use client";

import React, { useRef, useState } from "react";
import { Plus } from "lucide-react";
import { useCreateLeisureItem } from "@/lib/hooks";
import {
  LEISURE_CATEGORIES,
  LEISURE_CATEGORY_META,
  LEISURE_ENERGY_OPTIONS,
} from "@/lib/leisure";
import type { EnergyLevel, LeisureCategory } from "@/lib/types";
import { useToast } from "./Providers";

interface QuickAddLeisureBarProps {
  inputRef?: React.RefObject<HTMLInputElement | null>;
  onSuccess?: () => void;
}

export function QuickAddLeisureBar({
  inputRef,
  onSuccess,
}: QuickAddLeisureBarProps) {
  const internalRef = useRef<HTMLInputElement>(null);
  const resolvedRef = inputRef ?? internalRef;

  const [category, setCategory] = useState<LeisureCategory>("book");
  const [title, setTitle] = useState("");
  const [showTitle, setShowTitle] = useState("");
  const [energy, setEnergy] = useState<EnergyLevel | null>(null);

  const createItem = useCreateLeisureItem();
  const { showToast } = useToast();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = title.trim();
    if (!trimmed || createItem.isPending) return;

    try {
      await createItem.mutateAsync({
        title: trimmed,
        category,
        ...(category === "podcast" && showTitle.trim()
          ? { show_title: showTitle.trim() }
          : {}),
        ...(energy ? { energy_level: energy } : {}),
      });
      setTitle("");
      setShowTitle("");
      setEnergy(null);
      showToast("Aggiunto al Tempo libero!", "success");
      onSuccess?.();
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Errore durante l'aggiunta dell'elemento",
        "error"
      );
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      aria-label="Aggiunta rapida tempo libero"
      className="flex flex-wrap items-center gap-2 rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 shadow-xs transition-all focus-within:border-zinc-400 focus-within:ring-2 focus-within:ring-zinc-900/5"
    >
      <Plus className="h-4 w-4 shrink-0 text-zinc-400" />

      <select
        aria-label="Categoria"
        value={category}
        onChange={(e) => setCategory(e.target.value as LeisureCategory)}
        className="rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-1.5 text-xs font-medium text-zinc-800 focus:border-zinc-400 focus:outline-none"
      >
        {LEISURE_CATEGORIES.map((cat) => (
          <option key={cat} value={cat}>
            {LEISURE_CATEGORY_META[cat].label}
          </option>
        ))}
      </select>

      <input
        ref={resolvedRef}
        type="text"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        placeholder={
          category === "podcast"
            ? "Titolo episodio podcast..."
            : "Aggiungi un libro, film, serie, corso, gioco..."
        }
        aria-label="Titolo tempo libero"
        className="min-w-[180px] flex-1 bg-transparent text-sm text-zinc-900 placeholder:text-zinc-400 focus:outline-none"
      />

      {category === "podcast" && (
        <input
          type="text"
          maxLength={300}
          value={showTitle}
          onChange={(e) => setShowTitle(e.target.value)}
          placeholder="Podcast / Show (opzionale)"
          aria-label="Podcast / Show (opzionale)"
          className="w-48 rounded-lg border border-fuchsia-200 bg-fuchsia-50/40 px-2.5 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-fuchsia-400 focus:bg-white focus:outline-none"
        />
      )}

      <div
        className="flex items-center gap-1"
        role="group"
        aria-label="Energia rapida"
      >
        {LEISURE_ENERGY_OPTIONS.map((opt) => {
          const active = energy === opt.value;
          return (
            <button
              key={opt.value}
              type="button"
              aria-pressed={active}
              onClick={() =>
                setEnergy((prev) => (prev === opt.value ? null : opt.value))
              }
              className={`rounded-md border px-2 py-1 text-[11px] font-medium transition-colors ${
                active
                  ? "border-zinc-900 bg-zinc-900 text-white"
                  : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50"
              }`}
            >
              {opt.label}
            </button>
          );
        })}
      </div>

      <button
        type="submit"
        disabled={!title.trim() || createItem.isPending}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {createItem.isPending ? "Salvo..." : "Aggiungi"}
      </button>
    </form>
  );
}
