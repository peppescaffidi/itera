"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  Clock,
  Flag,
  Folder,
  Hash,
  Hourglass,
  MapPin,
  Plus,
  Repeat,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatDueDateItalian, formatMinutes } from "@/lib/date";
import { useAreas, usePlaces, useQuickAddTask } from "@/lib/hooks";
import {
  buildAtAutocompleteOptions,
  fallbackParsePreview,
  flattenAreaProjectOptions,
  type AutocompleteOption,
  type PlaceAutocompleteOption,
} from "@/lib/quick-parser-fallback";
import type {
  AreaWithProjects,
  ParsePreviewOut,
  PlaceOut,
  Priority,
  QuickAddContext,
} from "@/lib/types";
import { useToast } from "./Providers";

const EMPTY_AREAS: AreaWithProjects[] = [];
const EMPTY_PLACES: PlaceOut[] = [];

interface QuickAddBarProps {
  autoFocus?: boolean;
  placeholder?: string;
  onSuccess?: () => void;
  compact?: boolean;
  defaultContext?: QuickAddContext;
}

const PRIORITY_STYLES: Record<Priority, string> = {
  1: "border-red-200 bg-red-50 text-red-700",
  2: "border-amber-200 bg-amber-50 text-amber-700",
  3: "border-blue-200 bg-blue-50 text-blue-700",
  4: "border-zinc-200 bg-zinc-100 text-zinc-600",
};

const STATUS_LABELS: Record<string, string> = {
  inbox: "Inbox",
  active: "Attiva",
  waiting_for: "In attesa",
  someday_maybe: "Someday Maybe",
};

