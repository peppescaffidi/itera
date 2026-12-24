"use client";

import React, { useMemo, useState } from "react";
import { MapPin } from "lucide-react";
import { MissionMapView } from "@/components/MissionMapView";
import { TaskDetailDrawer } from "@/components/TaskDetailDrawer";
import { useAreas, useTasks } from "@/lib/hooks";
import type { AreaWithProjects, TaskOut } from "@/lib/types";

const EMPTY_AREAS: AreaWithProjects[] = [];

export default function MapPage() {
  const [selectedTask, setSelectedTask] = useState<TaskOut | null>(null);
  const { data: tasks = [], isLoading, isError } = useTasks({ view: "all" });
  const { data: areas = EMPTY_AREAS } = useAreas();

  const openTasks = useMemo(
    () => tasks.filter((t) => t.status !== "done" && t.status !== "archived"),
    [tasks]
  );

  const geolocatedCount = useMemo(
    () => openTasks.filter((t) => Boolean(t.resolved_location)).length,
    [openTasks]
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-1">
        <div className="flex items-center gap-2.5">
          <MapPin className="h-6 w-6 text-fuchsia-600" />
          <h1 className="text-2xl font-bold tracking-tight text-zinc-900">
            Mappa Missioni
          </h1>
          {!isLoading && (
            <span className="rounded-full bg-fuchsia-100 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-fuchsia-800">
              {geolocatedCount} geolocalizzate
            </span>
          )}
        </div>
        <p className="text-sm text-zinc-500">
          Tutte le attività aperte per luogo, incluse quelle senza data di
          scadenza.
        </p>
      </div>

      {isError ? (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Impossibile caricare le missioni. Verifica che il backend sia attivo.
        </div>
      ) : (
        <MissionMapView
          tasks={openTasks}
          areas={areas}
          onSelectTask={setSelectedTask}
          scopeLabel="Tutte le missioni"
          showTimeframeFilter
          isLoading={isLoading}
        />
      )}

      <TaskDetailDrawer
        task={selectedTask}
        onClose={() => setSelectedTask(null)}
      />
    </div>
  );
}
