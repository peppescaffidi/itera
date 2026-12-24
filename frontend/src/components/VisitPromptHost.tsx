"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Calendar,
  CheckCircle2,
  Clock,
  Folder,
  MapPin,
  Sparkles,
  Target,
  X,
} from "lucide-react";
import { usePendingVisits, useResolveVisit } from "@/lib/hooks";
import type {
  PendingVisitGroupOut,
  PendingVisitItemOut,
  Priority,
} from "@/lib/types";
import { useToast } from "./Providers";

const SOURCE_LABELS: Record<string, string> = {
  owntracks: "OwnTracks",
  google_timeline: "Google Spostamenti",
  browser_checkin: "Check-in browser",
};

function formatVisitTimestamp(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "";
  const now = new Date();
  const sameDay =
    dt.getFullYear() === now.getFullYear() &&
    dt.getMonth() === now.getMonth() &&
    dt.getDate() === now.getDate();

  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const isYesterday =
    dt.getFullYear() === yesterday.getFullYear() &&
    dt.getMonth() === yesterday.getMonth() &&
    dt.getDate() === yesterday.getDate();

  const hh = String(dt.getHours()).padStart(2, "0");
  const mm = String(dt.getMinutes()).padStart(2, "0");
  if (sameDay) return `oggi ${hh}:${mm}`;
  if (isYesterday) return `ieri ${hh}:${mm}`;
  const dd = String(dt.getDate()).padStart(2, "0");
  const mo = String(dt.getMonth() + 1).padStart(2, "0");
  return `${dd}/${mo} ${hh}:${mm}`;
}

function formatDwellDuration(seconds: number): string {
  if (seconds < 60) return "< 1 min";
  return `${Math.round(seconds / 60)} min`;
}

export interface VisitResolutionModalProps {
  open: boolean;
  onClose: () => void;
  groups: PendingVisitGroupOut[];
  initialGroupKey?: string | null;
}