export function QuickAddBar({
  autoFocus = false,
  placeholder = "Aggiungi attività... (es. Comprare regalo #Home/Regali !!1 domani ~30m)",
  onSuccess,
  compact = false,
  defaultContext,
}: QuickAddBarProps) {
  const [rawText, setRawText] = useState("");
  const [preview, setPreview] = useState<ParsePreviewOut | null>(null);
  const [activeTrigger, setActiveTrigger] = useState<{
    type: "hash" | "at";
    start: number;
    end: number;
    query: string;
  } | null>(null);
  const [selectedIndex, setSelectedIndex] = useState(0);

  const inputRef = useRef<HTMLInputElement>(null);
  const { data: areas = EMPTY_AREAS } = useAreas();
  const { data: places = EMPTY_PLACES } = usePlaces();
  const quickAdd = useQuickAddTask();
  const { showToast } = useToast();

  const allHashOptions = useMemo(() => flattenAreaProjectOptions(areas), [areas]);
  const allAtOptions = useMemo(() => buildAtAutocompleteOptions(places), [places]);

  const filteredHashOptions = useMemo(() => {
    if (!activeTrigger || activeTrigger.type !== "hash") return [];
    const q = activeTrigger.query.toLowerCase();
    return allHashOptions
      .filter(
        (opt) =>
          opt.label.toLowerCase().includes(q) ||
          (opt.projectName && opt.projectName.toLowerCase().includes(q)) ||
          opt.areaName.toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [activeTrigger, allHashOptions]);

  const filteredAtOptions = useMemo(() => {
    if (!activeTrigger || activeTrigger.type !== "at") return [];
    const q = activeTrigger.query.replace(/^["']/, "").toLowerCase();
    return allAtOptions
      .filter(
        (opt) =>
          opt.label.toLowerCase().includes(q) ||
          opt.insertText.toLowerCase().includes(q) ||
          opt.sublabel.toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [activeTrigger, allAtOptions]);

  const activeOptionCount =
    activeTrigger?.type === "hash"
      ? filteredHashOptions.length
      : activeTrigger?.type === "at"
        ? filteredAtOptions.length
        : 0;
  const isDropdownOpen = activeTrigger !== null && activeOptionCount > 0;

  // Debounced live parse preview
  useEffect(() => {
    const trimmed = rawText.trim();
    if (!trimmed) {
      setPreview(null);
      return;
    }

    // Immediate local fallback so UI feels instant
    setPreview(fallbackParsePreview(trimmed, areas, places, defaultContext));

    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const remote = defaultContext
          ? await api.parsePreview(trimmed, defaultContext)
          : await api.parsePreview(trimmed);
        if (!cancelled) {
          setPreview(remote);
        }
      } catch {
        // Keep fallback preview if backend is unreachable
      }
    }, 180);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [rawText, areas, places, defaultContext]);

  const updateTriggerContext = (value: string, cursorPos: number | null) => {
    const pos = cursorPos ?? value.length;
    const beforeCursor = value.slice(0, pos);
    const hashMatch = beforeCursor.match(/(?:^|\s)(#[^#@~!\n]*)$/);
    if (hashMatch) {
      const token = hashMatch[1];
      setActiveTrigger({
        type: "hash",
        start: pos - token.length,
        end: pos,
        query: token.slice(1),
      });
      setSelectedIndex(0);
      return;
    }

    const atMatch = beforeCursor.match(/(?:^|\s)(@(?:"[^"]*|[^\s]*))$/);
    if (atMatch) {
      const token = atMatch[1];
      setActiveTrigger({
        type: "at",
        start: pos - token.length,
        end: pos,
        query: token.slice(1),
      });
      setSelectedIndex(0);
      return;
    }

    setActiveTrigger(null);
  };

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value;
    setRawText(val);
    const cursorPos =
      document.activeElement === e.target && e.target.selectionStart !== null
        ? e.target.selectionStart
        : val.length;
    updateTriggerContext(val, cursorPos);
  };

  const insertToken = (insertText: string) => {
    if (!activeTrigger) return;
    const before = rawText.slice(0, activeTrigger.start);
    const after = rawText.slice(activeTrigger.end);
    const suffix = after.startsWith(" ") ? after : ` ${after}`;
    const nextValue = `${before}${insertText}${suffix}`;
    setRawText(nextValue);
    setActiveTrigger(null);
    setSelectedIndex(0);

    requestAnimationFrame(() => {
      if (inputRef.current) {
        const cursor = before.length + insertText.length + 1;
        inputRef.current.focus();
        inputRef.current.setSelectionRange(cursor, cursor);
      }
    });
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!isDropdownOpen || !activeTrigger) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % activeOptionCount);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex(
        (prev) => (prev - 1 + activeOptionCount) % activeOptionCount
      );
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      const chosen =
        activeTrigger.type === "hash"
          ? filteredHashOptions[selectedIndex]
          : filteredAtOptions[selectedIndex];
      if (chosen) {
        insertToken(chosen.insertText);
      }
    } else if (e.key === "Escape") {
      e.preventDefault();
      setActiveTrigger(null);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isDropdownOpen) return;
    const trimmed = rawText.trim();
    if (!trimmed || quickAdd.isPending) return;

    try {
      const res = await quickAdd.mutateAsync(
        defaultContext ? { text: trimmed, context: defaultContext } : trimmed
      );
      setRawText("");
      setPreview(null);
      setActiveTrigger(null);
      if (res.warnings && res.warnings.length > 0) {
        res.warnings.forEach((w) => showToast(w, "warning"));
      }
      onSuccess?.();
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Errore durante il salvataggio dell'attività";
      showToast(message, "error");
    }
  };

  return (
    <div className="relative w-full">
      <form
        onSubmit={handleSubmit}
        className={`flex items-center gap-2 rounded-xl border border-zinc-200 bg-white shadow-xs transition-all focus-within:border-zinc-400 focus-within:ring-2 focus-within:ring-zinc-900/5 ${
          compact ? "px-3 py-2" : "px-3.5 py-2.5"
        }`}
      >
        <Plus className="h-4 w-4 shrink-0 text-zinc-400" />
        <input
          ref={inputRef}
          type="text"
          value={rawText}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          autoFocus={autoFocus}
          placeholder={placeholder}
          aria-label="Quick Add attività"
          className="w-full bg-transparent text-sm text-zinc-900 placeholder:text-zinc-400 focus:outline-none"
        />
        <button
          type="submit"
          disabled={!rawText.trim() || quickAdd.isPending}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {quickAdd.isPending ? "Salvo..." : "Aggiungi"}
        </button>
      </form>

      {/* # Autocomplete Dropdown */}
      {isDropdownOpen && activeTrigger?.type === "hash" && (
        <ul
          role="listbox"
          aria-label="Suggerimenti aree e progetti"
          className="absolute left-0 right-0 z-40 mt-1.5 max-h-60 overflow-y-auto rounded-xl border border-zinc-200 bg-white p-1.5 shadow-xl"
        >
          {filteredHashOptions.map((opt: AutocompleteOption, idx) => {
            const isSelected = idx === selectedIndex;
            return (
              <li
                key={`${opt.areaId}-${opt.projectId ?? "area"}`}
                role="option"
                aria-selected={isSelected}
                onMouseDown={(e) => {
                  e.preventDefault();
                  insertToken(opt.insertText);
                }}
                onMouseEnter={() => setSelectedIndex(idx)}
                className={`flex cursor-pointer items-center justify-between rounded-lg px-2.5 py-1.5 text-sm transition-colors ${
                  isSelected
                    ? "bg-zinc-100 text-zinc-900"
                    : "text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                <span className="flex items-center gap-2 font-medium">
                  <Hash
                    className="h-3.5 w-3.5"
                    style={{ color: opt.color || "#71717a" }}
                  />
                  {opt.label}
                </span>
                <span className="text-xs text-zinc-400">
                  {opt.projectName ? "Progetto" : "Area"}
                </span>
              </li>
            );
          })}
        </ul>
      )}

      {/* @ Autocomplete Dropdown (Places + Reserved Statuses) */}
      {isDropdownOpen && activeTrigger?.type === "at" && (
        <ul
          role="listbox"
          aria-label="Suggerimenti luoghi e stati"
          className="absolute left-0 right-0 z-40 mt-1.5 max-h-60 overflow-y-auto rounded-xl border border-zinc-200 bg-white p-1.5 shadow-xl"
        >
          {filteredAtOptions.map((opt: PlaceAutocompleteOption, idx) => {
            const isSelected = idx === selectedIndex;
            return (
              <li
                key={opt.id}
                role="option"
                aria-selected={isSelected}
                onMouseDown={(e) => {
                  e.preventDefault();
                  insertToken(opt.insertText);
                }}
                onMouseEnter={() => setSelectedIndex(idx)}
                className={`flex cursor-pointer items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-sm transition-colors ${
                  isSelected
                    ? "bg-zinc-100 text-zinc-900"
                    : "text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                <span className="flex min-w-0 items-center gap-2 font-medium">
                  {opt.kind === "place" ? (
                    <span
                      className="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full px-1 text-[10px] font-bold text-white"
                      style={{ backgroundColor: opt.color || "#18181b" }}
                    >
                      {opt.monogram}
                    </span>
                  ) : (
                    <Hourglass className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                  )}
                  <span className="truncate">{opt.label}</span>
                </span>
                <span className="max-w-[45%] truncate text-xs text-zinc-400">
                  {opt.sublabel}
                </span>
              </li>
            );
          })}
        </ul>
      )}

      {/* Live Parse Preview Chips */}
      {preview && rawText.trim().length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 px-1 text-xs">
          <span className="inline-flex items-center gap-1 text-zinc-400">
            <Sparkles className="h-3 w-3" />
          </span>

          {(preview.area_name || preview.project_name) && (
            <span className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-medium text-zinc-700">
              <Folder className="h-3 w-3 text-zinc-500" />
              {preview.area_name}
              {preview.project_name ? ` / ${preview.project_name}` : ""}
            </span>
          )}

          {preview.place_name && (
            <span
              data-testid="quick-add-place-chip"
              className="inline-flex items-center gap-1.5 rounded-md border border-fuchsia-200 bg-fuchsia-50 px-2 py-0.5 font-medium text-fuchsia-800"
            >
              <MapPin className="h-3 w-3 text-fuchsia-600" />
              {preview.place_monogram && (
                <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-zinc-900 px-1 text-[10px] font-bold text-white">
                  {preview.place_monogram}
                </span>
              )}
              <span>{preview.place_name}</span>
            </span>
          )}

          <span
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-medium ${
              PRIORITY_STYLES[preview.priority]
            }`}
          >
            <Flag className="h-3 w-3" />
            {`P${preview.priority}`}
          </span>

          {preview.due_date && (
            <span className="inline-flex items-center gap-1 rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
              <Calendar className="h-3 w-3" />
              {formatDueDateItalian(preview.due_date, preview.due_time)}
            </span>
          )}

          {preview.recurrence_rule && (
            <span className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700">
              <Repeat className="h-3 w-3" />
              {preview.recurrence_rule.label || preview.recurrence_rule.frequency}
            </span>
          )}

          {preview.estimated_minutes && (
            <span className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-medium text-zinc-700">
              <Clock className="h-3 w-3 text-zinc-500" />
              {formatMinutes(preview.estimated_minutes)}
            </span>
          )}

          {preview.status && (
            <span className="inline-flex items-center rounded-md border border-zinc-200 bg-white px-2 py-0.5 text-zinc-600">
              {STATUS_LABELS[preview.status] ?? preview.status}
            </span>
          )}

          {preview.warnings.map((w, i) => (
            <span
              key={i}
              className="inline-flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-amber-800"
            >
              <AlertTriangle className="h-3 w-3" />
              {w}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
