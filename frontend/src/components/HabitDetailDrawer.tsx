"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Archive,
  CheckCircle2,
  Heart,
  Link2,
  Pause,
  Pencil,
  Play,
  Plus,
  RotateCcw,
  Snowflake,
  Trash2,
  X,
} from "lucide-react";
import {
  useCreateHabitTask,
  useDeleteHabit,
  useDeleteHabitLog,
  useFreezeHabit,
  useHabitDetail,
  useHabitHistory,
  useLogHabit,
  useUpdateHabit,
} from "@/lib/hooks";
import type {
  HabitDayCellOut,
  HabitOut,
  HabitPeriodStatus,
} from "@/lib/types";
import { HabitIcon } from "./HabitIcon";
import { useToast } from "./Providers";

interface HabitDetailDrawerProps {
  habit: HabitOut | null;
  onClose: () => void;
  onEdit: (habit: HabitOut) => void;
}

function heatmapCellClass(status: HabitPeriodStatus): string {
  switch (status) {
    case "completed":
    case "on_track":
      return "bg-emerald-500 text-white";
    case "partial":
    case "in_progress":
      return "bg-amber-400 text-white";
    case "exceeded":
      return "bg-red-500 text-white";
    case "frozen":
      return "bg-sky-400 text-white";
    case "paused":
      return "border border-dashed border-zinc-300 bg-zinc-100 text-zinc-400";
    case "missed":
      return "bg-rose-200 text-rose-800";
    case "rest":
    case "future":
    default:
      return "bg-zinc-100 text-zinc-500";
  }
}

function statusLabel(status: HabitPeriodStatus): string {
  const map: Record<HabitPeriodStatus, string> = {
    completed: "Completata",
    on_track: "In linea",
    partial: "Parziale",
    in_progress: "In corso",
    pending: "In attesa",
    missed: "Mancata",
    exceeded: "Superata",
    frozen: "Freeze",
    paused: "In pausa",
    rest: "Riposo",
    future: "Futuro",
  };
  return map[status] ?? status;
}

