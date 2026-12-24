"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Check,
  ChevronDown,
  ChevronRight,
  Clock,
  Coffee,
  Headphones,
  Layers,
  List,
  Mic,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Star,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { LeisureAdvisorCard } from "@/components/LeisureAdvisorCard";
import { LeisureDetailDrawer } from "@/components/LeisureDetailDrawer";
import { LeisureProfileModal } from "@/components/LeisureProfileModal";
import { useToast } from "@/components/Providers";
import { QuickAddLeisureBar } from "@/components/QuickAddLeisureBar";
import { api } from "@/lib/api";
import {
  useApproveLeisureItem,
  useLeisureCounts,
  useLeisureItems,
  usePodcastIntegrationsStatus,
  usePodcastShows,
  useRejectLeisureItem,
  useSyncSpotifyPodcasts,
  useUpdateLeisureItem,
} from "@/lib/hooks";
import {
  formatLeisureDate,
  LEISURE_CATEGORIES,
  LEISURE_CATEGORY_META,
  LEISURE_ENERGY_BADGE_CLASSES,
  LEISURE_ENERGY_LABELS,
  LEISURE_ENERGY_OPTIONS,
  LEISURE_SOURCE_BADGE_CLASSES,
  LEISURE_SOURCE_LABELS,
  LEISURE_STATUS_BADGE_CLASSES,
  LEISURE_STATUS_LABELS,
} from "@/lib/leisure";
import type {
  EnergyLevel,
  LeisureCategory,
  LeisureItemOut,
  LeisureQueryParams,
} from "@/lib/types";

type ActiveTab = "active" | "history";
type PodcastViewMode = "list" | "grouped";

interface PodcastShowGroup {
  showKey: string;
  items: LeisureItemOut[];
  inProgressCount: number;
  pausedCount: number;
  toConsumeCount: number;
  completedCount: number;
}

