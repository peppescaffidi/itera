"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "maplibre-gl/dist/maplibre-gl.css";
import type * as MapLibreNamespace from "maplibre-gl";
import {
  AlertCircle,
  CheckCircle2,
  Compass,
  Crosshair,
  ExternalLink,
  Layers,
  ListTodo,
  LocateFixed,
  Map as MapIcon,
  MapPin,
  Navigation,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { addDaysISO, formatDueDateItalian, getTodayISO } from "@/lib/date";
import {
  useAreas,
  useCheckinLocation,
  useCompleteTask,
  useCreateTask,
  useImportTimeline,
  useLocationSettings,
  usePendingVisits,
  useResolveVisit,
} from "@/lib/hooks";
import {
  applyGta6MapStyle,
  applyMaps2dStyle,
  buildNavigationUrl,
  createGeoJsonCircle,
  formatDistance,
  getMapStyleUrl,
  getStoredMapPerspective,
  getStoredMapStyleMode,
  groupTasksIntoMissionClusters,
  haversineMeters,
  setStoredMapPerspective,
  setStoredMapStyleMode,
  type MapPerspective,
  type MapStyleMode,
  type MissionCluster,
} from "@/lib/map-utils";
import type {
  AreaWithProjects,
  LastPositionOut,
  PendingVisitGroupOut,
  PendingVisitItemOut,
  Priority,
  TaskOut,
} from "@/lib/types";
import { PlacesManagerDrawer } from "./PlacesManagerDrawer";
import { useToast } from "./Providers";
import { VisitResolutionModal } from "./VisitPromptHost";

const DEFAULT_CENTER: [number, number] = [14.68, 38.09];
const ZONES_SOURCE_ID = "mission-zones";
const ZONES_FILL_LAYER_ID = "mission-zones-fill";
const ZONES_LINE_LAYER_ID = "mission-zones-line";
const CAMERA_3D_PITCH = 48;
const CAMERA_3D_BEARING = -15;
const CAMERA_EASE_DURATION_MS = 450;

const EMPTY_AREAS: AreaWithProjects[] = [];
const EMPTY_GROUPS: PendingVisitGroupOut[] = [];

type TimeframeFilter = "all" | "today" | "upcoming" | "unscheduled";

export interface MissionMapViewProps {
  tasks: TaskOut[];
  areas?: AreaWithProjects[];
  onSelectTask: (task: TaskOut) => void;
  scopeLabel?: string;
  showTimeframeFilter?: boolean;
  isLoading?: boolean;
}

const PRIORITY_FILTER_OPTIONS: Array<{
  label: string;
  value: Priority | "all";
}> = [
  { label: "Tutte", value: "all" },
  { label: "P1", value: 1 },
  { label: "P2", value: 2 },
  { label: "P3", value: 3 },
  { label: "P4", value: 4 },
];

const TIMEFRAME_OPTIONS: Array<{ label: string; value: TimeframeFilter }> = [
  { label: "Tutte", value: "all" },
  { label: "Oggi", value: "today" },
  { label: "Prossimi 7gg", value: "upcoming" },
  { label: "Senza data", value: "unscheduled" },
];

const PRIORITY_PILL_CLASSES: Record<Priority, string> = {
  1: "bg-fuchsia-500/20 text-fuchsia-300 border border-fuchsia-400/40",
  2: "bg-amber-500/20 text-amber-300 border border-amber-400/40",
  3: "bg-sky-500/20 text-sky-300 border border-sky-400/40",
  4: "bg-slate-500/20 text-slate-300 border border-slate-400/30",
};

async function readFileAsText(file: File): Promise<string> {
  if (typeof file.text === "function") {
    return await file.text();
  }
  return await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () =>
      reject(reader.error ?? new Error("Errore lettura file"));
    reader.readAsText(file);
  });
}

function copyTaskLocationFields(task: TaskOut) {
  return {
    place_id: task.place_id ?? null,
    location_name: task.location_name ?? null,
    location_address: task.location_address ?? null,
    location_lat: task.location_lat ?? null,
    location_lng: task.location_lng ?? null,
    location_radius_meters: task.location_radius_meters ?? null,
    location_monogram: task.location_monogram ?? null,
  };
}

function buildMarkerElement(
  cluster: MissionCluster,
  isSelected: boolean,
  distanceMeters: number | null,
  onSelect: () => void
): HTMLButtonElement {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.setAttribute(
    "aria-label",
    `Missione ${cluster.label} (${cluster.tasks.length})`
  );
  btn.className =
    "group relative flex flex-col items-center focus:outline-none cursor-pointer select-none";
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    onSelect();
  });

  const medallion = document.createElement("div");
  medallion.className =
    "relative flex h-10 w-10 items-center justify-center rounded-full border-2 bg-[#0b1026] text-xs font-black tracking-tight text-white transition-transform";
  medallion.style.borderColor = cluster.color;
  medallion.style.boxShadow = isSelected
    ? `0 0 0 2px rgba(255,255,255,0.92), 0 4px 14px rgba(11,16,38,0.65), 0 0 22px ${cluster.color}, inset 0 0 10px ${cluster.color}66`
    : `0 0 0 2px rgba(255,255,255,0.85), 0 3px 10px rgba(11,16,38,0.55), 0 0 12px ${cluster.color}88`;
  if (isSelected) {
    medallion.style.transform = "scale(1.14)";
  }

  const bracketLeft = document.createElement("span");
  bracketLeft.textContent = "(";
  bracketLeft.className = "mr-0.5 text-[11px] font-normal opacity-60";

  const monoText = document.createElement("span");
  monoText.textContent = cluster.monogram;

  const bracketRight = document.createElement("span");
  bracketRight.textContent = ")";
  bracketRight.className = "ml-0.5 text-[11px] font-normal opacity-60";

  medallion.append(bracketLeft, monoText, bracketRight);

  if (cluster.tasks.length > 1) {
    const countPill = document.createElement("span");
    countPill.textContent = String(cluster.tasks.length);
    countPill.className =
      "absolute -right-1.5 -top-1.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-zinc-950 px-1 text-[10px] font-bold text-white ring-1 ring-white/40";
    medallion.appendChild(countPill);
  }

  if (cluster.hasPendingVisit) {
    const pulseDot = document.createElement("span");
    pulseDot.className =
      "absolute -bottom-1 -right-1 h-3 w-3 rounded-full bg-amber-400 ring-2 ring-[#0b1026] animate-pulse";
    medallion.appendChild(pulseDot);
  }

  btn.appendChild(medallion);

  if (distanceMeters !== null) {
    const distBadge = document.createElement("span");
    distBadge.textContent = formatDistance(distanceMeters);
    distBadge.className =
      "mt-1 rounded-full bg-[#0b1026]/95 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-cyan-200 shadow-md ring-1 ring-white/25";
    btn.appendChild(distBadge);
  }

  return btn;
}

