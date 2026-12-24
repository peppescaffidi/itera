import type { TaskOut } from "@/lib/types";

/**
 * Compare two tasks for client-side list ordering:
 * 1. due_date ASC (nulls last)
 * 2. due_time ASC (nulls last)
 * 3. priority ASC (1..4)
 * 4. estimated_minutes ASC (nulls last)
 * 5. created_at DESC
 */
export function compareTasks(a: TaskOut, b: TaskOut): number {
  if (a.due_date !== b.due_date) {
    if (!a.due_date) return 1;
    if (!b.due_date) return -1;
    return a.due_date.localeCompare(b.due_date);
  }

  if (a.due_time !== b.due_time) {
    if (!a.due_time) return 1;
    if (!b.due_time) return -1;
    return a.due_time.localeCompare(b.due_time);
  }

  if (a.priority !== b.priority) {
    return a.priority - b.priority;
  }

  if (a.estimated_minutes !== b.estimated_minutes) {
    if (a.estimated_minutes == null) return 1;
    if (b.estimated_minutes == null) return -1;
    return a.estimated_minutes - b.estimated_minutes;
  }

  return b.created_at.localeCompare(a.created_at);
}

/**
 * Return a new array of tasks sorted by {@link compareTasks}.
 */
export function sortTasks(tasks: TaskOut[]): TaskOut[] {
  return [...tasks].sort(compareTasks);
}