export default function LeisurePage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("active");
  const [selectedCategory, setSelectedCategory] = useState<
    LeisureCategory | "all"
  >("all");
  const [selectedShowTitle, setSelectedShowTitle] = useState("");
  const [podcastViewMode, setPodcastViewMode] =
    useState<PodcastViewMode>("list");
  const [collapsedShows, setCollapsedShows] = useState<Record<string, boolean>>(
    {}
  );
  const [selectedEnergy, setSelectedEnergy] = useState<EnergyLevel | "all">(
    "all"
  );
  const [searchQuery, setSearchQuery] = useState("");
  const [profileModalOpen, setProfileModalOpen] = useState(false);
  const [selectedItem, setSelectedItem] = useState<LeisureItemOut | null>(null);

  const quickAddInputRef = useRef<HTMLInputElement>(null);
  const lazySpotifySyncRef = useRef(false);
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  const updateItem = useUpdateLeisureItem();
  const approveItem = useApproveLeisureItem();
  const rejectItem = useRejectLeisureItem();
  const syncSpotify = useSyncSpotifyPodcasts();

  const isPodcastView = selectedCategory === "podcast";

  useEffect(() => {
    if (lazySpotifySyncRef.current) return;
    lazySpotifySyncRef.current = true;
    let cancelled = false;

    (async () => {
      try {
        const res = await api.syncSpotifyPodcasts(true);
        if (
          !cancelled &&
          res?.synced &&
          (res.created > 0 || res.updated > 0)
        ) {
          queryClient.invalidateQueries({ queryKey: ["leisure"] });
          queryClient.invalidateQueries({ queryKey: ["podcast-shows"] });
          queryClient.invalidateQueries({ queryKey: ["podcast-integrations"] });
        }
      } catch {
        // Silent lazy refresh: never disrupt the page if Spotify isn't connected
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [queryClient]);

  const queryParams: LeisureQueryParams = useMemo(
    () => ({
      view: activeTab,
      ...(selectedCategory !== "all" ? { category: selectedCategory } : {}),
      ...(isPodcastView && selectedShowTitle
        ? { show_title: selectedShowTitle }
        : {}),
      ...(selectedEnergy !== "all" ? { energy_level: selectedEnergy } : {}),
      ...(searchQuery.trim() ? { q: searchQuery.trim() } : {}),
    }),
    [
      activeTab,
      selectedCategory,
      isPodcastView,
      selectedShowTitle,
      selectedEnergy,
      searchQuery,
    ]
  );

  const { data: items = [], isLoading, isError } = useLeisureItems(queryParams);
  const { data: suggestedItems = [] } = useLeisureItems({ view: "suggested" });
  const { data: counts } = useLeisureCounts();
  const { data: podcastShows = [] } = usePodcastShows(activeTab, isPodcastView);
  const { data: podcastIntegrations } =
    usePodcastIntegrationsStatus(isPodcastView);

  const groupedPodcasts = useMemo<PodcastShowGroup[]>(() => {
    if (!isPodcastView || podcastViewMode !== "grouped") return [];
    const byShow = new Map<string, PodcastShowGroup>();
    for (const item of items) {
      const showKey = item.show_title || item.creator || "Senza podcast";
      let group = byShow.get(showKey);
      if (!group) {
        group = {
          showKey,
          items: [],
          inProgressCount: 0,
          pausedCount: 0,
          toConsumeCount: 0,
          completedCount: 0,
        };
        byShow.set(showKey, group);
      }
      group.items.push(item);
      if (item.status === "in_progress") group.inProgressCount += 1;
      else if (item.status === "paused") group.pausedCount += 1;
      else if (item.status === "to_consume") group.toConsumeCount += 1;
      else if (item.status === "completed") group.completedCount += 1;
    }
    return Array.from(byShow.values());
  }, [isPodcastView, podcastViewMode, items]);

  const handleManualSpotifySync = async () => {
    try {
      const res = await syncSpotify.mutateAsync(false);
      if (res.error) {
        showToast(res.error, "error");
        return;
      }
      showToast(
        `Spotify sincronizzato: ${res.created} creati, ${res.updated} aggiornati`,
        "success"
      );
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Impossibile sincronizzare Spotify",
        "error"
      );
    }
  };

  const inProgressItems = useMemo(
    () => items.filter((item) => item.status === "in_progress"),
    [items]
  );
  const pausedItems = useMemo(
    () => items.filter((item) => item.status === "paused"),
    [items]
  );
  const toConsumeItems = useMemo(
    () => items.filter((item) => item.status === "to_consume"),
    [items]
  );

  const handleQuickStatus = async (
    e: React.MouseEvent,
    item: LeisureItemOut,
    status: "in_progress" | "paused" | "completed"
  ) => {
    e.stopPropagation();
    try {
      await updateItem.mutateAsync({ id: item.id, data: { status } });
      showToast(
        status === "completed"
          ? `"${item.title}" completato!`
          : status === "paused"
            ? `"${item.title}" messo in pausa`
            : item.status === "paused"
              ? `"${item.title}" ripreso in In corso!`
              : `"${item.title}" spostato in In corso!`,
        "success"
      );
    } catch {
      showToast("Impossibile aggiornare lo stato", "error");
    }
  };

  const handleApproveSuggested = async (
    e: React.MouseEvent,
    item: LeisureItemOut
  ) => {
    e.stopPropagation();
    try {
      await approveItem.mutateAsync(item.id);
      showToast(`"${item.title}" approvato e aggiunto a Da iniziare!`, "success");
    } catch {
      showToast("Impossibile approvare la proposta", "error");
    }
  };

  const handleRejectSuggested = async (
    e: React.MouseEvent,
    item: LeisureItemOut
  ) => {
    e.stopPropagation();
    try {
      await rejectItem.mutateAsync(item.id);
      showToast(`"${item.title}" scartato`, "info");
    } catch {
      showToast("Impossibile scartare la proposta", "error");
    }
  };

  const handleOpenItemById = async (itemId: string): Promise<boolean> => {
    const found = items.find((i) => i.id === itemId);
    if (found) {
      setSelectedItem(found);
      return true;
    }
    try {
      const fetched = await api.getLeisureItem(itemId);
      setSelectedItem(fetched);
      return true;
    } catch {
      showToast("Elemento non più disponibile nella libreria", "error");
      return false;
    }
  };

  const focusQuickAdd = () => {
    quickAddInputRef.current?.focus();
    if (typeof quickAddInputRef.current?.scrollIntoView === "function") {
      quickAddInputRef.current.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });
    }
  };

  const renderLeisureCard = (
    item: LeisureItemOut,
    variant: "in_progress" | "paused" | "to_consume" | "history"
  ) => {
    const catMeta = LEISURE_CATEGORY_META[item.category];
    const CatIcon = catMeta.icon;

    return (
      <article
        key={item.id}
        onClick={() => setSelectedItem(item)}
        className={`group cursor-pointer rounded-xl border bg-white p-3.5 shadow-[0_1px_2px_rgba(0,0,0,0.03)] transition-all hover:border-zinc-300 ${
          variant === "in_progress"
            ? "border-amber-200/90 bg-gradient-to-r from-amber-50/30 via-white to-white"
            : variant === "paused"
              ? "border-sky-200/90 bg-gradient-to-r from-sky-50/30 via-white to-white"
              : "border-zinc-200"
        }`}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1 space-y-1.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${catMeta.badgeClass}`}
              >
                <CatIcon className="h-3 w-3" />
                {catMeta.singularLabel}
              </span>

              {item.show_title && (
                <span className="inline-flex items-center gap-1 rounded-full border border-fuchsia-200 bg-fuchsia-50/80 px-2 py-0.5 text-[11px] font-medium text-fuchsia-800">
                  <Mic className="h-3 w-3" />
                  {item.show_title}
                </span>
              )}

              {item.source && item.source !== "manual" && (
                <span
                  className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                    LEISURE_SOURCE_BADGE_CLASSES[item.source]
                  }`}
                >
                  {LEISURE_SOURCE_LABELS[item.source]}
                </span>
              )}

              {variant === "history" && (
                <span
                  className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                    LEISURE_STATUS_BADGE_CLASSES[item.status]
                  }`}
                >
                  {LEISURE_STATUS_LABELS[item.status]}
                </span>
              )}

              {item.energy_level && (
                <span
                  className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                    LEISURE_ENERGY_BADGE_CLASSES[item.energy_level]
                  }`}
                >
                  {LEISURE_ENERGY_LABELS[item.energy_level]}
                </span>
              )}

              {item.estimated_minutes && (
                <span className="inline-flex items-center gap-0.5 rounded bg-zinc-100 px-1.5 py-0.5 text-[11px] text-zinc-600">
                  <Clock className="h-3 w-3" />~{item.estimated_minutes}m
                </span>
              )}

              {variant === "history" && item.rating !== null && (
                <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                  <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
                  {item.rating}/5
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-baseline gap-2">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedItem(item);
                }}
                className="text-left text-sm font-semibold text-zinc-900 hover:underline"
              >
                {item.title}
              </button>
              {item.creator && item.creator !== item.show_title && (
                <span className="text-xs text-zinc-500">· {item.creator}</span>
              )}
            </div>

            {(variant === "in_progress" || variant === "paused") &&
              item.progress_note && (
                <p
                  className={`inline-block rounded-md px-2 py-0.5 text-xs font-medium ${
                    variant === "paused"
                      ? "bg-sky-50 text-sky-900"
                      : "bg-amber-50 text-amber-900"
                  }`}
                >
                  {item.progress_note}
                </p>
              )}

            {variant === "history" && item.notes && (
              <p className="line-clamp-2 text-xs text-zinc-600">{item.notes}</p>
            )}

            <div className="flex flex-wrap items-center gap-1.5">
              {item.tags.map((tag) => (
                <span
                  key={tag}
                  className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600"
                >
                  #{tag}
                </span>
              ))}
              {variant === "history" && (
                <span className="text-[11px] text-zinc-400">
                  {formatLeisureDate(item.completed_at ?? item.updated_at)}
                </span>
              )}
            </div>
          </div>

          {variant === "in_progress" && (
            <div className="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                disabled={updateItem.isPending}
                onClick={(e) => handleQuickStatus(e, item, "paused")}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1.5 text-xs font-medium text-sky-800 hover:bg-sky-100 disabled:opacity-40"
              >
                <Pause className="h-3.5 w-3.5" />
                Pausa
              </button>
              <button
                type="button"
                disabled={updateItem.isPending}
                onClick={(e) => handleQuickStatus(e, item, "completed")}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100 disabled:opacity-40"
              >
                <Check className="h-3.5 w-3.5" />
                Completa
              </button>
            </div>
          )}

          {variant === "paused" && (
            <button
              type="button"
              disabled={updateItem.isPending}
              onClick={(e) => handleQuickStatus(e, item, "in_progress")}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1.5 text-xs font-medium text-sky-800 hover:bg-sky-100 disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5" />
              Riprendi
            </button>
          )}

          {variant === "to_consume" && (
            <button
              type="button"
              disabled={updateItem.isPending}
              onClick={(e) => handleQuickStatus(e, item, "in_progress")}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-900 hover:text-white disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5" />
              Inizia
            </button>
          )}
        </div>
      </article>
    );
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <Coffee className="h-6 w-6 text-amber-600" />
            <h1 className="text-2xl font-bold tracking-tight text-zinc-900">
              Tempo libero
            </h1>
          </div>
          <p className="mt-1 text-sm text-zinc-500">
            La tua libreria personale di libri, film, serie, video, corsi,
            podcast e giochi.
          </p>

          <div
            aria-label="Statistiche tempo libero"
            className="mt-3 flex flex-wrap items-center gap-2 text-xs"
          >
            {(counts?.suggested ?? 0) > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-200 bg-violet-50 px-2.5 py-1 font-medium text-violet-800">
                Da approvare
                <strong className="tabular-nums">
                  {counts?.suggested ?? 0}
                </strong>
              </span>
            )}
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 font-medium text-amber-800">
              In corso
              <strong className="tabular-nums">
                {counts?.in_progress ?? 0}
              </strong>
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-2.5 py-1 font-medium text-sky-800">
              In pausa
              <strong className="tabular-nums">{counts?.paused ?? 0}</strong>
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-2.5 py-1 font-medium text-zinc-700">
              Da iniziare
              <strong className="tabular-nums">
                {counts?.to_consume ?? 0}
              </strong>
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-medium text-emerald-800">
              Completati
              <strong className="tabular-nums">
                {counts?.completed ?? 0}
              </strong>
            </span>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => setProfileModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
          >
            <Sparkles className="h-3.5 w-3.5 text-violet-600" />
            I miei gusti
          </button>
          <button
            type="button"
            onClick={focusQuickAdd}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800"
          >
            <Plus className="h-3.5 w-3.5" />
            Aggiungi
          </button>
        </div>
      </div>

      {/* Proposte AI da approvare */}
      {suggestedItems.length > 0 && (
        <section
          aria-label="Proposte da approvare"
          className="rounded-2xl border border-violet-200 bg-violet-50/60 p-4 space-y-3"
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-violet-600" />
              <h2 className="text-sm font-semibold text-violet-950">
                Proposte da approvare ({suggestedItems.length})
              </h2>
            </div>
            <span className="text-[11px] text-violet-700">
              Suggerite dai tuoi chatbot esterni
            </span>
          </div>

          <div className="space-y-2">
            {suggestedItems.map((item) => {
              const meta = LEISURE_CATEGORY_META[item.category];
              const Icon = meta.icon;
              return (
                <article
                  key={item.id}
                  onClick={() => setSelectedItem(item)}
                  className="cursor-pointer rounded-xl border border-violet-200/80 bg-white p-3.5 shadow-2xs transition-colors hover:border-violet-300"
                >
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${meta.badgeClass}`}
                        >
                          <Icon className="h-3 w-3" />
                          {meta.singularLabel}
                        </span>
                        <span className="inline-flex items-center rounded-full border border-violet-200 bg-violet-50 px-2 py-0.5 text-[10px] font-medium text-violet-800">
                          Da approvare
                        </span>
                        {item.estimated_minutes && (
                          <span className="inline-flex items-center gap-0.5 text-[11px] text-zinc-500">
                            <Clock className="h-3 w-3" />
                            {item.estimated_minutes}m
                          </span>
                        )}
                      </div>

                      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedItem(item);
                          }}
                          className="text-left text-sm font-semibold text-zinc-900 hover:underline"
                        >
                          {item.title}
                        </button>
                        {item.creator && (
                          <span className="text-xs text-zinc-500">
                            · {item.creator}
                          </span>
                        )}
                      </div>

                      {item.notes && (
                        <p className="line-clamp-2 text-xs text-zinc-600">
                          {item.notes}
                        </p>
                      )}

                      {item.tags.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5">
                          {item.tags.map((tag) => (
                            <span
                              key={tag}
                              className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600"
                            >
                              #{tag}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        disabled={approveItem.isPending || rejectItem.isPending}
                        onClick={(e) => handleApproveSuggested(e, item)}
                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100 disabled:opacity-40"
                      >
                        <ThumbsUp className="h-3.5 w-3.5" />
                        Approva
                      </button>
                      <button
                        type="button"
                        disabled={approveItem.isPending || rejectItem.isPending}
                        onClick={(e) => handleRejectSuggested(e, item)}
                        className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-600 hover:bg-red-50 hover:border-red-200 hover:text-red-700 disabled:opacity-40"
                      >
                        <ThumbsDown className="h-3.5 w-3.5" />
                        Scarta
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Evening AI Advisor */}
      <LeisureAdvisorCard onOpenItem={handleOpenItemById} />

      {/* Quick Add */}
      <QuickAddLeisureBar inputRef={quickAddInputRef} />

      {/* Tabs & Shared Filter Bar */}
      <div className="space-y-3">
        <div
          role="tablist"
          aria-label="Sezioni tempo libero"
          className="inline-flex rounded-lg border border-zinc-200 bg-white p-0.5 text-xs"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "active"}
            onClick={() => {
              setActiveTab("active");
              setSelectedShowTitle("");
            }}
            className={`rounded-md px-3.5 py-1.5 font-medium transition-colors ${
              activeTab === "active"
                ? "bg-zinc-900 text-white"
                : "text-zinc-600 hover:bg-zinc-100"
            }`}
          >
            In corso &amp; Da fare
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "history"}
            onClick={() => {
              setActiveTab("history");
              setSelectedShowTitle("");
            }}
            className={`rounded-md px-3.5 py-1.5 font-medium transition-colors ${
              activeTab === "history"
                ? "bg-zinc-900 text-white"
                : "text-zinc-600 hover:bg-zinc-100"
            }`}
          >
            Storico
          </button>
        </div>

        <div
          role="region"
          aria-label="Filtri tempo libero"
          className="space-y-2.5 rounded-xl border border-zinc-200 bg-white p-3 shadow-xs"
        >
          {/* Category Pills */}
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              aria-pressed={selectedCategory === "all"}
              onClick={() => {
                setSelectedCategory("all");
                setSelectedShowTitle("");
              }}
              className={`rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
                selectedCategory === "all"
                  ? "border-zinc-900 bg-zinc-900 text-white"
                  : "border-zinc-200 bg-zinc-50 text-zinc-700 hover:bg-zinc-100"
              }`}
            >
              Tutti
            </button>
            {LEISURE_CATEGORIES.map((cat) => {
              const meta = LEISURE_CATEGORY_META[cat];
              const Icon = meta.icon;
              const active = selectedCategory === cat;
              const catCount =
                activeTab === "active"
                  ? counts?.by_category?.[cat] ?? 0
                  : counts?.completed_by_category?.[cat] ?? 0;

              return (
                <button
                  key={cat}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    const next = selectedCategory === cat ? "all" : cat;
                    setSelectedCategory(next);
                    if (next !== "podcast") {
                      setSelectedShowTitle("");
                    }
                  }}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "border-zinc-900 bg-zinc-900 text-white"
                      : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 ${
                      active ? "text-white" : meta.iconClass
                    }`}
                  />
                  <span>{meta.label}</span>
                  {catCount > 0 && (
                    <span
                      className={`tabular-nums text-[10px] ${
                        active ? "text-zinc-200" : "text-zinc-400"
                      }`}
                    >
                      {catCount}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {/* Podcast Toolbar (only when Podcast category is selected) */}
          {isPodcastView && (
            <div
              role="region"
              aria-label="Strumenti podcast"
              className="flex flex-wrap items-center justify-between gap-2.5 rounded-lg border border-fuchsia-200/80 bg-fuchsia-50/40 px-3 py-2 text-xs"
            >
              <div className="flex flex-wrap items-center gap-2">
                <label
                  htmlFor="podcast-show-filter"
                  className="inline-flex items-center gap-1 font-medium text-fuchsia-900"
                >
                  <Headphones className="h-3.5 w-3.5 text-fuchsia-600" />
                  Podcast:
                </label>
                <select
                  id="podcast-show-filter"
                  aria-label="Filtra per podcast"
                  value={selectedShowTitle}
                  onChange={(e) => setSelectedShowTitle(e.target.value)}
                  className="rounded-lg border border-fuchsia-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 focus:border-fuchsia-400 focus:outline-none"
                >
                  <option value="">Tutti i podcast</option>
                  {podcastShows.map((show) => (
                    <option key={show.show_title} value={show.show_title}>
                      {show.show_title} ({show.total_count})
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div
                  role="group"
                  aria-label="Vista podcast"
                  className="inline-flex rounded-lg border border-zinc-200 bg-white p-0.5"
                >
                  <button
                    type="button"
                    aria-pressed={podcastViewMode === "list"}
                    onClick={() => setPodcastViewMode("list")}
                    className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                      podcastViewMode === "list"
                        ? "bg-zinc-900 text-white"
                        : "text-zinc-600 hover:bg-zinc-100"
                    }`}
                  >
                    <List className="h-3.5 w-3.5" />
                    Elenco
                  </button>
                  <button
                    type="button"
                    aria-pressed={podcastViewMode === "grouped"}
                    onClick={() => setPodcastViewMode("grouped")}
                    className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                      podcastViewMode === "grouped"
                        ? "bg-zinc-900 text-white"
                        : "text-zinc-600 hover:bg-zinc-100"
                    }`}
                  >
                    <Layers className="h-3.5 w-3.5" />
                    Raggruppati per Podcast
                  </button>
                </div>

                {podcastIntegrations?.spotify.connected && (
                  <button
                    type="button"
                    onClick={handleManualSpotifySync}
                    disabled={syncSpotify.isPending}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${
                        syncSpotify.isPending ? "animate-spin" : ""
                      }`}
                    />
                    Sincronizza Spotify
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Energy & Search */}
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <span className="mr-1 text-zinc-500">Energia:</span>
              <button
                type="button"
                aria-pressed={selectedEnergy === "all"}
                onClick={() => setSelectedEnergy("all")}
                className={`rounded-md border px-2 py-1 font-medium transition-colors ${
                  selectedEnergy === "all"
                    ? "border-zinc-900 bg-zinc-900 text-white"
                    : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                }`}
              >
                Tutte
              </button>
              {LEISURE_ENERGY_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={selectedEnergy === opt.value}
                  onClick={() =>
                    setSelectedEnergy((prev) =>
                      prev === opt.value ? "all" : opt.value
                    )
                  }
                  className={`rounded-md border px-2 py-1 font-medium transition-colors ${
                    selectedEnergy === opt.value
                      ? "border-zinc-900 bg-zinc-900 text-white"
                      : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="relative sm:w-64">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Cerca titolo, autore o tag..."
                aria-label="Cerca nel tempo libero"
                className="w-full rounded-lg border border-zinc-200 bg-zinc-50/70 py-1.5 pl-8 pr-3 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:bg-white focus:outline-none"
              />
            </div>
          </div>
        </div>
      </div>

      {/* Main Content */}
      {isLoading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-20 animate-pulse rounded-xl bg-zinc-200/60"
            />
          ))}
        </div>
      ) : isError ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Impossibile caricare gli elementi del tempo libero. Verifica che il
          backend sia attivo.
        </div>
      ) : isPodcastView && podcastViewMode === "grouped" ? (
        <section
          role="region"
          aria-label="Podcast raggruppati per show"
          className="space-y-3"
        >
          {groupedPodcasts.length === 0 ? (
            <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 px-6 py-12 text-center">
              <p className="text-sm text-zinc-500">
                Nessun episodio podcast trovato per i filtri selezionati.
              </p>
            </div>
          ) : (
            groupedPodcasts.map((group, idx) => {
              const defaultExpanded = groupedPodcasts.length <= 4 || idx < 3;
              const isExpanded =
                collapsedShows[group.showKey] !== undefined
                  ? !collapsedShows[group.showKey]
                  : defaultExpanded;

              return (
                <div
                  key={group.showKey}
                  className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-xs"
                >
                  <button
                    type="button"
                    aria-expanded={isExpanded}
                    onClick={() =>
                      setCollapsedShows((prev) => ({
                        ...prev,
                        [group.showKey]: isExpanded,
                      }))
                    }
                    className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-zinc-50/80"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      {isExpanded ? (
                        <ChevronDown className="h-4 w-4 shrink-0 text-zinc-400" />
                      ) : (
                        <ChevronRight className="h-4 w-4 shrink-0 text-zinc-400" />
                      )}
                      <Headphones className="h-4 w-4 shrink-0 text-fuchsia-600" />
                      <span className="truncate text-sm font-semibold text-zinc-900">
                        {group.showKey}
                      </span>
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-1.5 text-[11px]">
                      {group.inProgressCount > 0 && (
                        <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 font-medium tabular-nums text-amber-800">
                          {group.inProgressCount} in corso
                        </span>
                      )}
                      {group.completedCount > 0 && (
                        <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-medium tabular-nums text-emerald-800">
                          {group.completedCount} completati
                        </span>
                      )}
                      <span className="rounded-full bg-zinc-100 px-2 py-0.5 font-medium tabular-nums text-zinc-600">
                        {group.items.length}{" "}
                        {group.items.length === 1 ? "episodio" : "episodi"}
                      </span>
                    </div>
                  </button>

                  {isExpanded && (
                    <div className="space-y-2 border-t border-zinc-100 bg-zinc-50/40 p-3">
                      {group.items.map((item) => {
                        const cardVariant =
                          activeTab === "history"
                            ? "history"
                            : item.status === "in_progress"
                              ? "in_progress"
                              : item.status === "paused"
                                ? "paused"
                                : "to_consume";
                        return renderLeisureCard(item, cardVariant);
                      })}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </section>
      ) : activeTab === "active" ? (
        <div className="space-y-6">
          {inProgressItems.length > 0 && (
            <section aria-label="In corso" className="space-y-2.5">
              <div className="flex items-center gap-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-700">
                  In corso
                </h2>
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-amber-800">
                  {inProgressItems.length}
                </span>
              </div>
              <div className="space-y-2.5">
                {inProgressItems.map((item) =>
                  renderLeisureCard(item, "in_progress")
                )}
              </div>
            </section>
          )}

          {pausedItems.length > 0 && (
            <section aria-label="In pausa" className="space-y-2.5">
              <div className="flex items-center gap-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-sky-700">
                  In pausa
                </h2>
                <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-sky-800">
                  {pausedItems.length}
                </span>
              </div>
              <div className="space-y-2.5">
                {pausedItems.map((item) => renderLeisureCard(item, "paused"))}
              </div>
            </section>
          )}

          <section aria-label="Da iniziare" className="space-y-2.5">
            <div className="flex items-center gap-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Da iniziare
              </h2>
              <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-zinc-700">
                {toConsumeItems.length}
              </span>
            </div>

            {toConsumeItems.length === 0 ? (
              inProgressItems.length === 0 && pausedItems.length === 0 ? (
                <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 px-6 py-12 text-center">
                  <p className="text-sm text-zinc-500">
                    Nessun elemento attivo trovato. Aggiungine uno qui sopra o
                    chiedi all&apos;Evening AI Advisor!
                  </p>
                </div>
              ) : (
                <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 px-6 py-6 text-center">
                  <p className="text-xs text-zinc-500">
                    Nessun elemento in attesa nella coda Da iniziare.
                  </p>
                </div>
              )
            ) : (
              <div className="space-y-2.5">
                {toConsumeItems.map((item) =>
                  renderLeisureCard(item, "to_consume")
                )}
              </div>
            )}
          </section>
        </div>
      ) : (
        <div className="space-y-4">
          {counts && (
            <div
              aria-label="Riepilogo completati per categoria"
              className="flex flex-wrap items-center gap-2 rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-xs"
            >
              <span className="font-medium text-zinc-600">
                Completati per categoria:
              </span>
              {LEISURE_CATEGORIES.map((cat) => {
                const count = counts.completed_by_category?.[cat] ?? 0;
                const meta = LEISURE_CATEGORY_META[cat];
                return (
                  <span
                    key={cat}
                    className="inline-flex items-center gap-1 rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] text-zinc-700"
                  >
                    <span>{meta.label}:</span>
                    <strong className="tabular-nums">{count}</strong>
                  </span>
                );
              })}
            </div>
          )}

          {items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-zinc-200 bg-white/60 px-6 py-12 text-center">
              <p className="text-sm text-zinc-500">
                Nessun elemento nello storico per i filtri selezionati.
              </p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {items.map((item) => renderLeisureCard(item, "history"))}
            </div>
          )}
        </div>
      )}

      <LeisureProfileModal
        isOpen={profileModalOpen}
        onClose={() => setProfileModalOpen(false)}
      />

      <LeisureDetailDrawer
        item={selectedItem}
        onClose={() => setSelectedItem(null)}
        onItemUpdated={(updated) => setSelectedItem(updated)}
      />
    </div>
  );
}