function buildUserPositionElement(): HTMLDivElement {
  const wrap = document.createElement("div");
  wrap.setAttribute("aria-label", "Posizione attuale");
  wrap.title = "La tua posizione";
  wrap.className = "relative flex h-6 w-6 items-center justify-center";

  const halo = document.createElement("span");
  halo.className =
    "absolute inset-0 rounded-full bg-cyan-400/35 animate-ping";

  const dot = document.createElement("span");
  dot.className =
    "relative h-3.5 w-3.5 rounded-full border-2 border-white bg-cyan-400 shadow-[0_0_0_1px_rgba(11,16,38,0.6),0_0_12px_#22d3ee]";

  wrap.append(halo, dot);
  return wrap;
}

function getPerspectiveCamera(perspective: MapPerspective): {
  pitch: number;
  bearing: number;
} {
  return perspective === "3d"
    ? { pitch: CAMERA_3D_PITCH, bearing: CAMERA_3D_BEARING }
    : { pitch: 0, bearing: 0 };
}

function fitCameraToMissionData(
  map: MapLibreNamespace.Map,
  maplibregl: typeof MapLibreNamespace,
  clusters: MissionCluster[],
  lastPosition: LastPositionOut | null,
  perspective: MapPerspective
): void {
  const camera = getPerspectiveCamera(perspective);

  if (clusters.length === 1) {
    map.flyTo({
      center: [clusters[0].longitude, clusters[0].latitude],
      zoom: 14,
      ...camera,
      essential: true,
    });
    return;
  }

  if (clusters.length > 1) {
    const bounds = new maplibregl.LngLatBounds();
    for (const c of clusters) {
      bounds.extend([c.longitude, c.latitude]);
    }
    if (!bounds.isEmpty()) {
      map.fitBounds(bounds, { padding: 72, maxZoom: 15, ...camera });
      return;
    }
  }

  if (lastPosition) {
    map.flyTo({
      center: [lastPosition.longitude, lastPosition.latitude],
      zoom: 13,
      ...camera,
      essential: true,
    });
    return;
  }

  map.flyTo({
    center: DEFAULT_CENTER,
    zoom: 6,
    ...camera,
    essential: true,
  });
}

interface MissionBriefCardProps {
  cluster: MissionCluster;
  lastPosition: LastPositionOut | null;
  pendingVisitMap: Map<string, PendingVisitItemOut>;
  onClose: () => void;
  onSelectTask: (task: TaskOut) => void;
}

