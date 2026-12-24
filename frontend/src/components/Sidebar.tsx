"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen,
  Briefcase,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Coffee,
  Flame,
  Folder,
  GraduationCap,
  Home,
  Hourglass,
  Inbox,
  ListChecks,
  MapPin,
  Plus,
  Settings,
  Sparkles,
  Sun,
  Target,
  Wand2,
  X,
} from "lucide-react";
import { extensions } from "@/lib/extensions";
import {
  useAreas,
  useHabitsToday,
  useLeisureCounts,
  useTaskCounts,
} from "@/lib/hooks";
import type { AreaWithProjects, ProjectNode } from "@/lib/types";
import { ProjectModal } from "./ProjectModal";
import { useAiChat, useQuickAddModal } from "./Providers";

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const EMPTY_AREAS: AreaWithProjects[] = [];

function AreaIcon({ slug }: { slug: string }) {
  if (slug === "home") return <Home className="h-4 w-4 text-emerald-600" />;
  if (slug === "lavoro") return <Briefcase className="h-4 w-4 text-blue-600" />;
  if (slug === "studio") return <GraduationCap className="h-4 w-4 text-purple-600" />;
  return <Folder className="h-4 w-4 text-zinc-500" />;
}

function ProjectTreeItem({
  project,
  depth = 0,
  pathname,
  onNavigate,
  onAddSubproject,
}: {
  project: ProjectNode;
  depth?: number;
  pathname: string;
  onNavigate: () => void;
  onAddSubproject: (areaId: string, parentId: string) => void;
}) {
  const [expanded, setExpanded] = useState(true);
  if (project.is_archived) return null;

  const href = `/projects/${project.id}`;
  const isActive = pathname === href;
  const hasChildren = project.subprojects && project.subprojects.some((s) => !s.is_archived);

  return (
    <div>
      <div
        className={`group flex items-center justify-between rounded-lg pr-1.5 text-sm transition-colors ${
          isActive
            ? "bg-zinc-900/5 font-medium text-zinc-900"
            : "text-zinc-600 hover:bg-zinc-100/80 hover:text-zinc-900"
        }`}
        style={{ paddingLeft: `${12 + depth * 14}px` }}
      >
        <div className="flex min-w-0 flex-1 items-center gap-1.5 py-1.5">
          {hasChildren ? (
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              aria-label={expanded ? "Comprimi sottoprogetti" : "Espandi sottoprogetti"}
              className="rounded p-0.5 text-zinc-400 hover:bg-zinc-200/60"
            >
              {expanded ? (
                <ChevronDown className="h-3 w-3" />
              ) : (
                <ChevronRight className="h-3 w-3" />
              )}
            </button>
          ) : (
            <span
              className="ml-1 mr-1 h-2 w-2 shrink-0 rounded-full"
              style={{ backgroundColor: project.color || "#a1a1aa" }}
            />
          )}
          <Link
            href={href}
            onClick={onNavigate}
            className="truncate text-[13px]"
          >
            {project.name}
          </Link>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onAddSubproject(project.area_id, project.id)}
            title="Nuovo sottoprogetto"
            aria-label={`Nuovo sottoprogetto in ${project.name}`}
            className="hidden rounded p-0.5 text-zinc-400 hover:bg-zinc-200/70 hover:text-zinc-700 group-hover:inline-flex"
          >
            <Plus className="h-3 w-3" />
          </button>
          {project.task_count > 0 && (
            <span className="px-1 text-[11px] tabular-nums text-zinc-400">
              {project.task_count}
            </span>
          )}
        </div>
      </div>

      {hasChildren && expanded && (
        <div>
          {project.subprojects.map((sub) => (
            <ProjectTreeItem
              key={sub.id}
              project={sub}
              depth={depth + 1}
              pathname={pathname}
              onNavigate={onNavigate}
              onAddSubproject={onAddSubproject}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export function Sidebar({ mobileOpen, onCloseMobile }: SidebarProps) {
  const pathname = usePathname();
  const { openModal } = useQuickAddModal();
  const { openChat } = useAiChat();
  const { data: counts } = useTaskCounts();
  const { data: leisureCounts } = useLeisureCounts();
  const { data: habitsToday } = useHabitsToday();
  const { data: areas = EMPTY_AREAS } = useAreas();

  const [expandedAreas, setExpandedAreas] = useState<Record<string, boolean>>({});
  const [projectModalState, setProjectModalState] = useState<{
    open: boolean;
    areaId?: string;
    parentId?: string | null;
  }>({ open: false });

  const toggleArea = (id: string) => {
    setExpandedAreas((prev) => ({ ...prev, [id]: !(prev[id] ?? true) }));
  };

  const navItems = [
    {
      href: "/inbox",
      label: "In arrivo",
      icon: Inbox,
      iconColor: "text-blue-600",
      count: counts?.inbox ?? 0,
    },
    {
      href: "/today",
      label: "Oggi",
      icon: Sun,
      iconColor: "text-emerald-600",
      count: counts?.today ?? 0,
      overdue: counts?.overdue ?? 0,
    },
    {
      href: "/upcoming",
      label: "Prossimi 7 giorni",
      icon: CalendarDays,
      iconColor: "text-indigo-600",
      count: counts?.upcoming ?? 0,
    },
    {
      href: "/map",
      label: "Mappa",
      icon: MapPin,
      iconColor: "text-fuchsia-600",
      count: counts?.geolocated_open ?? 0,
      pendingVisits: counts?.pending_visits ?? 0,
    },
    {
      href: "/waiting",
      label: "In attesa",
      icon: Hourglass,
      iconColor: "text-amber-600",
      count: counts?.waiting_for ?? 0,
    },
    {
      href: "/someday",
      label: "Someday Maybe",
      icon: Sparkles,
      iconColor: "text-purple-600",
      count: counts?.someday_maybe ?? 0,
    },
    {
      href: "/completed",
      label: "Completate",
      icon: CheckCircle2,
      iconColor: "text-zinc-500",
      count: 0,
    },
  ];

  const sidebarContent = (
    <div className="flex h-full flex-col bg-zinc-50/90 px-3 py-4">
      {/* Brand + Mobile Close */}
      <div className="mb-3 flex items-center justify-between px-2">
        <Link
          href="/today"
          onClick={onCloseMobile}
          className="flex items-center gap-2 text-sm font-semibold tracking-tight text-zinc-900"
        >
          <img
            src="/itera-icon.png"
            alt="Itera"
            className="h-6 w-6 rounded-lg object-contain"
          />
          Itera
        </Link>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Chiudi menu"
          className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-200/70 lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Prominent Quick Add CTA */}
      <button
        type="button"
        onClick={() => {
          onCloseMobile();
          openModal();
        }}
        className="mb-4 flex w-full items-center justify-between rounded-xl bg-zinc-900 px-3 py-2 text-sm font-medium text-white shadow-xs transition-colors hover:bg-zinc-800"
      >
        <span className="flex items-center gap-2">
          <Plus className="h-4 w-4" />
          Aggiungi attività
        </span>
        <kbd className="rounded bg-white/15 px-1.5 py-0.5 font-sans text-[10px] font-medium text-zinc-200">
          Q
        </kbd>
      </button>

      {/* Scrollable Nav */}
      <div className="sidebar-scrollbar flex-1 space-y-6 overflow-y-auto pr-1">
        {/* GTD Smart Views */}
        <nav aria-label="Viste GTD" className="space-y-0.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onCloseMobile}
                className={`flex items-center justify-between rounded-lg px-2.5 py-1.5 text-[13px] transition-colors ${
                  active
                    ? "bg-zinc-900/5 font-semibold text-zinc-900"
                    : "text-zinc-600 hover:bg-zinc-200/50 hover:text-zinc-900"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className={`h-4 w-4 ${item.iconColor}`} />
                  {item.label}
                </span>
                <span className="flex items-center gap-1.5">
                  {item.overdue && item.overdue > 0 ? (
                    <span
                      title="Attività scadute"
                      className="rounded-full bg-red-100 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-red-700"
                    >
                      {item.overdue} scad.
                    </span>
                  ) : null}
                  {item.pendingVisits && item.pendingVisits > 0 ? (
                    <span
                      title="Visite da confermare"
                      aria-label={`${item.pendingVisits} visite da confermare`}
                      className="rounded-full bg-fuchsia-100 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-fuchsia-700 animate-pulse"
                    >
                      {item.pendingVisits}
                    </span>
                  ) : item.count > 0 ? (
                    <span className="text-[11px] font-medium tabular-nums text-zinc-400">
                      {item.count}
                    </span>
                  ) : null}
                </span>
              </Link>
            );
          })}
        </nav>

        {/* Areas & Projects Tree */}
        <div>
          <div className="mb-1.5 flex items-center justify-between px-2.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
              Aree & Progetti
            </span>
            <button
              type="button"
              onClick={() =>
                setProjectModalState({
                  open: true,
                  areaId: areas[0]?.id,
                  parentId: null,
                })
              }
              title="Nuovo progetto"
              aria-label="Nuovo progetto"
              className="rounded p-0.5 text-zinc-400 hover:bg-zinc-200/70 hover:text-zinc-700"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="space-y-1">
            {areas.map((area) => {
              const isExpanded = expandedAreas[area.id] ?? true;
              const areaHref = `/areas/${area.slug}`;
              const isAreaActive = pathname === areaHref;

              return (
                <div key={area.id}>
                  <div
                    className={`group flex items-center justify-between rounded-lg px-2 py-1.5 text-[13px] transition-colors ${
                      isAreaActive
                        ? "bg-zinc-900/5 font-semibold text-zinc-900"
                        : "text-zinc-700 hover:bg-zinc-200/50"
                    }`}
                  >
                    <div className="flex min-w-0 flex-1 items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => toggleArea(area.id)}
                        aria-label={isExpanded ? `Comprimi ${area.name}` : `Espandi ${area.name}`}
                        className="rounded p-0.5 text-zinc-400 hover:bg-zinc-200/70"
                      >
                        {isExpanded ? (
                          <ChevronDown className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5" />
                        )}
                      </button>
                      <Link
                        href={areaHref}
                        onClick={onCloseMobile}
                        className="flex min-w-0 flex-1 items-center gap-2 truncate font-medium"
                      >
                        <AreaIcon slug={area.slug} />
                        <span className="truncate">{area.name}</span>
                      </Link>
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() =>
                          setProjectModalState({
                            open: true,
                            areaId: area.id,
                            parentId: null,
                          })
                        }
                        title={`Nuovo progetto in ${area.name}`}
                        aria-label={`Nuovo progetto in ${area.name}`}
                        className="hidden rounded p-0.5 text-zinc-400 hover:bg-zinc-200/70 hover:text-zinc-700 group-hover:inline-flex"
                      >
                        <Plus className="h-3 w-3" />
                      </button>
                      {area.task_count > 0 && (
                        <span className="px-1 text-[11px] tabular-nums text-zinc-400">
                          {area.task_count}
                        </span>
                      )}
                    </div>
                  </div>

                  {isExpanded && area.projects.length > 0 && (
                    <div className="mt-0.5 space-y-0.5">
                      {area.projects.map((proj) => (
                        <ProjectTreeItem
                          key={proj.id}
                          project={proj}
                          pathname={pathname}
                          onNavigate={onCloseMobile}
                          onAddSubproject={(aId, pId) =>
                            setProjectModalState({
                              open: true,
                              areaId: aId,
                              parentId: pId,
                            })
                          }
                        />
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Wiki & Knowledge Base */}
        <div className="border-t border-zinc-200/70 pt-3">
          <div className="mb-1 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
            Wiki
          </div>
          <div className="flex items-center gap-1">
            <Link
              href="/wiki"
              onClick={onCloseMobile}
              className={`flex flex-1 items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] transition-colors ${
                pathname.startsWith("/wiki")
                  ? "bg-zinc-900/5 font-semibold text-zinc-900"
                  : "text-zinc-600 hover:bg-zinc-200/50 hover:text-zinc-900"
              }`}
            >
              <BookOpen className="h-4 w-4 shrink-0 text-sky-600" />
              <span className="truncate">Wiki</span>
            </Link>
            <Link
              href="/wiki?daily=today"
              onClick={onCloseMobile}
              title="Apri Daily Note di oggi"
              aria-label="Apri Daily Note di oggi"
              className="rounded-lg p-1.5 text-zinc-500 transition-colors hover:bg-sky-50 hover:text-sky-700"
            >
              <CalendarDays className="h-4 w-4" />
            </Link>
          </div>
        </div>

        {/* Life OS */}
        <div className="border-t border-zinc-200/70 pt-3">
          <div className="mb-1 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
            Life OS
          </div>
          <div className="space-y-0.5">
            {extensions.sidebarExtraNavItems.map((item) => {
              const Icon = item.icon;
              const isActive = item.activeMatch
                ? item.activeMatch(pathname)
                : pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onCloseMobile}
                  className={`flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-[13px] transition-colors ${
                    isActive
                      ? "bg-zinc-900 font-semibold text-white"
                      : "font-medium text-zinc-800 hover:bg-zinc-200/60 hover:text-zinc-900"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive ? "text-amber-400" : "text-red-600"
                      }`}
                    />
                    <span className="truncate">{item.label}</span>
                  </span>
                  {item.badge && (
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                        isActive
                          ? "bg-white/15 text-zinc-100"
                          : "bg-red-50 text-red-700"
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </Link>
              );
            })}
            {[
              {
                href: "/habits",
                label: "Abitudini",
                icon: Flame,
                color: "text-orange-500",
                badge: 0,
                suggestedBadge: 0,
                habitPill:
                  habitsToday && habitsToday.due_today_count > 0
                    ? {
                        label: `${habitsToday.completed_today_count}/${habitsToday.due_today_count}`,
                        done:
                          habitsToday.completed_today_count >=
                          habitsToday.due_today_count,
                      }
                    : null,
              },
              { href: "/goals", label: "Obiettivi 2026", icon: Target, color: "text-rose-600", badge: 0, suggestedBadge: 0, habitPill: null },
              { href: "/review", label: "Weekly Review", icon: ListChecks, color: "text-teal-600", badge: 0, suggestedBadge: 0, habitPill: null },
              {
                href: "/leisure",
                label: "Tempo libero",
                icon: Coffee,
                color: "text-amber-600",
                badge: leisureCounts?.in_progress ?? 0,
                suggestedBadge: leisureCounts?.suggested ?? 0,
                habitPill: null,
              },
              { href: "/settings", label: "Impostazioni AI & Calendar", icon: Settings, color: "text-zinc-600", badge: 0, suggestedBadge: 0, habitPill: null },
            ].map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onCloseMobile}
                  className={`flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-[13px] transition-colors ${
                    active
                      ? "bg-zinc-900/5 font-semibold text-zinc-900"
                      : "text-zinc-600 hover:bg-zinc-200/50 hover:text-zinc-900"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <Icon className={`h-4 w-4 shrink-0 ${item.color}`} />
                    <span className="truncate">{item.label}</span>
                  </span>
                  <span className="flex items-center gap-1">
                    {item.habitPill && (
                      <span
                        title="Abitudini completate oggi"
                        className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums ${
                          item.habitPill.done
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {item.habitPill.label}
                      </span>
                    )}
                    {item.suggestedBadge > 0 && (
                      <span
                        title="Proposte AI da approvare"
                        className="rounded-full bg-violet-100 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-violet-800"
                      >
                        +{item.suggestedBadge}
                      </span>
                    )}
                    {item.badge > 0 && (
                      <span className="rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-amber-800">
                        {item.badge}
                      </span>
                    )}
                  </span>
                </Link>
              );
            })}
            <button
              type="button"
              onClick={() => {
                onCloseMobile();
                openChat();
              }}
              className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[13px] text-indigo-700 transition-colors hover:bg-indigo-50"
            >
              <span className="flex items-center gap-2.5 font-medium">
                <Wand2 className="h-4 w-4 text-indigo-600" />
                Assistente AI
              </span>
              <kbd className="rounded bg-indigo-100 px-1.5 py-0.5 font-sans text-[10px] font-medium text-indigo-700">
                ⌘J
              </kbd>
            </button>
          </div>
        </div>
      </div>

      <ProjectModal
        isOpen={projectModalState.open}
        onClose={() => setProjectModalState({ open: false })}
        areas={areas}
        defaultAreaId={projectModalState.areaId}
        defaultParentId={projectModalState.parentId}
      />
    </div>
  );

  return (
    <>
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-zinc-200/80 lg:block lg:h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex bg-black/30 backdrop-blur-[1px] lg:hidden"
          onClick={onCloseMobile}
        >
          <aside
            className="h-full w-72 border-r border-zinc-200 bg-zinc-50 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            {sidebarContent}
          </aside>
        </div>
      )}
    </>
  );
}