export function VisitResolutionModal({
  open,
  onClose,
  groups,
  initialGroupKey = null,
}: VisitResolutionModalProps) {
  const resolveVisit = useResolveVisit();
  const { showToast } = useToast();

  const [activeFollowUpVisitId, setActiveFollowUpVisitId] = useState<
    string | null
  >(null);
  const [followupTitle, setFollowupTitle] = useState("");
  const [followupDueDate, setFollowupDueDate] = useState("");
  const [followupStatus, setFollowupStatus] = useState<
    "active" | "waiting_for"
  >("active");
  const [followupPriority, setFollowupPriority] = useState<Priority>(4);
  const [keepLocation, setKeepLocation] = useState(false);

  const orderedGroups = useMemo(() => {
    if (!initialGroupKey) return groups;
    const target = groups.find((g) => g.group_key === initialGroupKey);
    if (!target) return groups;
    return [target, ...groups.filter((g) => g.group_key !== initialGroupKey)];
  }, [groups, initialGroupKey]);

  useEffect(() => {
    if (open && groups.length === 0) {
      onClose();
    }
  }, [open, groups.length, onClose]);

  if (!open) return null;

  const resetFollowup = () => {
    setActiveFollowUpVisitId(null);
    setFollowupTitle("");
    setFollowupDueDate("");
    setFollowupStatus("active");
    setFollowupPriority(4);
    setKeepLocation(false);
  };

  const openFollowupFor = (item: PendingVisitItemOut) => {
    setActiveFollowUpVisitId(item.visit_id);
    setFollowupTitle("");
    setFollowupDueDate("");
    setFollowupStatus("active");
    setFollowupPriority(4);
    setKeepLocation(false);
  };

  const handleAction = async (
    visitId: string,
    action: "not_yet" | "dismiss"
  ) => {
    try {
      await resolveVisit.mutateAsync({ visitId, data: { action } });
      if (activeFollowUpVisitId === visitId) resetFollowup();
      showToast(
        action === "not_yet" ? "Visita rimandata" : "Visita ignorata",
        "info"
      );
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore aggiornamento visita",
        "error"
      );
    }
  };

  const handleCompleteWithFollowup = async (visitId: string) => {
    const trimmed = followupTitle.trim();
    if (!trimmed) return;
    try {
      await resolveVisit.mutateAsync({
        visitId,
        data: {
          action: "complete",
          followup: {
            title: trimmed,
            due_date: followupDueDate || null,
            status: followupStatus,
            priority: followupPriority,
            keep_location: keepLocation,
          },
        },
      });
      resetFollowup();
      showToast("Attività completata e follow-up creato!", "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore completamento visita",
        "error"
      );
    }
  };

  const handleCompleteOnly = async (visitId: string) => {
    try {
      await resolveVisit.mutateAsync({
        visitId,
        data: { action: "complete" },
      });
      resetFollowup();
      showToast("Attività completata!", "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore completamento visita",
        "error"
      );
    }
  };

  const totalPending = orderedGroups.reduce(
    (sum, g) => sum + g.visits.length,
    0
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-label="Visite rilevate"
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-zinc-100 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-fuchsia-50 text-fuchsia-600">
              <MapPin className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-sm font-semibold text-zinc-900">
                Visite rilevate da confermare
              </h2>
              <p className="text-xs text-zinc-500">
                {totalPending} attività aperte associate ai luoghi visitati
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi modale visite"
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {orderedGroups.map((group) => (
            <section
              key={group.group_key}
              className="overflow-hidden rounded-xl border border-zinc-200 bg-zinc-50/60"
            >
              <header className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200/80 bg-white px-4 py-3">
                <div className="flex items-center gap-2.5">
                  <span
                    className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
                    style={{ backgroundColor: group.color || "#ec4899" }}
                  >
                    {group.monogram}
                  </span>
                  <div>
                    <h3 className="text-sm font-semibold text-zinc-900">
                      {group.location_label}
                    </h3>
                    <p className="flex items-center gap-1.5 text-xs text-zinc-500">
                      <Clock className="h-3 w-3" />
                      <span>
                        {formatVisitTimestamp(group.arrived_at)} ·{" "}
                        {formatDwellDuration(group.dwell_seconds)}
                      </span>
                    </p>
                  </div>
                </div>
                <span className="rounded-full bg-zinc-100 px-2.5 py-0.5 text-[11px] font-medium text-zinc-600">
                  {SOURCE_LABELS[group.source] ?? group.source}
                </span>
              </header>

              <ul className="divide-y divide-zinc-200/70">
                {group.visits.map((item) => {
                  const isFollowUpOpen =
                    activeFollowUpVisitId === item.visit_id;
                  const areaProject = [item.area_name, item.project_name]
                    .filter(Boolean)
                    .join(" / ");

                  return (
                    <li key={item.visit_id} className="space-y-3 p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-medium text-zinc-900">
                              {item.task_title}
                            </span>
                            {item.task_priority < 4 && (
                              <span className="rounded bg-zinc-200/80 px-1.5 py-0.5 text-[10px] font-semibold text-zinc-700">
                                P{item.task_priority}
                              </span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-500">
                            {areaProject && (
                              <span className="inline-flex items-center gap-1">
                                <Folder className="h-3 w-3" />
                                {areaProject}
                              </span>
                            )}
                            {item.task_due_date && (
                              <span className="inline-flex items-center gap-1">
                                <Calendar className="h-3 w-3" />
                                {item.task_due_date}
                              </span>
                            )}
                            {item.goal_title && (
                              <span className="inline-flex items-center gap-1 text-rose-700">
                                <Target className="h-3 w-3" />
                                {item.goal_title}
                              </span>
                            )}
                          </div>
                        </div>

                        {!isFollowUpOpen && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              disabled={resolveVisit.isPending}
                              onClick={() => openFollowupFor(item)}
                              className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Sì, fatta
                            </button>
                            <button
                              type="button"
                              disabled={resolveVisit.isPending}
                              onClick={() =>
                                handleAction(item.visit_id, "not_yet")
                              }
                              className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-50"
                            >
                              Non ancora
                            </button>
                            <button
                              type="button"
                              disabled={resolveVisit.isPending}
                              onClick={() =>
                                handleAction(item.visit_id, "dismiss")
                              }
                              className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-zinc-500 hover:bg-zinc-200/70 hover:text-zinc-800 disabled:opacity-50"
                            >
                              Ignora
                            </button>
                          </div>
                        )}
                      </div>

                      {isFollowUpOpen && (
                        <div className="space-y-3 rounded-xl border border-emerald-200 bg-white p-3.5 shadow-xs">
                          <div className="flex items-center justify-between gap-2">
                            <p className="flex items-center gap-1.5 text-xs font-semibold text-emerald-900">
                              <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
                              Ottimo! Vuoi aggiungere un&apos;attività di follow-up?
                            </p>
                            <button
                              type="button"
                              onClick={resetFollowup}
                              className="text-[11px] text-zinc-500 hover:text-zinc-800"
                            >
                              Annulla
                            </button>
                          </div>

                          <div>
                            <label
                              htmlFor={`followup-title-${item.visit_id}`}
                              className="mb-1 block text-[11px] font-medium text-zinc-600"
                            >
                              Titolo follow-up
                            </label>
                            <input
                              id={`followup-title-${item.visit_id}`}
                              type="text"
                              value={followupTitle}
                              onChange={(e) => setFollowupTitle(e.target.value)}
                              placeholder="Es. Ricontattare per pubblicazione ufficiale"
                              className="w-full rounded-lg border border-zinc-200 px-3 py-1.5 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
                            />
                          </div>

                          <div className="grid gap-2.5 sm:grid-cols-3">
                            <div>
                              <label
                                htmlFor={`followup-due-${item.visit_id}`}
                                className="mb-1 block text-[11px] font-medium text-zinc-600"
                              >
                                Scadenza follow-up
                              </label>
                              <input
                                id={`followup-due-${item.visit_id}`}
                                type="date"
                                value={followupDueDate}
                                onChange={(e) =>
                                  setFollowupDueDate(e.target.value)
                                }
                                className="w-full rounded-lg border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                              />
                            </div>

                            <div>
                              <span className="mb-1 block text-[11px] font-medium text-zinc-600">
                                Stato
                              </span>
                              <div className="grid grid-cols-2 gap-1 rounded-lg bg-zinc-100 p-0.5">
                                <button
                                  type="button"
                                  aria-pressed={followupStatus === "active"}
                                  onClick={() => setFollowupStatus("active")}
                                  className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                                    followupStatus === "active"
                                      ? "bg-white text-zinc-900 shadow-xs"
                                      : "text-zinc-600"
                                  }`}
                                >
                                  Attiva
                                </button>
                                <button
                                  type="button"
                                  aria-pressed={
                                    followupStatus === "waiting_for"
                                  }
                                  onClick={() =>
                                    setFollowupStatus("waiting_for")
                                  }
                                  className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                                    followupStatus === "waiting_for"
                                      ? "bg-white text-zinc-900 shadow-xs"
                                      : "text-zinc-600"
                                  }`}
                                >
                                  In attesa
                                </button>
                              </div>
                            </div>

                            <div>
                              <label
                                htmlFor={`followup-prio-${item.visit_id}`}
                                className="mb-1 block text-[11px] font-medium text-zinc-600"
                              >
                                Priorità follow-up
                              </label>
                              <select
                                id={`followup-prio-${item.visit_id}`}
                                value={followupPriority}
                                onChange={(e) =>
                                  setFollowupPriority(
                                    Number(e.target.value) as Priority
                                  )
                                }
                                className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                              >
                                <option value={1}>P1 · Urgente</option>
                                <option value={2}>P2 · Alta</option>
                                <option value={3}>P3 · Media</option>
                                <option value={4}>P4 · Normale</option>
                              </select>
                            </div>
                          </div>

                          <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-zinc-700">
                            <input
                              type="checkbox"
                              checked={keepLocation}
                              onChange={(e) =>
                                setKeepLocation(e.target.checked)
                              }
                              className="h-3.5 w-3.5 rounded border-zinc-300"
                            />
                            Mantieni luogo
                          </label>

                          <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                            <button
                              type="button"
                              disabled={resolveVisit.isPending}
                              onClick={() => handleCompleteOnly(item.visit_id)}
                              className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
                            >
                              Completa senza follow-up
                            </button>
                            <button
                              type="button"
                              disabled={
                                !followupTitle.trim() || resolveVisit.isPending
                              }
                              onClick={() =>
                                handleCompleteWithFollowup(item.visit_id)
                              }
                              className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              Completa + Aggiungi follow-up
                            </button>
                          </div>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}

export function VisitPromptHost() {
  const { data } = usePendingVisits();
  const [snoozed, setSnoozed] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);

  const groups = data?.groups ?? [];
  const totalPending = data?.total_pending_tasks ?? 0;
  const topGroup = groups[0];

  if (totalPending === 0 || !topGroup) {
    return null;
  }

  return (
    <>
      {!snoozed && (
        <div
          role="region"
          aria-label="Notifica visite rilevate"
          className="border-b border-fuchsia-200/80 bg-gradient-to-r from-fuchsia-50 via-white to-cyan-50 px-4 py-2.5 sm:px-8"
        >
          <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-2.5 text-xs">
            <div className="flex min-w-0 items-center gap-2.5">
              <span
                className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold text-white shadow-xs"
                style={{ backgroundColor: topGroup.color || "#ec4899" }}
              >
                {topGroup.monogram}
              </span>
              <p className="text-zinc-700">
                Sei stato a{" "}
                <strong className="font-semibold text-zinc-900">
                  {topGroup.location_label}
                </strong>{" "}
                <span className="text-zinc-500">
                  ({formatVisitTimestamp(topGroup.arrived_at)} ·{" "}
                  {formatDwellDuration(topGroup.dwell_seconds)})
                </span>{" "}
                —{" "}
                <span className="font-medium text-fuchsia-800">
                  {totalPending} attività da confermare
                </span>
              </p>
            </div>

            <div className="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                onClick={() => setModalOpen(true)}
                className="rounded-lg bg-zinc-900 px-3 py-1 text-xs font-medium text-white hover:bg-zinc-800"
              >
                Verifica
              </button>
              <button
                type="button"
                onClick={() => setSnoozed(true)}
                className="rounded-lg px-2.5 py-1 text-xs font-medium text-zinc-600 hover:bg-zinc-200/60"
              >
                Dopo
              </button>
            </div>
          </div>
        </div>
      )}

      <VisitResolutionModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        groups={groups}
      />
    </>
  );
}
