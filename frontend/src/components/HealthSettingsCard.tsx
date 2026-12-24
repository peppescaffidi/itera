"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, HeartPulse, Save, Smartphone } from "lucide-react";
import { useHealthSettings, useUpdateHealthSettings } from "@/lib/hooks";
import { useToast } from "./Providers";

const WORKOUT_TYPE_OPTIONS: Array<{ type: string; label: string }> = [
  { type: "walking", label: "Camminata" },
  { type: "yoga", label: "Yoga" },
  { type: "flexibility", label: "Stretching" },
  { type: "cooldown", label: "Defaticamento" },
  { type: "mind_and_body", label: "Mente e corpo" },
  { type: "hiking", label: "Escursione" },
  { type: "other", label: "Altro" },
];

export function HealthSettingsCard() {
  const { showToast } = useToast();
  const { data: settings, isLoading } = useHealthSettings();
  const updateSettings = useUpdateHealthSettings();

  const [enabled, setEnabled] = useState(true);
  const [minWorkoutMinutes, setMinWorkoutMinutes] = useState(15);
  const [backfillDays, setBackfillDays] = useState(14);
  const [autoCompleteLinkedTasks, setAutoCompleteLinkedTasks] = useState(true);
  const [excludedWorkoutTypes, setExcludedWorkoutTypes] = useState<string[]>(
    []
  );

  useEffect(() => {
    if (!settings) return;
    setEnabled(settings.enabled);
    setMinWorkoutMinutes(settings.min_workout_minutes);
    setBackfillDays(settings.backfill_days);
    setAutoCompleteLinkedTasks(settings.auto_complete_linked_tasks);
    setExcludedWorkoutTypes(settings.excluded_workout_types ?? []);
  }, [settings]);

  const toggleExcludedType = (type: string) => {
    setExcludedWorkoutTypes((prev) =>
      prev.includes(type) ? prev.filter((t) => t !== type) : [...prev, type]
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await updateSettings.mutateAsync({
        enabled,
        min_workout_minutes: Math.min(
          180,
          Math.max(1, Number(minWorkoutMinutes) || 1)
        ),
        backfill_days: Number(backfillDays),
        auto_complete_linked_tasks: autoCompleteLinkedTasks,
        excluded_workout_types: excludedWorkoutTypes,
      });
      showToast("Impostazioni Apple Salute salvate", "success");
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Errore salvataggio Apple Salute",
        "error"
      );
    }
  };

  return (
    <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <HeartPulse className="h-5 w-5 text-rose-500" />
          <h2 className="text-base font-semibold text-zinc-900">
            Apple Salute (iOS)
          </h2>
        </div>
        {settings && (
          <span
            className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              settings.last_synced_at
                ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                : "bg-zinc-100 text-zinc-600"
            }`}
          >
            {settings.last_synced_at ? "Sincronizzato" : "In attesa di sync"}
          </span>
        )}
      </div>

      {isLoading || !settings ? (
        <div className="h-40 animate-pulse rounded-xl bg-zinc-100" />
      ) : (
        <div className="space-y-5">
          {/* Sync status banner */}
          {settings.last_synced_at ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3 text-xs text-emerald-950">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                <div>
                  <p className="font-semibold">
                    Ultimo sync:{" "}
                    {new Date(settings.last_synced_at).toLocaleString("it-IT")}
                  </p>
                  <p className="text-emerald-700">
                    {settings.last_device_name
                      ? `Dispositivo: ${settings.last_device_name}`
                      : "App Itera iOS"}
                    {" · "}
                    {settings.last_sleep_count} notti sonno ·{" "}
                    {settings.last_workout_count} allenamenti
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-2.5 rounded-xl border border-zinc-200 bg-zinc-50/70 px-4 py-3 text-xs text-zinc-600">
              <Smartphone className="h-4 w-4 shrink-0 text-zinc-400" />
              <span>
                Collega Apple Salute dall&apos;app Itera su iPhone per
                sincronizzare sonno e allenamenti
              </span>
            </div>
          )}

          {/* Settings form */}
          <form onSubmit={handleSave} className="space-y-4">
            <label className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-200 bg-zinc-50/70 px-3.5 py-2.5">
              <div>
                <span className="block text-sm font-medium text-zinc-900">
                  Sincronizzazione Apple Salute attiva
                </span>
                <span className="text-xs text-zinc-500">
                  Ricevi automaticamente sonno e allenamenti dall&apos;app iOS e
                  aggiorna le abitudini collegate.
                </span>
              </div>
              <input
                id="health-enabled"
                type="checkbox"
                aria-label="Sincronizzazione Apple Salute attiva"
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-zinc-300"
              />
            </label>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="health-min-workout"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Durata minima allenamento (min)
                </label>
                <input
                  id="health-min-workout"
                  type="number"
                  min={1}
                  max={180}
                  value={minWorkoutMinutes}
                  onChange={(e) =>
                    setMinWorkoutMinutes(Number(e.target.value))
                  }
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="health-backfill-days"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Finestra backfill iniziale (giorni)
                </label>
                <input
                  id="health-backfill-days"
                  type="number"
                  min={1}
                  max={90}
                  value={backfillDays}
                  onChange={(e) => setBackfillDays(Number(e.target.value))}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>
            </div>

            <label className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-200 bg-zinc-50/70 px-3.5 py-2.5">
              <div>
                <span className="block text-sm font-medium text-zinc-900">
                  Completa automaticamente i task di oggi collegati
                  all&apos;allenamento
                </span>
                <span className="text-xs text-zinc-500">
                  Quando sincronizzi un allenamento valido, completa i task
                  odierni collegati all&apos;abitudine corrispondente.
                </span>
              </div>
              <input
                id="health-auto-complete-tasks"
                type="checkbox"
                aria-label="Completa automaticamente i task di oggi collegati all'allenamento"
                checked={autoCompleteLinkedTasks}
                onChange={(e) => setAutoCompleteLinkedTasks(e.target.checked)}
                className="h-4 w-4 rounded border-zinc-300"
              />
            </label>

            {/* Excluded workout types */}
            <div className="space-y-2">
              <div>
                <span className="block text-xs font-medium text-zinc-700">
                  Attività escluse dal conteggio abitudini
                </span>
                <span className="text-[11px] text-zinc-500">
                  Seleziona le attività leggere da mostrare nello storico ma non
                  conteggiare come allenamento.
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {WORKOUT_TYPE_OPTIONS.map((opt) => {
                  const isExcluded = excludedWorkoutTypes.includes(opt.type);
                  return (
                    <button
                      key={opt.type}
                      type="button"
                      aria-pressed={isExcluded}
                      onClick={() => toggleExcludedType(opt.type)}
                      className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                        isExcluded
                          ? "border-rose-300 bg-rose-50 text-rose-800"
                          : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50"
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={updateSettings.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                {updateSettings.isPending
                  ? "Salvo..."
                  : "Salva impostazioni Apple Salute"}
              </button>
            </div>
          </form>
        </div>
      )}
    </section>
  );
}