function MissionBriefCard({
  cluster,
  lastPosition,
  pendingVisitMap,
  onClose,
  onSelectTask,
}: MissionBriefCardProps) {
  const { showToast } = useToast();
  const resolveVisit = useResolveVisit();
  const completeTask = useCompleteTask();
  const createTask = useCreateTask();

  const [completingTaskId, setCompletingTaskId] = useState<string | null>(null);
  const [followupTitle, setFollowupTitle] = useState("");
  const [followupDueDate, setFollowupDueDate] = useState("");
  const [followupStatus, setFollowupStatus] = useState<
    "active" | "waiting_for"
  >("active");
  const [followupPriority, setFollowupPriority] = useState<Priority>(4);
  const [keepLocation, setKeepLocation] = useState(false);

  useEffect(() => {
    setCompletingTaskId(null);
    setFollowupTitle("");
    setFollowupDueDate("");
    setFollowupStatus("active");
    setFollowupPriority(4);
    setKeepLocation(false);
  }, [cluster.key]);

  const distanceMeters = lastPosition
    ? haversineMeters(
        lastPosition.latitude,
        lastPosition.longitude,
        cluster.latitude,
        cluster.longitude
      )
    : null;

  const isBusy =
    resolveVisit.isPending || completeTask.isPending || createTask.isPending;

  const resetFollowup = () => {
    setCompletingTaskId(null);
    setFollowupTitle("");
    setFollowupDueDate("");
    setFollowupStatus("active");
    setFollowupPriority(4);
    setKeepLocation(false);
  };

  const openCompletePanel = (taskId: string) => {
    setCompletingTaskId(taskId);
    setFollowupTitle("");
    setFollowupDueDate("");
    setFollowupStatus("active");
    setFollowupPriority(4);
    setKeepLocation(false);
  };

  const handleCompleteTask = async (task: TaskOut, withFollowup: boolean) => {
    const trimmedTitle = followupTitle.trim();
    if (withFollowup && !trimmedTitle) return;

    const pendingVisit = pendingVisitMap.get(task.id);
    const followupPayload = withFollowup
      ? {
          title: trimmedTitle,
          due_date: followupDueDate || null,
          status: followupStatus,
          priority: followupPriority,
          keep_location: keepLocation,
        }
      : undefined;

    try {
      if (pendingVisit) {
        await resolveVisit.mutateAsync({
          visitId: pendingVisit.visit_id,
          data: {
            action: "complete",
            ...(followupPayload ? { followup: followupPayload } : {}),
          },
        });
      } else {
        await completeTask.mutateAsync(task.id);
        if (followupPayload) {
          await createTask.mutateAsync({
            title: followupPayload.title,
            due_date: followupPayload.due_date,
            status: followupPayload.status,
            priority: followupPayload.priority,
            area_id: task.area_id,
            project_id: task.project_id,
            goal_id: task.goal_id,
            ...(followupPayload.keep_location
              ? copyTaskLocationFields(task)
              : {}),
          });
        }
      }
      resetFollowup();
      showToast(
        withFollowup
          ? "Missione completata e follow-up creato!"
          : "Missione completata!",
        "success"
      );
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore completamento missione",
        "error"
      );
    }
  };

  const navHref = buildNavigationUrl(
    cluster.latitude,
    cluster.longitude,
    cluster.label
  );

  return (
    <section
      role="region"
      aria-label={`Mission Brief ${cluster.label}`}
      className="z-20 flex max-h-[calc(100%-6.5rem)] w-full max-w-sm flex-col overflow-hidden rounded-2xl border border-white/15 bg-[#12162d]/95 text-zinc-100 shadow-2xl backdrop-blur-md"
    >
      <div
        className="h-1 w-full shrink-0"
        style={{
          background: `linear-gradient(90deg, ${cluster.color}, #22d3ee)`,
        }}
      />

      <header className="flex items-start justify-between gap-2.5 border-b border-white/10 px-4 py-3">
        <div className="flex min-w-0 items-start gap-2.5">
          <span
            className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 bg-[#0b1026] text-xs font-black text-white shadow-md"
            style={{
              borderColor: cluster.color,
              boxShadow: `0 0 12px ${cluster.color}66`,
            }}
          >
            ({cluster.monogram})
          </span>
          <div className="min-w-0">
            <h3 className="truncate text-xs font-bold uppercase tracking-wider text-white">
              {cluster.label}
            </h3>
            {cluster.address && (
              <p className="mt-0.5 truncate text-[11px] text-slate-300">
                {cluster.address}
              </p>
            )}
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px] font-semibold">
              {distanceMeters !== null && (
                <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-cyan-300 ring-1 ring-cyan-400/30">
                  {formatDistance(distanceMeters)}
                </span>
              )}
              <span className="rounded bg-white/10 px-1.5 py-0.5 text-slate-200">
                {cluster.radiusMeters} m
              </span>
              <span className="rounded bg-fuchsia-500/20 px-1.5 py-0.5 text-fuchsia-200">
                {cluster.tasks.length}{" "}
                {cluster.tasks.length === 1 ? "missione" : "missioni"}
              </span>
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Chiudi scheda missione"
          className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </header>

      <ul className="flex-1 divide-y divide-white/10 overflow-y-auto px-4 py-2">
        {cluster.tasks.map((task) => {
          const hasPending = pendingVisitMap.has(task.id);
          const isCompleting = completingTaskId === task.id;
          const dueLabel = formatDueDateItalian(task.due_date, task.due_time);

          return (
            <li key={task.id} className="space-y-2.5 py-3">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${PRIORITY_PILL_CLASSES[task.priority]}`}
                  >
                    P{task.priority}
                  </span>
                  {dueLabel && (
                    <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-medium text-slate-200">
                      {dueLabel}
                    </span>
                  )}
                  {hasPending && (
                    <span className="rounded bg-amber-400/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300 ring-1 ring-amber-400/40">
                      Visita rilevata
                    </span>
                  )}
                </div>

                <p className="text-sm font-semibold leading-snug text-white">
                  {task.title}
                </p>

                {task.description && (
                  <p className="line-clamp-2 text-xs text-slate-300">
                    {task.description}
                  </p>
                )}
              </div>

              {!isCompleting ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => openCompletePanel(task.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-500/90 px-2.5 py-1 text-xs font-semibold text-slate-950 transition-colors hover:bg-emerald-400"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Completa
                  </button>
                  <a
                    href={navHref}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg bg-cyan-500/20 px-2.5 py-1 text-xs font-medium text-cyan-200 ring-1 ring-cyan-400/40 transition-colors hover:bg-cyan-500/30"
                  >
                    <Navigation className="h-3.5 w-3.5" />
                    Naviga
                    <ExternalLink className="h-2.5 w-2.5 opacity-70" />
                  </a>
                  <button
                    type="button"
                    onClick={() => onSelectTask(task)}
                    className="rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-xs font-medium text-slate-200 transition-colors hover:bg-white/15"
                  >
                    Dettagli
                  </button>
                </div>
              ) : (
                <div className="space-y-2.5 rounded-xl border border-emerald-400/30 bg-[#0b1026]/90 p-3">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-300">
                      <Sparkles className="h-3.5 w-3.5" />
                      Aggiungi follow-up (opzionale)
                    </span>
                    <button
                      type="button"
                      onClick={resetFollowup}
                      className="text-[11px] text-slate-400 hover:text-white"
                    >
                      Annulla
                    </button>
                  </div>

                  <div>
                    <label
                      htmlFor={`map-followup-title-${task.id}`}
                      className="mb-1 block text-[11px] font-medium text-slate-300"
                    >
                      Titolo follow-up
                    </label>
                    <input
                      id={`map-followup-title-${task.id}`}
                      type="text"
                      value={followupTitle}
                      onChange={(e) => setFollowupTitle(e.target.value)}
                      placeholder="Es. Ricontattare per esito..."
                      className="w-full rounded-lg border border-white/15 bg-[#141a36] px-2.5 py-1.5 text-xs text-white placeholder:text-slate-400 focus:border-cyan-400 focus:outline-none"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label
                        htmlFor={`map-followup-due-${task.id}`}
                        className="mb-1 block text-[11px] font-medium text-slate-300"
                      >
                        Scadenza
                      </label>
                      <input
                        id={`map-followup-due-${task.id}`}
                        type="date"
                        value={followupDueDate}
                        onChange={(e) => setFollowupDueDate(e.target.value)}
                        className="w-full rounded-lg border border-white/15 bg-[#141a36] px-2 py-1 text-xs text-white focus:border-cyan-400 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor={`map-followup-prio-${task.id}`}
                        className="mb-1 block text-[11px] font-medium text-slate-300"
                      >
                        Priorità
                      </label>
                      <select
                        id={`map-followup-prio-${task.id}`}
                        value={followupPriority}
                        onChange={(e) =>
                          setFollowupPriority(Number(e.target.value) as Priority)
                        }
                        className="w-full rounded-lg border border-white/15 bg-[#141a36] px-2 py-1 text-xs text-white focus:border-cyan-400 focus:outline-none"
                      >
                        <option value={1}>P1</option>
                        <option value={2}>P2</option>
                        <option value={3}>P3</option>
                        <option value={4}>P4</option>
                      </select>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="inline-flex rounded-lg bg-white/10 p-0.5 text-[11px]">
                      <button
                        type="button"
                        aria-pressed={followupStatus === "active"}
                        onClick={() => setFollowupStatus("active")}
                        className={`rounded-md px-2 py-0.5 font-medium ${
                          followupStatus === "active"
                            ? "bg-white text-slate-950"
                            : "text-slate-300"
                        }`}
                      >
                        Attiva
                      </button>
                      <button
                        type="button"
                        aria-pressed={followupStatus === "waiting_for"}
                        onClick={() => setFollowupStatus("waiting_for")}
                        className={`rounded-md px-2 py-0.5 font-medium ${
                          followupStatus === "waiting_for"
                            ? "bg-white text-slate-950"
                            : "text-slate-300"
                        }`}
                      >
                        In attesa
                      </button>
                    </div>

                    <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-300">
                      <input
                        type="checkbox"
                        checked={keepLocation}
                        onChange={(e) => setKeepLocation(e.target.checked)}
                        className="h-3.5 w-3.5 rounded border-white/20 bg-transparent"
                      />
                      Mantieni luogo
                    </label>
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-1.5 pt-0.5">
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handleCompleteTask(task, false)}
                      className="rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-white/15 disabled:opacity-50"
                    >
                      Completa senza follow-up
                    </button>
                    <button
                      type="button"
                      disabled={!followupTitle.trim() || isBusy}
                      onClick={() => handleCompleteTask(task, true)}
                      className="rounded-lg bg-emerald-500 px-2.5 py-1 text-[11px] font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-40"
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
  );
}

export function MissionMapView({
  tasks,
  areas: areasProp,
  onSelectTask,
  scopeLabel = "Missioni",
  showTimeframeFilter = false,
  isLoading = false,
}: MissionMapViewProps) {
  const { showToast } = useToast();
  const { data: fetchedAreas = EMPTY_AREAS } = useAreas();
  const areas = areasProp ?? fetchedAreas;

  const { data: pendingVisitsData } = usePendingVisits();
  const { data: locationSettings } = useLocationSettings();
  const importTimeline = useImportTimeline();
  const checkinLocation = useCheckinLocation();

  const [areaFilter, setAreaFilter] = useState<string>("all");
  const [priorityFilter, setPriorityFilter] = useState<Priority | "all">("all");
  const [timeframeFilter, setTimeframeFilter] =
    useState<TimeframeFilter>("all");
  const [onlyPending, setOnlyPending] = useState(false);

  const [selectedClusterKey, setSelectedClusterKey] = useState<string | null>(
    null
  );
  const [unlocatedOpen, setUnlocatedOpen] = useState(false);
  const [placesOpen, setPlacesOpen] = useState(false);
  const [visitModalOpen, setVisitModalOpen] = useState(false);
  const [checkingIn, setCheckingIn] = useState(false);
  const [mapReady, setMapReady] = useState(false);
  const [mapUnavailable, setMapUnavailable] = useState(false);
  const [mapStyleMode, setMapStyleMode] = useState<MapStyleMode>("maps");
  const [perspective, setPerspective] = useState<MapPerspective>("2d");
  const [styleVersion, setStyleVersion] = useState(0);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreNamespace.Map | null>(null);
  const mapLibRef = useRef<typeof MapLibreNamespace | null>(null);
  const mapStyleRef = useRef<MapStyleMode>("maps");
  const perspectiveRef = useRef<MapPerspective>("2d");
  const markersRef = useRef<MapLibreNamespace.Marker[]>([]);
  const userMarkerRef = useRef<MapLibreNamespace.Marker | null>(null);
  const hasInitialFitRef = useRef(false);
  const timelineInputRef = useRef<HTMLInputElement | null>(null);

  const pendingGroups = pendingVisitsData?.groups ?? EMPTY_GROUPS;
  const totalPendingVisits = pendingVisitsData?.total_pending_tasks ?? 0;
  const lastPosition = locationSettings?.last_position ?? null;

  const pendingVisitMap = useMemo(() => {
    const map = new Map<string, PendingVisitItemOut>();
    for (const group of pendingGroups) {
      for (const item of group.visits) {
        map.set(item.task_id, item);
      }
    }
    return map;
  }, [pendingGroups]);

  const scopedTasks = useMemo(() => {
    const todayIso = getTodayISO();
    const upcomingEndIso = addDaysISO(7);

    return tasks.filter((task) => {
      if (task.status === "done" || task.status === "archived") return false;
      if (areaFilter !== "all" && task.area_id !== areaFilter) return false;
      if (priorityFilter !== "all" && task.priority !== priorityFilter) {
        return false;
      }
      if (showTimeframeFilter && timeframeFilter !== "all") {
        if (timeframeFilter === "today") {
          if (!task.due_date || task.due_date > todayIso) return false;
        } else if (timeframeFilter === "upcoming") {
          if (
            !task.due_date ||
            task.due_date < todayIso ||
            task.due_date > upcomingEndIso
          ) {
            return false;
          }
        } else if (timeframeFilter === "unscheduled") {
          if (task.due_date !== null) return false;
        }
      }
      return true;
    });
  }, [tasks, areaFilter, priorityFilter, showTimeframeFilter, timeframeFilter]);

  const unlocatedTasks = useMemo(
    () => scopedTasks.filter((t) => !t.resolved_location),
    [scopedTasks]
  );

  const locatedTasks = useMemo(() => {
    const base = scopedTasks.filter((t) => Boolean(t.resolved_location));
    if (!onlyPending) return base;
    return base.filter((t) => pendingVisitMap.has(t.id));
  }, [scopedTasks, onlyPending, pendingVisitMap]);

  const filteredClusters = useMemo(
    () => groupTasksIntoMissionClusters(locatedTasks, pendingVisitMap),
    [locatedTasks, pendingVisitMap]
  );

  const selectedCluster = useMemo(
    () =>
      filteredClusters.find((c) => c.key === selectedClusterKey) ?? null,
    [filteredClusters, selectedClusterKey]
  );

  const zonesGeoJson = useMemo(
    () => ({
      type: "FeatureCollection" as const,
      features: filteredClusters.map((cluster) => ({
        type: "Feature" as const,
        properties: {
          key: cluster.key,
          color: cluster.color,
          selected: cluster.key === selectedClusterKey,
        },
        geometry: createGeoJsonCircle(
          cluster.longitude,
          cluster.latitude,
          cluster.radiusMeters
        ),
      })),
    }),
    [filteredClusters, selectedClusterKey]
  );

  const handleSelectCluster = useCallback((cluster: MissionCluster) => {
    setSelectedClusterKey(cluster.key);
    const map = mapRef.current;
    if (map) {
      map.flyTo({
        center: [cluster.longitude, cluster.latitude],
        zoom: 14,
        ...getPerspectiveCamera(perspectiveRef.current),
        essential: true,
      });
    }
  }, []);

  const handleRecenter = useCallback(() => {
    if (!mapRef.current || !mapLibRef.current) return;
    fitCameraToMissionData(
      mapRef.current,
      mapLibRef.current,
      filteredClusters,
      lastPosition,
      perspectiveRef.current
    );
  }, [filteredClusters, lastPosition]);

  const handleSelectMapStyle = useCallback((nextStyle: MapStyleMode) => {
    setStoredMapStyleMode(nextStyle);
    if (nextStyle === mapStyleRef.current) return;
    mapStyleRef.current = nextStyle;
    setMapStyleMode(nextStyle);
    const map = mapRef.current;
    if (map && typeof map.setStyle === "function") {
      map.setStyle(getMapStyleUrl(nextStyle));
    }
  }, []);

  const handleTogglePerspective = useCallback(() => {
    const nextPerspective: MapPerspective =
      perspectiveRef.current === "3d" ? "2d" : "3d";
    perspectiveRef.current = nextPerspective;
    setPerspective(nextPerspective);
    setStoredMapPerspective(nextPerspective);

    const map = mapRef.current;
    if (map && typeof map.easeTo === "function") {
      const camera = getPerspectiveCamera(nextPerspective);
      map.easeTo({
        pitch: camera.pitch,
        bearing: camera.bearing,
        duration: CAMERA_EASE_DURATION_MS,
      });
    }
  }, []);

  // Initialize MapLibre GL JS strictly on the client inside useEffect
  useEffect(() => {
    let cancelled = false;
    let instance: MapLibreNamespace.Map | null = null;
    let layerListenersAttached = false;

    const initialStyle = getStoredMapStyleMode();
    const initialPerspective = getStoredMapPerspective();
    mapStyleRef.current = initialStyle;
    perspectiveRef.current = initialPerspective;
    setMapStyleMode(initialStyle);
    setPerspective(initialPerspective);

    async function initMap() {
      try {
        const maplibregl = await import("maplibre-gl");
        if (cancelled || !mapContainerRef.current) return;

        if (typeof maplibregl.setWorkerUrl === "function") {
          maplibregl.setWorkerUrl("/maplibre-gl-worker.js");
        }

        mapLibRef.current = maplibregl;
        const initialCamera = getPerspectiveCamera(perspectiveRef.current);
        instance = new maplibregl.Map({
          container: mapContainerRef.current,
          style: getMapStyleUrl(mapStyleRef.current),
          center: DEFAULT_CENTER,
          zoom: 11,
          pitch: initialCamera.pitch,
          bearing: initialCamera.bearing,
          attributionControl: false,
        });

        instance.addControl(
          new maplibregl.NavigationControl({ showCompass: true }),
          "top-right"
        );

        instance.on("style.load", () => {
          if (!instance || cancelled) return;
          if (mapStyleRef.current === "gta6") {
            applyGta6MapStyle(instance);
          } else {
            applyMaps2dStyle(instance);
          }

          if (!instance.getSource(ZONES_SOURCE_ID)) {
            instance.addSource(ZONES_SOURCE_ID, {
              type: "geojson",
              data: { type: "FeatureCollection", features: [] },
            });
          }
          if (!instance.getLayer(ZONES_FILL_LAYER_ID)) {
            instance.addLayer({
              id: ZONES_FILL_LAYER_ID,
              type: "fill",
              source: ZONES_SOURCE_ID,
              paint: {
                "fill-color": ["get", "color"],
                "fill-opacity": [
                  "case",
                  ["==", ["get", "selected"], true],
                  0.34,
                  0.16,
                ],
              },
            });
          }
          if (!instance.getLayer(ZONES_LINE_LAYER_ID)) {
            instance.addLayer({
              id: ZONES_LINE_LAYER_ID,
              type: "line",
              source: ZONES_SOURCE_ID,
              paint: {
                "line-color": ["get", "color"],
                "line-width": [
                  "case",
                  ["==", ["get", "selected"], true],
                  3,
                  1.75,
                ],
                "line-opacity": [
                  "case",
                  ["==", ["get", "selected"], true],
                  0.98,
                  0.72,
                ],
              },
            });
          }

          if (!layerListenersAttached) {
            layerListenersAttached = true;
            instance.on("click", ZONES_FILL_LAYER_ID, (ev) => {
              const key = ev.features?.[0]?.properties?.key;
              if (typeof key === "string") {
                setSelectedClusterKey(key);
              }
            });
            instance.on("mouseenter", ZONES_FILL_LAYER_ID, () => {
              const canvas =
                typeof instance?.getCanvas === "function"
                  ? instance.getCanvas()
                  : null;
              if (canvas) canvas.style.cursor = "pointer";
            });
            instance.on("mouseleave", ZONES_FILL_LAYER_ID, () => {
              const canvas =
                typeof instance?.getCanvas === "function"
                  ? instance.getCanvas()
                  : null;
              if (canvas) canvas.style.cursor = "";
            });
          }

          setMapReady(true);
          setStyleVersion((v) => v + 1);
        });

        mapRef.current = instance;
      } catch {
        if (!cancelled) {
          setMapUnavailable(true);
        }
      }
    }

    initMap();

    return () => {
      cancelled = true;
      setMapReady(false);
      for (const m of markersRef.current) {
        m.remove();
      }
      markersRef.current = [];
      userMarkerRef.current?.remove();
      userMarkerRef.current = null;
      instance?.remove();
      mapRef.current = null;
    };
  }, []);

  // Sync GeoJSON zones, DOM markers, and user position marker
  useEffect(() => {
    const map = mapRef.current;
    const maplibregl = mapLibRef.current;
    if (!map || !maplibregl || !mapReady) return;

    const source = map.getSource(ZONES_SOURCE_ID) as
      | MapLibreNamespace.GeoJSONSource
      | undefined;
    if (source && typeof source.setData === "function") {
      source.setData(zonesGeoJson);
    }

    for (const oldMarker of markersRef.current) {
      oldMarker.remove();
    }
    markersRef.current = [];

    for (const cluster of filteredClusters) {
      const dist = lastPosition
        ? haversineMeters(
            lastPosition.latitude,
            lastPosition.longitude,
            cluster.latitude,
            cluster.longitude
          )
        : null;
      const el = buildMarkerElement(
        cluster,
        cluster.key === selectedClusterKey,
        dist,
        () => handleSelectCluster(cluster)
      );
      const marker = new maplibregl.Marker({ element: el, anchor: "center" })
        .setLngLat([cluster.longitude, cluster.latitude])
        .addTo(map);
      markersRef.current.push(marker);
    }

    userMarkerRef.current?.remove();
    userMarkerRef.current = null;
    if (lastPosition) {
      const userEl = buildUserPositionElement();
      userMarkerRef.current = new maplibregl.Marker({
        element: userEl,
        anchor: "center",
      })
        .setLngLat([lastPosition.longitude, lastPosition.latitude])
        .addTo(map);
    }

    if (
      !hasInitialFitRef.current &&
      (filteredClusters.length > 0 || lastPosition !== null)
    ) {
      hasInitialFitRef.current = true;
      fitCameraToMissionData(
        map,
        maplibregl,
        filteredClusters,
        lastPosition,
        perspectiveRef.current
      );
    }
  }, [
    filteredClusters,
    zonesGeoJson,
    selectedClusterKey,
    lastPosition,
    mapReady,
    styleVersion,
    handleSelectCluster,
  ]);

  const handleCheckinClick = () => {
    if (
      typeof navigator === "undefined" ||
      !navigator.geolocation ||
      typeof navigator.geolocation.getCurrentPosition !== "function"
    ) {
      showToast("Geolocalizzazione non supportata dal browser", "warning");
      return;
    }

    setCheckingIn(true);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          const res = await checkinLocation.mutateAsync({
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy_meters: Number.isFinite(pos.coords.accuracy)
              ? pos.coords.accuracy
              : null,
          });
          if (mapRef.current) {
            mapRef.current.flyTo({
              center: [pos.coords.longitude, pos.coords.latitude],
              zoom: 14,
              ...getPerspectiveCamera(perspectiveRef.current),
              essential: true,
            });
          }
          if (res.matched_count > 0) {
            showToast(`${res.matched_count} visite rilevate!`, "success");
          } else {
            showToast("Posizione aggiornata", "success");
          }
        } catch (err) {
          showToast(
            err instanceof Error ? err.message : "Errore check-in posizione",
            "error"
          );
        } finally {
          setCheckingIn(false);
        }
      },
      (err) => {
        setCheckingIn(false);
        if (err.code === 1) {
          showToast("Permesso posizione negato dal browser", "warning");
        } else {
          showToast("Impossibile rilevare la posizione attuale", "warning");
        }
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 30_000 }
    );
  };

  const handleTimelineFileChange = async (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    try {
      const jsonText = await readFileAsText(file);
      const res = await importTimeline.mutateAsync({ jsonText, days: 7 });
      showToast(
        `Timeline importata: ${res.pending_created} visite da confermare`,
        "success"
      );
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Errore importazione Timeline.json",
        "error"
      );
    }
  };

  return (
    <div
      data-calendar-wide="true"
      data-testid="mission-map-view"
      className="relative flex h-[calc(100vh-13rem)] min-h-[620px] flex-col overflow-hidden rounded-2xl border border-fuchsia-500/25 bg-[#0b1026] text-zinc-100 shadow-xl"
    >
      {/* Top Tactical Bar */}
      <header className="relative z-20 flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-[#0d132c]/95 px-4 py-2.5 backdrop-blur-md">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-fuchsia-500/40 bg-fuchsia-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-fuchsia-200">
            <Compass className="h-3.5 w-3.5 text-fuchsia-400" />
            {scopeLabel}
          </span>
          <span className="text-xs font-medium tabular-nums text-slate-300">
            {isLoading
              ? "Caricamento radar..."
              : `${filteredClusters.length} ${
                  filteredClusters.length === 1 ? "zona" : "zone"
                } · ${locatedTasks.length} ${
                  locatedTasks.length === 1 ? "missione" : "missioni"
                }`}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {totalPendingVisits > 0 && (
            <button
              type="button"
              onClick={() => setVisitModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/50 bg-amber-500/20 px-3 py-1 text-xs font-semibold text-amber-200 transition-colors hover:bg-amber-500/30"
            >
              <span className="h-2 w-2 rounded-full bg-amber-400 animate-pulse" />
              {totalPendingVisits}{" "}
              {totalPendingVisits === 1 ? "visita" : "visite"} da confermare
            </button>
          )}

          {unlocatedTasks.length > 0 && (
            <button
              type="button"
              aria-pressed={unlocatedOpen}
              onClick={() => setUnlocatedOpen((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                unlocatedOpen
                  ? "border-cyan-400/60 bg-cyan-500/20 text-cyan-200"
                  : "border-white/15 bg-white/5 text-slate-200 hover:bg-white/10"
              }`}
            >
              <ListTodo className="h-3.5 w-3.5 text-cyan-300" />
              {unlocatedTasks.length} senza luogo
            </button>
          )}

          <input
            ref={timelineInputRef}
            type="file"
            accept=".json,application/json"
            aria-label="Importa Timeline JSON"
            className="hidden"
            onChange={handleTimelineFileChange}
          />
          <button
            type="button"
            disabled={importTimeline.isPending}
            onClick={() => timelineInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-xs font-medium text-slate-200 transition-colors hover:bg-white/15 disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5 text-fuchsia-300" />
            {importTimeline.isPending ? "Importo..." : "Importa Timeline"}
          </button>
        </div>
      </header>

      {/* Main Map Canvas & Tactical HUD */}
      <div className="relative flex-1 overflow-hidden">
        <div
          ref={mapContainerRef}
          className={
            mapStyleMode === "maps"
              ? "h-full w-full bg-[#eef2f6]"
              : "h-full w-full bg-[radial-gradient(circle_at_30%_30%,#1a2144_0%,#0b1026_70%)]"
          }
        />

        {mapUnavailable && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="flex items-center gap-2 rounded-xl border border-white/15 bg-[#12162d]/90 px-4 py-2 text-xs text-slate-300">
              <AlertCircle className="h-4 w-4 text-cyan-300" />
              Mappa vettoriale non disponibile; usa la barra zone qui sotto.
            </div>
          </div>
        )}

        {/* Left Vertical Icon Filter HUD */}
        <aside
          aria-label="Filtri mappa"
          className="absolute left-3 top-3 z-10 flex max-h-[calc(100%-5.5rem)] w-fit flex-col gap-2.5 overflow-y-auto rounded-xl border border-white/15 bg-[#0f1535]/90 p-2 shadow-xl backdrop-blur-md"
        >
          {/* Area Filter */}
          <div
            role="group"
            aria-label="Filtra per area"
            className="flex flex-col gap-1 border-b border-white/10 pb-2"
          >
            <button
              type="button"
              aria-label="Tutte le aree"
              aria-pressed={areaFilter === "all"}
              onClick={() => setAreaFilter("all")}
              className={`rounded-lg px-2 py-1 text-[10px] font-bold uppercase tracking-wide transition-colors ${
                areaFilter === "all"
                  ? "bg-fuchsia-500 text-white"
                  : "text-slate-300 hover:bg-white/10"
              }`}
            >
              Tutte
            </button>
            {areas.map((area) => {
              const active = areaFilter === area.id;
              return (
                <button
                  key={area.id}
                  type="button"
                  title={area.name}
                  aria-label={`Area ${area.name}`}
                  aria-pressed={active}
                  onClick={() => setAreaFilter(area.id)}
                  className={`flex items-center justify-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold transition-colors ${
                    active
                      ? "bg-white/20 text-white ring-1 ring-white/40"
                      : "text-slate-300 hover:bg-white/10"
                  }`}
                >
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: area.color || "#38bdf8" }}
                  />
                  <span>{area.name.slice(0, 1).toUpperCase()}</span>
                </button>
              );
            })}
          </div>

          {/* Priority Filter */}
          <div
            role="group"
            aria-label="Filtra per priorità"
            className="flex flex-col gap-1"
          >
            {PRIORITY_FILTER_OPTIONS.map((opt) => {
              const active = priorityFilter === opt.value;
              return (
                <button
                  key={String(opt.value)}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setPriorityFilter(opt.value)}
                  className={`rounded-lg px-2 py-1 text-[10px] font-bold transition-colors ${
                    active
                      ? "bg-cyan-500 text-slate-950"
                      : "text-slate-300 hover:bg-white/10"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          {/* Pending Visits Only Toggle */}
          {totalPendingVisits > 0 && (
            <button
              type="button"
              aria-label="Solo visite pendenti"
              title="Solo visite pendenti"
              aria-pressed={onlyPending}
              onClick={() => setOnlyPending((v) => !v)}
              className={`flex items-center justify-center gap-1 rounded-lg border px-2 py-1 text-[10px] font-semibold transition-colors ${
                onlyPending
                  ? "border-amber-400 bg-amber-400/20 text-amber-200"
                  : "border-white/10 text-slate-300 hover:bg-white/10"
              }`}
            >
              <Crosshair className="h-3 w-3" />
              Visite
            </button>
          )}

          {/* Optional Timeframe Filter (used on /map) */}
          {showTimeframeFilter && (
            <div
              role="group"
              aria-label="Filtra per periodo"
              className="flex flex-col gap-1 border-t border-white/10 pt-2"
            >
              {TIMEFRAME_OPTIONS.map((opt) => {
                const active = timeframeFilter === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setTimeframeFilter(opt.value)}
                    className={`rounded-lg px-2 py-1 text-[10px] font-semibold transition-colors ${
                      active
                        ? "bg-fuchsia-500 text-white"
                        : "text-slate-300 hover:bg-white/10"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          )}
        </aside>

        {/* GTA 6 Mission Brief Card */}
        {selectedCluster && (
          <div className="absolute right-3 top-3 z-20 flex max-h-[calc(100%-4.5rem)] w-[calc(100%-5.5rem)] max-w-sm justify-end">
            <MissionBriefCard
              cluster={selectedCluster}
              lastPosition={lastPosition}
              pendingVisitMap={pendingVisitMap}
              onClose={() => setSelectedClusterKey(null)}
              onSelectTask={onSelectTask}
            />
          </div>
        )}

        {/* Unlocated Tasks Slide-Over Panel */}
        {unlocatedOpen && unlocatedTasks.length > 0 && (
          <aside
            aria-label="Attività senza luogo"
            className="absolute bottom-14 right-3 top-3 z-30 flex w-72 flex-col overflow-hidden rounded-2xl border border-cyan-400/30 bg-[#101530]/95 shadow-2xl backdrop-blur-md"
          >
            <div className="flex items-center justify-between border-b border-white/10 px-3.5 py-2.5">
              <span className="text-xs font-bold uppercase tracking-wider text-cyan-200">
                Senza luogo ({unlocatedTasks.length})
              </span>
              <button
                type="button"
                aria-label="Chiudi attività senza luogo"
                onClick={() => setUnlocatedOpen(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
            <ul className="flex-1 divide-y divide-white/10 overflow-y-auto p-2">
              {unlocatedTasks.map((task) => (
                <li key={task.id}>
                  <button
                    type="button"
                    onClick={() => onSelectTask(task)}
                    className="flex w-full items-start justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors hover:bg-white/10"
                  >
                    <span className="font-medium text-white">
                      {task.title}
                    </span>
                    <span className="shrink-0 rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300">
                      Assegna
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </aside>
        )}

        {/* Accessible Cluster Quick-Select Dock + Bottom-Right Tactical Controls HUD */}
        <div className="pointer-events-none absolute inset-x-3 bottom-3 z-10 flex flex-wrap items-end justify-between gap-2">
          <div
            role="region"
            aria-label="Zone missione"
            className="pointer-events-auto flex max-w-full flex-1 items-center gap-1.5 overflow-x-auto rounded-xl border border-white/15 bg-[#0d132c]/90 p-1.5 backdrop-blur-md"
          >
            {filteredClusters.length === 0 ? (
              <span className="px-2 py-1 text-xs text-slate-400">
                Nessuna missione geolocalizzata con questi filtri.
              </span>
            ) : (
              filteredClusters.map((cluster) => {
                const isSelected = selectedCluster?.key === cluster.key;
                const dist = lastPosition
                  ? haversineMeters(
                      lastPosition.latitude,
                      lastPosition.longitude,
                      cluster.latitude,
                      cluster.longitude
                    )
                  : null;
                return (
                  <button
                    key={cluster.key}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => handleSelectCluster(cluster)}
                    className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-all ${
                      isSelected
                        ? "border-fuchsia-400 bg-fuchsia-500/25 text-white shadow-[0_0_12px_rgba(236,72,153,0.4)]"
                        : "border-white/10 bg-white/5 text-slate-200 hover:bg-white/10"
                    }`}
                  >
                    <span
                      className="inline-flex h-5 w-5 items-center justify-center rounded-full border text-[10px] font-black text-white"
                      style={{ borderColor: cluster.color }}
                    >
                      {cluster.monogram}
                    </span>
                    <span className="max-w-[140px] truncate">
                      {cluster.label}
                    </span>
                    <span className="rounded bg-white/10 px-1 text-[10px] tabular-nums text-slate-200">
                      {cluster.tasks.length}
                    </span>
                    {dist !== null && (
                      <span className="text-[10px] tabular-nums text-cyan-300">
                        {formatDistance(dist)}
                      </span>
                    )}
                    {cluster.hasPendingVisit && (
                      <span
                        title="Visita rilevata"
                        className="h-2 w-2 rounded-full bg-amber-400 animate-pulse"
                      />
                    )}
                  </button>
                );
              })
            )}
          </div>

          <div className="pointer-events-auto flex max-w-full shrink-0 flex-wrap items-center gap-1.5 rounded-xl border border-white/15 bg-[#0d132c]/95 p-1.5 shadow-xl backdrop-blur-md">
            <div
              role="group"
              aria-label="Stile mappa"
              className="inline-flex items-center rounded-lg border border-white/15 bg-white/5 p-0.5"
            >
              <button
                type="button"
                data-testid="map-style-maps"
                aria-pressed={mapStyleMode === "maps"}
                onClick={() => handleSelectMapStyle("maps")}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold transition-colors ${
                  mapStyleMode === "maps"
                    ? "bg-white text-slate-950 shadow-sm"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <MapIcon className="h-3.5 w-3.5" />
                Maps
              </button>
              <button
                type="button"
                data-testid="map-style-gta6"
                aria-pressed={mapStyleMode === "gta6"}
                onClick={() => handleSelectMapStyle("gta6")}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold transition-colors ${
                  mapStyleMode === "gta6"
                    ? "bg-fuchsia-500 text-white shadow-[0_0_10px_rgba(236,72,153,0.45)]"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" />
                GTA 6
              </button>
            </div>

            <button
              type="button"
              data-testid="map-perspective-toggle"
              aria-pressed={perspective === "3d"}
              title={
                perspective === "3d"
                  ? "Vista 3D inclinata (clicca per 2D)"
                  : "Vista 2D piatta (clicca per 3D)"
              }
              onClick={handleTogglePerspective}
              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-bold tabular-nums transition-colors ${
                perspective === "3d"
                  ? "border-cyan-400/60 bg-cyan-500/25 text-cyan-100 shadow-[0_0_10px_rgba(34,211,238,0.3)]"
                  : "border-white/15 bg-white/5 text-slate-200 hover:bg-white/10"
              }`}
            >
              {perspective === "3d" ? "3D" : "2D"}
            </button>

            <span aria-hidden="true" className="mx-0.5 h-4 w-px bg-white/15" />

            <button
              type="button"
              onClick={handleRecenter}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-white/10"
            >
              <Layers className="h-3.5 w-3.5 text-cyan-300" />
              Ricentra
            </button>
            <button
              type="button"
              disabled={checkingIn || checkinLocation.isPending}
              onClick={handleCheckinClick}
              className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500/20 px-2.5 py-1.5 text-xs font-semibold text-cyan-200 ring-1 ring-cyan-400/40 transition-colors hover:bg-cyan-500/30 disabled:opacity-50"
            >
              <LocateFixed className="h-3.5 w-3.5" />
              {checkingIn ? "Rilevo..." : "Verifica posizione"}
            </button>
            <button
              type="button"
              onClick={() => setPlacesOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-fuchsia-500/20 px-2.5 py-1.5 text-xs font-semibold text-fuchsia-200 ring-1 ring-fuchsia-400/40 transition-colors hover:bg-fuchsia-500/30"
            >
              <MapPin className="h-3.5 w-3.5" />
              Luoghi
            </button>
          </div>
        </div>
      </div>

      <PlacesManagerDrawer
        open={placesOpen}
        onClose={() => setPlacesOpen(false)}
      />

      <VisitResolutionModal
        open={visitModalOpen}
        onClose={() => setVisitModalOpen(false)}
        groups={pendingGroups}
      />
    </div>
  );
}
