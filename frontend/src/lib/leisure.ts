import type { ComponentType } from "react";
import {
  BookOpen,
  Film,
  Gamepad2,
  GraduationCap,
  Headphones,
  PlayCircle,
  Tv,
} from "lucide-react";
import type {
  EnergyLevel,
  LeisureCategory,
  LeisureSource,
  LeisureStatus,
} from "./types";

export interface LeisureCategoryMeta {
  value: LeisureCategory;
  label: string;
  singularLabel: string;
  icon: ComponentType<{ className?: string }>;
  badgeClass: string;
  iconClass: string;
}

export const LEISURE_CATEGORIES: LeisureCategory[] = [
  "book",
  "movie",
  "series",
  "video",
  "course",
  "podcast",
  "game",
];

export const LEISURE_CATEGORY_META: Record<
  LeisureCategory,
  LeisureCategoryMeta
> = {
  book: {
    value: "book",
    label: "Libri",
    singularLabel: "Libro",
    icon: BookOpen,
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
    iconClass: "text-amber-600",
  },
  movie: {
    value: "movie",
    label: "Film",
    singularLabel: "Film",
    icon: Film,
    badgeClass: "border-rose-200 bg-rose-50 text-rose-800",
    iconClass: "text-rose-600",
  },
  series: {
    value: "series",
    label: "Serie TV",
    singularLabel: "Serie TV",
    icon: Tv,
    badgeClass: "border-violet-200 bg-violet-50 text-violet-800",
    iconClass: "text-violet-600",
  },
  video: {
    value: "video",
    label: "Video",
    singularLabel: "Video",
    icon: PlayCircle,
    badgeClass: "border-sky-200 bg-sky-50 text-sky-800",
    iconClass: "text-sky-600",
  },
  course: {
    value: "course",
    label: "Corsi",
    singularLabel: "Corso",
    icon: GraduationCap,
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-800",
    iconClass: "text-emerald-600",
  },
  podcast: {
    value: "podcast",
    label: "Podcast",
    singularLabel: "Podcast",
    icon: Headphones,
    badgeClass: "border-fuchsia-200 bg-fuchsia-50 text-fuchsia-800",
    iconClass: "text-fuchsia-600",
  },
  game: {
    value: "game",
    label: "Giochi",
    singularLabel: "Gioco",
    icon: Gamepad2,
    badgeClass: "border-indigo-200 bg-indigo-50 text-indigo-800",
    iconClass: "text-indigo-600",
  },
};

export const LEISURE_STATUS_LABELS: Record<LeisureStatus, string> = {
  suggested: "Da approvare",
  to_consume: "Da iniziare",
  in_progress: "In corso",
  paused: "In pausa",
  completed: "Completato",
  dropped: "Abbandonato",
  rejected: "Scartato",
};

export const LEISURE_STATUS_BADGE_CLASSES: Record<LeisureStatus, string> = {
  suggested: "border-violet-200 bg-violet-50 text-violet-800",
  to_consume: "border-zinc-200 bg-zinc-100 text-zinc-700",
  in_progress: "border-amber-200 bg-amber-50 text-amber-800",
  paused: "border-sky-200 bg-sky-50 text-sky-800",
  completed: "border-emerald-200 bg-emerald-50 text-emerald-800",
  dropped: "border-zinc-200 bg-zinc-50 text-zinc-500",
  rejected: "border-zinc-200 bg-zinc-50 text-zinc-400",
};

export const LEISURE_ENERGY_OPTIONS: Array<{
  value: EnergyLevel;
  label: string;
}> = [
  { value: "low", label: "Relax" },
  { value: "medium", label: "Media" },
  { value: "high", label: "Impegnativa" },
];

export const LEISURE_ENERGY_LABELS: Record<EnergyLevel, string> = {
  low: "Relax",
  medium: "Media",
  high: "Impegnativa",
};

export const LEISURE_ENERGY_BADGE_CLASSES: Record<EnergyLevel, string> = {
  low: "border-emerald-200 bg-emerald-50 text-emerald-700",
  medium: "border-sky-200 bg-sky-50 text-sky-700",
  high: "border-purple-200 bg-purple-50 text-purple-700",
};

export const LEISURE_SOURCE_LABELS: Record<LeisureSource, string> = {
  apple_podcasts: "Apple Podcasts",
  spotify: "Spotify",
  mcp: "MCP",
  manual: "Manuale",
};

export const LEISURE_SOURCE_BADGE_CLASSES: Record<LeisureSource, string> = {
  apple_podcasts: "border-purple-200 bg-purple-50 text-purple-800",
  spotify: "border-emerald-200 bg-emerald-50 text-emerald-800",
  mcp: "border-indigo-200 bg-indigo-50 text-indigo-800",
  manual: "border-zinc-200 bg-zinc-50 text-zinc-600",
};

export function isSafeHttpUrl(rawUrl: string | null | undefined): boolean {
  if (!rawUrl || !rawUrl.trim()) return false;
  try {
    const parsed = new URL(rawUrl.trim());
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function formatLeisureDate(isoDate: string | null | undefined): string {
  if (!isoDate) return "";
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("it-IT", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

export function normalizeTag(raw: string): string {
  return raw
    .trim()
    .replace(/^#+/, "")
    .trim()
    .replace(/\s+/g, " ")
    .toLowerCase()
    .slice(0, 50);
}

export function parseTagsInput(raw: string): string[] {
  const seen = new Set<string>();
  const tags: string[] = [];
  for (const part of raw.split(",")) {
    const cleaned = normalizeTag(part);
    if (cleaned && !seen.has(cleaned)) {
      seen.add(cleaned);
      tags.push(cleaned);
    }
  }
  return tags;
}
