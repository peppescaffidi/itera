import {
  resolveWikilinkTarget,
  slugifyNoteName,
} from "@/components/wiki/obsidianLivePreview";
import type { GoalStatus, WikiNoteSummaryOut } from "./types";

export interface GoalStatusMeta {
  label: string;
  badgeClass: string;
  borderClass: string;
  accentClass: string;
  calloutClass: string;
}

export const GOAL_STATUS_ORDER: GoalStatus[] = [
  "active",
  "completed",
  "partial",
  "failed",
  "paused",
];

export const GOAL_STATUS_META: Record<GoalStatus, GoalStatusMeta> = {
  active: {
    label: "Attivo",
    badgeClass: "bg-sky-50 text-sky-700 ring-1 ring-inset ring-sky-200/80",
    borderClass: "border-sky-200",
    accentClass: "text-sky-700",
    calloutClass: "border-zinc-200 bg-zinc-50/70",
  },
  completed: {
    label: "Completato",
    badgeClass:
      "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200/80",
    borderClass: "border-emerald-200",
    accentClass: "text-emerald-700",
    calloutClass: "border-emerald-200 bg-emerald-50/60",
  },
  partial: {
    label: "Parziale",
    badgeClass:
      "bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-200/80",
    borderClass: "border-amber-200",
    accentClass: "text-amber-700",
    calloutClass: "border-amber-200 bg-amber-50/60",
  },
  failed: {
    label: "Fallito",
    badgeClass: "bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200/80",
    borderClass: "border-rose-200",
    accentClass: "text-rose-700",
    calloutClass: "border-rose-200 bg-rose-50/60",
  },
  paused: {
    label: "In pausa",
    badgeClass: "bg-zinc-100 text-zinc-700 ring-1 ring-inset ring-zinc-200",
    borderClass: "border-zinc-200",
    accentClass: "text-zinc-600",
    calloutClass: "border-zinc-200 bg-zinc-50/70",
  },
};

/**
 * Returns smart progress delta step presets proportional to targetValue.
 */
export function getProgressDeltaSteps(targetValue: number): number[] {
  if (targetValue <= 20) return [1];
  if (targetValue <= 200) return [1, 10];
  if (targetValue <= 2000) return [10, 100];
  return [100, 1000];
}

/**
 * Parses absolute ("3500", "12,5") or relative ("+500", "-200", "+10,5")
 * progress input against currentValue, clamped >= 0. Returns null if invalid.
 */
export function parseProgressInput(
  raw: string,
  currentValue: number
): number | null {
  const trimmed = raw.trim().replace(",", ".");
  if (!trimmed) return null;

  const roundClean = (n: number) => Math.round(n * 1000) / 1000;

  if (trimmed.startsWith("+") || trimmed.startsWith("-")) {
    const rest = trimmed.slice(1).trim();
    if (!/^\d+(\.\d+)?$/.test(rest)) return null;
    const sign = trimmed.startsWith("-") ? -1 : 1;
    const delta = sign * Number(rest);
    if (!Number.isFinite(delta)) return null;
    return Math.max(0, roundClean(currentValue + delta));
  }

  if (!/^\d+(\.\d+)?$/.test(trimmed)) return null;
  const val = Number(trimmed);
  if (!Number.isFinite(val)) return null;
  return Math.max(0, roundClean(val));
}

/**
 * Resolves a [[wikilink]] target to a /wiki?path=... href.
 */
export function resolveGoalWikilinkHref(
  target: string,
  notes: WikiNoteSummaryOut[]
): string {
  const matched = resolveWikilinkTarget(target, notes);
  if (matched) {
    return `/wiki?path=${encodeURIComponent(matched.path)}`;
  }
  const clean = target.trim();
  if (/\.md$/i.test(clean)) {
    return `/wiki?path=${encodeURIComponent(clean)}`;
  }
  const slug = slugifyNoteName(clean) || clean;
  return `/wiki?path=${encodeURIComponent(`notes/${slug}.md`)}`;
}
