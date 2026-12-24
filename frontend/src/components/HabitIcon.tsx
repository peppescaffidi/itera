"use client";

import React from "react";
import {
  Ban,
  BookOpen,
  Brain,
  CheckCircle,
  Coffee,
  Droplets,
  Dumbbell,
  Flame,
  Footprints,
  Heart,
  Moon,
  Sparkles,
  type LucideProps,
} from "lucide-react";

export const HABIT_ICON_OPTIONS: Array<{ key: string; label: string }> = [
  { key: "flame", label: "Fiamma" },
  { key: "book-open", label: "Lettura" },
  { key: "dumbbell", label: "Allenamento" },
  { key: "moon", label: "Sonno" },
  { key: "coffee", label: "Caffè" },
  { key: "droplets", label: "Acqua" },
  { key: "brain", label: "Focus / Mente" },
  { key: "heart", label: "Salute" },
  { key: "footprints", label: "Passi" },
  { key: "ban", label: "Limite" },
  { key: "sparkles", label: "Mindfulness" },
  { key: "check-circle", label: "Check" },
];

export const HABIT_COLOR_SWATCHES: string[] = [
  "#10b981",
  "#f97316",
  "#3b82f6",
  "#8b5cf6",
  "#ec4899",
  "#ef4444",
  "#14b8a6",
  "#f59e0b",
  "#6366f1",
  "#18181b",
];

const ICON_MAP: Record<string, React.ComponentType<LucideProps>> = {
  flame: Flame,
  "book-open": BookOpen,
  dumbbell: Dumbbell,
  moon: Moon,
  coffee: Coffee,
  droplets: Droplets,
  brain: Brain,
  heart: Heart,
  footprints: Footprints,
  ban: Ban,
  sparkles: Sparkles,
  "check-circle": CheckCircle,
};

interface HabitIconProps extends Omit<LucideProps, "name"> {
  name?: string | null;
}

export function HabitIcon({ name, ...props }: HabitIconProps) {
  const IconComponent = (name && ICON_MAP[name]) || Flame;
  return <IconComponent {...props} />;
}
