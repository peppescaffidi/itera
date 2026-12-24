export function toISODate(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function getTodayISO(): string {
  return toISODate(new Date());
}

export function getTomorrowISO(): string {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return toISODate(d);
}

export function addDaysISO(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return toISODate(d);
}

export function isOverdue(dueDate: string | null, status?: string): boolean {
  if (!dueDate || status === "done" || status === "archived") return false;
  return dueDate < getTodayISO();
}

export function formatDueDateItalian(
  dueDate: string | null,
  dueTime?: string | null
): string {
  if (!dueDate) return "";
  const today = getTodayISO();
  const tomorrow = getTomorrowISO();
  const timeSuffix = dueTime ? ` ${dueTime.slice(0, 5)}` : "";

  if (dueDate === today) return `Oggi${timeSuffix}`;
  if (dueDate === tomorrow) return `Domani${timeSuffix}`;

  const [y, m, d] = dueDate.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  const formatted = new Intl.DateTimeFormat("it-IT", {
    day: "numeric",
    month: "short",
  }).format(date);
  return `${formatted}${timeSuffix}`;
}

export function formatDayHeadingItalian(isoDate: string): string {
  const today = getTodayISO();
  const tomorrow = getTomorrowISO();
  const [y, m, d] = isoDate.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  const full = new Intl.DateTimeFormat("it-IT", {
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(date);
  const capitalized = full.charAt(0).toUpperCase() + full.slice(1);
  if (isoDate === today) return `Oggi · ${capitalized}`;
  if (isoDate === tomorrow) return `Domani · ${capitalized}`;
  return capitalized;
}

export function formatMinutes(minutes: number | null): string {
  if (!minutes) return "";
  if (minutes < 60) return `~${minutes}m`;
  const h = minutes / 60;
  return Number.isInteger(h) ? `~${h}h` : `~${h.toFixed(1)}h`;
}