export function HabitDetailDrawer({
  habit,
  onClose,
  onEdit,
}: HabitDetailDrawerProps) {
  const habitId = habit?.id ?? null;
  const { data: detail } = useHabitDetail(habitId);

  // 12 weeks (84 days) window in local calendar time
  const { startDate, endDate } = useMemo(() => {
    const end = new Date();
    const start = new Date(end);
    start.setDate(end.getDate() - 83);
    const fmt = (d: Date) => {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      return `${y}-${m}-${day}`;
    };
    return { startDate: fmt(start), endDate: fmt(end) };
  }, []);

  const { data: history } = useHabitHistory(habitId, startDate, endDate);
  const logHabit = useLogHabit();
  const freezeHabit = useFreezeHabit();
  const updateHabit = useUpdateHabit();
  const deleteHabit = useDeleteHabit();
  const deleteHabitLog = useDeleteHabitLog();
  const createHabitTask = useCreateHabitTask();
  const { showToast } = useToast();

  const [selectedCell, setSelectedCell] = useState<HabitDayCellOut | null>(
    null
  );
  const [cellValueInput, setCellValueInput] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    setSelectedCell(null);
    setCellValueInput("");
    setConfirmDelete(false);
  }, [habitId]);

  useEffect(() => {
    if (!habitId) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [habitId, onClose]);

  if (!habit) return null;

  const activeHabit = detail ?? habit;
  const cells = history?.cells ?? [];

  const handleSelectCell = (cell: HabitDayCellOut) => {
    setSelectedCell(cell);
    setCellValueInput(String(cell.value));
  };

  const handleSaveCell = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCell) return;
    const parsed = Number(cellValueInput.replace(",", "."));
    if (!Number.isFinite(parsed) || parsed < 0) return;
    try {
      await logHabit.mutateAsync({
        id: activeHabit.id,
        data: {
          log_date: selectedCell.date,
          mode: "set",
          value: parsed,
        },
      });
      showToast(`Log salvato per ${selectedCell.date}`, "success");
      setSelectedCell(null);
    } catch {
      showToast("Errore nel salvataggio del log", "error");
    }
  };

  const handleConfirmZeroCell = async () => {
    if (!selectedCell) return;
    try {
      await logHabit.mutateAsync({
        id: activeHabit.id,
        data: {
          log_date: selectedCell.date,
          mode: "set",
          value: 0,
        },
      });
      showToast(`Confermato 0 per ${selectedCell.date}`, "success");
      setSelectedCell(null);
    } catch {
      showToast("Errore nella conferma", "error");
    }
  };

  const handleFreezeCell = async () => {
    if (!selectedCell) return;
    try {
      await freezeHabit.mutateAsync({
        id: activeHabit.id,
        data: { log_date: selectedCell.date },
      });
      showToast(`Freeze applicato al ${selectedCell.date}`, "success");
      setSelectedCell(null);
    } catch {
      showToast("Impossibile applicare il freeze", "error");
    }
  };

  const handleCreateTask = async () => {
    try {
      await createHabitTask.mutateAsync({ id: activeHabit.id });
      showToast("Task ricorrente collegato creato!", "success");
    } catch {
      showToast("Errore nella creazione del task collegato", "error");
    }
  };

  const handleTogglePause = async () => {
    const nextStatus = activeHabit.status === "paused" ? "active" : "paused";
    try {
      await updateHabit.mutateAsync({
        id: activeHabit.id,
        data: { status: nextStatus },
      });
      showToast(
        nextStatus === "paused" ? "Abitudine messa in pausa" : "Abitudine ripresa",
        "success"
      );
    } catch {
      showToast("Errore nell'aggiornamento stato", "error");
    }
  };

  const handleToggleArchive = async () => {
    const nextStatus =
      activeHabit.status === "archived" ? "active" : "archived";
    try {
      await updateHabit.mutateAsync({
        id: activeHabit.id,
        data: { status: nextStatus },
      });
      showToast(
        nextStatus === "archived"
          ? "Abitudine archiviata"
          : "Abitudine riattivata",
        "success"
      );
    } catch {
      showToast("Errore nell'aggiornamento stato", "error");
    }
  };

  const handleDelete = async () => {
    try {
      await deleteHabit.mutateAsync(activeHabit.id);
      showToast("Abitudine eliminata", "success");
      setConfirmDelete(false);
      onClose();
    } catch {
      showToast("Errore nell'eliminazione", "error");
    }
  };

  const streakSuffix = activeHabit.streak_unit === "weeks" ? " sett." : "g";

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30 backdrop-blur-[1px]">
      <div className="flex-1" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={`Dettagli abitudine ${activeHabit.title}`}
        className="flex h-full w-full max-w-lg flex-col border-l border-zinc-200 bg-white shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-zinc-100 px-5 py-4">
          <div className="flex min-w-0 items-center gap-3">
            <div
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white shadow-xs"
              style={{ backgroundColor: activeHabit.color || "#10b981" }}
            >
              <HabitIcon name={activeHabit.icon} className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <h2 className="truncate text-base font-bold text-zinc-900">
                {activeHabit.title}
              </h2>
              {activeHabit.description && (
                <p className="mt-0.5 line-clamp-2 text-xs text-zinc-500">
                  {activeHabit.description}
                </p>
              )}
            </div>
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

        {/* Body */}
        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
          {/* KPI Tiles */}
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded-xl border border-zinc-200 bg-zinc-50/70 p-3">
              <span className="block text-[11px] font-medium text-zinc-500">
                Streak attuale
              </span>
              <span className="mt-1 block text-lg font-bold tabular-nums text-orange-600">
                🔥 {activeHabit.current_streak}
                {streakSuffix}
              </span>
            </div>
            <div className="rounded-xl border border-zinc-200 bg-zinc-50/70 p-3">
              <span className="block text-[11px] font-medium text-zinc-500">
                Record
              </span>
              <span className="mt-1 block text-lg font-bold tabular-nums text-zinc-900">
                {activeHabit.best_streak}
                {streakSuffix}
              </span>
            </div>
            <div className="rounded-xl border border-zinc-200 bg-zinc-50/70 p-3">
              <span className="block text-[11px] font-medium text-zinc-500">
                Aderenza 30g
              </span>
              <span className="mt-1 block text-lg font-bold tabular-nums text-emerald-700">
                {Math.round(activeHabit.adherence_30d)}%
              </span>
            </div>
            <div className="rounded-xl border border-zinc-200 bg-zinc-50/70 p-3">
              <span className="block text-[11px] font-medium text-zinc-500">
                Freeze mensili
              </span>
              <span className="mt-1 block text-lg font-bold tabular-nums text-sky-700">
                {activeHabit.freezes_used_this_month}/
                {activeHabit.freeze_allowance_per_month}
              </span>
            </div>
          </div>

          {/* 12-Week Adherence Heatmap */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Storico 12 settimane
              </h3>
              <span className="text-[11px] text-zinc-400">
                Clicca una cella per modificare
              </span>
            </div>

            {cells.length === 0 ? (
              <div className="rounded-xl border border-dashed border-zinc-200 p-4 text-center text-xs text-zinc-400">
                Caricamento storico...
              </div>
            ) : (
              <div
                className="grid grid-cols-12 gap-1.5 rounded-xl border border-zinc-200 bg-zinc-50/50 p-3"
                role="grid"
                aria-label="Heatmap aderenza 12 settimane"
              >
                {cells.map((cell) => {
                  const isSelected = selectedCell?.date === cell.date;
                  return (
                    <button
                      key={cell.date}
                      type="button"
                      onClick={() => handleSelectCell(cell)}
                      title={`${cell.date} · ${statusLabel(cell.status)} (${cell.value}/${cell.target})`}
                      aria-label={`Cella ${cell.date} ${statusLabel(cell.status)}`}
                      className={`h-4 w-full rounded-sm transition-transform hover:scale-110 ${heatmapCellClass(
                        cell.status
                      )} ${isSelected ? "ring-2 ring-zinc-900 ring-offset-1" : ""}`}
                    />
                  );
                })}
              </div>
            )}

            {/* Inline Backfill / Cell Editor */}
            {selectedCell && (
              <div className="rounded-xl border border-zinc-200 bg-white p-3 shadow-xs">
                <div className="mb-2 flex items-center justify-between">
                  <div>
                    <span className="text-xs font-semibold text-zinc-900">
                      {selectedCell.date}
                    </span>
                    <span className="ml-2 rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] font-medium text-zinc-600">
                      {statusLabel(selectedCell.status)}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedCell(null)}
                    className="text-xs text-zinc-400 hover:text-zinc-700"
                  >
                    Chiudi
                  </button>
                </div>

                <form
                  onSubmit={handleSaveCell}
                  className="flex flex-wrap items-center gap-2"
                >
                  <input
                    type="number"
                    step="any"
                    min="0"
                    value={cellValueInput}
                    onChange={(e) => setCellValueInput(e.target.value)}
                    aria-label={`Valore per ${selectedCell.date}`}
                    className="w-24 rounded-lg border border-zinc-300 px-2.5 py-1 text-xs text-zinc-900 focus:border-zinc-900 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={logHabit.isPending}
                    className="rounded-lg bg-zinc-900 px-3 py-1 text-xs font-medium text-white hover:bg-zinc-800"
                  >
                    Salva
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmZeroCell}
                    disabled={logHabit.isPending}
                    className="rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                  >
                    Conferma 0
                  </button>
                  {selectedCell.status === "missed" && (
                    <button
                      type="button"
                      onClick={handleFreezeCell}
                      disabled={freezeHabit.isPending}
                      className="inline-flex items-center gap-1 rounded-lg bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-700 hover:bg-sky-100"
                    >
                      <Snowflake className="h-3 w-3" />
                      Applica Freeze
                    </button>
                  )}
                </form>
              </div>
            )}
          </div>

          {/* Linked Tasks */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">
                <Link2 className="h-3.5 w-3.5" />
                Task collegati
              </h3>
              <button
                type="button"
                onClick={handleCreateTask}
                disabled={createHabitTask.isPending}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 transition-colors hover:bg-zinc-50 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                Crea task ricorrente collegato
              </button>
            </div>

            {detail?.linked_tasks && detail.linked_tasks.length > 0 ? (
              <div className="space-y-1.5">
                {detail.linked_tasks.map((t) => (
                  <div
                    key={t.id}
                    className="flex items-center justify-between rounded-xl border border-zinc-200 bg-zinc-50/70 px-3 py-2 text-xs"
                  >
                    <span className="flex items-center gap-2 font-medium text-zinc-800">
                      <CheckCircle2
                        className={`h-3.5 w-3.5 ${
                          t.status === "done"
                            ? "text-emerald-600"
                            : "text-zinc-400"
                        }`}
                      />
                      <span
                        className={
                          t.status === "done"
                            ? "line-through text-zinc-400"
                            : ""
                        }
                      >
                        {t.title}
                      </span>
                    </span>
                    {t.due_date && (
                      <span className="text-[11px] text-zinc-400">
                        {t.due_date}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="rounded-xl border border-dashed border-zinc-200 p-3 text-xs text-zinc-400">
                Nessun task collegato. Creane uno per completare l&apos;abitudine
                direttamente dalla vista Oggi.
              </p>
            )}
          </div>

          {/* Recent Logs */}
          <div className="space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
              Log recenti
            </h3>

            {detail?.recent_logs && detail.recent_logs.length > 0 ? (
              <div className="space-y-1.5">
                {detail.recent_logs.map((log) => {
                  const sourceBadge =
                    log.source === "apple_health" ? (
                      <span className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700">
                        <Heart className="h-2.5 w-2.5 fill-rose-500 text-rose-500" />
                        Apple Salute
                      </span>
                    ) : log.source === "task" ? (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
                        Task
                      </span>
                    ) : log.source === "mcp" ? (
                      <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-medium text-indigo-700">
                        MCP
                      </span>
                    ) : log.source === "api" ? (
                      <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-medium text-sky-700">
                        API
                      </span>
                    ) : (
                      <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] font-medium text-zinc-600">
                        Manuale
                      </span>
                    );

                  return (
                    <div
                      key={log.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-zinc-200 bg-zinc-50/70 px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-medium tabular-nums text-zinc-900">
                            {log.log_date}
                          </span>
                          <span className="tabular-nums text-zinc-700">
                            {log.log_type === "freeze"
                              ? "Freeze"
                              : `${log.value}${
                                  activeHabit.unit ? ` ${activeHabit.unit}` : ""
                                }`}
                          </span>
                        </div>
                        {log.note && (
                          <p className="mt-0.5 truncate text-[11px] text-zinc-500">
                            {log.note}
                          </p>
                        )}
                      </div>
                      <div className="flex shrink-0 items-center gap-1.5">
                        {sourceBadge}
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await deleteHabitLog.mutateAsync({
                                habitId: activeHabit.id,
                                logId: log.id,
                              });
                              showToast("Log eliminato", "info");
                            } catch {
                              showToast(
                                "Errore nell'eliminazione del log",
                                "error"
                              );
                            }
                          }}
                          disabled={deleteHabitLog.isPending}
                          aria-label={`Elimina log del ${log.log_date}`}
                          title="Elimina log"
                          className="rounded-lg p-1 text-zinc-400 transition hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="rounded-xl border border-dashed border-zinc-200 p-3 text-xs text-zinc-400">
                Nessun log recente registrato.
              </p>
            )}
          </div>
        </div>

        {/* Footer Actions */}
        <div className="border-t border-zinc-100 bg-zinc-50/70 px-5 py-3.5">
          {confirmDelete ? (
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-red-700">
                Eliminare definitivamente questa abitudine?
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmDelete(false)}
                  className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700"
                >
                  Annulla
                </button>
                <button
                  type="button"
                  onClick={handleDelete}
                  disabled={deleteHabit.isPending}
                  className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700"
                >
                  Conferma elimina
                </button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => onEdit(activeHabit)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-100"
                >
                  <Pencil className="h-3.5 w-3.5" />
                  Modifica
                </button>
                {activeHabit.status !== "archived" && (
                  <button
                    type="button"
                    onClick={handleTogglePause}
                    disabled={updateHabit.isPending}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-100"
                  >
                    {activeHabit.status === "paused" ? (
                      <>
                        <Play className="h-3.5 w-3.5" />
                        Riprendi
                      </>
                    ) : (
                      <>
                        <Pause className="h-3.5 w-3.5" />
                        Metti in pausa
                      </>
                    )}
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleToggleArchive}
                  disabled={updateHabit.isPending}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-100"
                >
                  {activeHabit.status === "archived" ? (
                    <>
                      <RotateCcw className="h-3.5 w-3.5" />
                      Riattiva
                    </>
                  ) : (
                    <>
                      <Archive className="h-3.5 w-3.5" />
                      Archivia
                    </>
                  )}
                </button>
              </div>

              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                aria-label="Elimina abitudine"
                className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Elimina
              </button>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
