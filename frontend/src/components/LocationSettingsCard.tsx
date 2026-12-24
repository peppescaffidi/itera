"use client";

import React, { useEffect, useState } from "react";
import {
  Check,
  Copy,
  KeyRound,
  MapPin,
  RefreshCw,
  Save,
  ShieldAlert,
  Upload,
} from "lucide-react";
import {
  useImportTimeline,
  useLocationSettings,
  useRotateLocationWebhookToken,
  useUpdateLocationSettings,
} from "@/lib/hooks";
import type { TimelineImportOut } from "@/lib/types";
import { useToast } from "./Providers";

async function readFileAsText(file: File): Promise<string> {
  if (typeof file.text === "function") {
    return await file.text();
  }
  return await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error ?? new Error("Errore lettura file"));
    reader.readAsText(file);
  });
}

export function LocationSettingsCard() {
  const { showToast } = useToast();
  const { data: settings, isLoading } = useLocationSettings();
  const updateSettings = useUpdateLocationSettings();
  const rotateToken = useRotateLocationWebhookToken();
  const importTimeline = useImportTimeline();

  const [enabled, setEnabled] = useState(true);
  const [minDwellSeconds, setMinDwellSeconds] = useState(120);
  const [defaultRadiusMeters, setDefaultRadiusMeters] = useState(150);
  const [revisitCooldownMinutes, setRevisitCooldownMinutes] = useState(120);

  const [rotatedToken, setRotatedToken] = useState<string | null>(null);
  const [copiedField, setCopiedField] = useState<"url" | "token" | null>(null);

  const [timelineDays, setTimelineDays] = useState<7 | 14 | 30>(7);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [importSummary, setImportSummary] = useState<TimelineImportOut | null>(
    null
  );

  useEffect(() => {
    if (!settings) return;
    setEnabled(settings.enabled);
    setMinDwellSeconds(settings.min_dwell_seconds);
    setDefaultRadiusMeters(settings.default_radius_meters);
    setRevisitCooldownMinutes(settings.revisit_cooldown_minutes);
  }, [settings]);

  const handleCopy = async (text: string, field: "url" | "token") => {
    try {
      await navigator.clipboard?.writeText(text);
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2000);
      showToast("Copiato negli appunti", "success");
    } catch {
      showToast("Impossibile copiare automaticamente", "warning");
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await updateSettings.mutateAsync({
        enabled,
        min_dwell_seconds: Number(minDwellSeconds),
        default_radius_meters: Number(defaultRadiusMeters),
        revisit_cooldown_minutes: Number(revisitCooldownMinutes),
      });
      showToast("Impostazioni posizione salvate", "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore salvataggio posizione",
        "error"
      );
    }
  };

  const handleRotateToken = async () => {
    try {
      const res = await rotateToken.mutateAsync();
      setRotatedToken(res.webhook_token);
      showToast("Nuovo token webhook generato", "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore rotazione token",
        "error"
      );
    }
  };

  const handleImportTimeline = async () => {
    if (!selectedFile) return;
    try {
      const jsonText = await readFileAsText(selectedFile);
      const res = await importTimeline.mutateAsync({
        jsonText,
        days: timelineDays,
      });
      setImportSummary(res);
      showToast(
        `Timeline importata: ${res.pending_created} nuove visite da confermare`,
        "success"
      );
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore importazione Timeline.json",
        "error"
      );
    }
  };

  const isGooglePlaces = settings?.places_provider === "google_places";

  return (
    <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MapPin className="h-5 w-5 text-fuchsia-600" />
          <h2 className="text-base font-semibold text-zinc-900">
            Mappa, OwnTracks &amp; Google Spostamenti
          </h2>
        </div>
        {settings && (
          <span
            className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              isGooglePlaces
                ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                : "bg-sky-50 text-sky-800 ring-1 ring-sky-200"
            }`}
          >
            {isGooglePlaces ? "Google Places API" : "OpenStreetMap Fallback"}
          </span>
        )}
      </div>

      {isLoading || !settings ? (
        <div className="h-40 animate-pulse rounded-xl bg-zinc-100" />
      ) : (
        <div className="space-y-6">
          {/* Thresholds & Toggle */}
          <form onSubmit={handleSaveSettings} className="space-y-4">
            <label className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-200 bg-zinc-50/70 px-3.5 py-2.5">
              <div>
                <span className="block text-sm font-medium text-zinc-900">
                  Abilita rilevamento visite
                </span>
                <span className="text-xs text-zinc-500">
                  Valuta automaticamente le soste sui luoghi con attività aperte
                  (zero storico GPS).
                </span>
              </div>
              <input
                id="loc-enabled"
                type="checkbox"
                aria-label="Abilita rilevamento visite"
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-zinc-300"
              />
            </label>

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="loc-min-dwell"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Sosta minima (secondi)
                </label>
                <input
                  id="loc-min-dwell"
                  type="number"
                  min={30}
                  max={3600}
                  value={minDwellSeconds}
                  onChange={(e) => setMinDwellSeconds(Number(e.target.value))}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="loc-default-radius"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Raggio predefinito (m)
                </label>
                <input
                  id="loc-default-radius"
                  type="number"
                  min={30}
                  max={2000}
                  value={defaultRadiusMeters}
                  onChange={(e) =>
                    setDefaultRadiusMeters(Number(e.target.value))
                  }
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="loc-revisit-cooldown"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Cooldown rivisita (minuti)
                </label>
                <input
                  id="loc-revisit-cooldown"
                  type="number"
                  min={15}
                  max={1440}
                  value={revisitCooldownMinutes}
                  onChange={(e) =>
                    setRevisitCooldownMinutes(Number(e.target.value))
                  }
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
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
                  : "Salva impostazioni posizione"}
              </button>
            </div>
          </form>

          {/* OwnTracks Webhook Section */}
          <div className="space-y-3 border-t border-zinc-100 pt-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
                  <KeyRound className="h-4 w-4 text-zinc-500" />
                  Webhook OwnTracks (iOS / Android)
                </h3>
                <p className="text-xs text-zinc-500">
                  Token attuale:{" "}
                  <code className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[11px] text-zinc-700">
                    {settings.webhook_configured
                      ? settings.webhook_token_masked
                      : "Non ancora generato"}
                  </code>
                </p>
              </div>
              <button
                type="button"
                onClick={handleRotateToken}
                disabled={rotateToken.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${
                    rotateToken.isPending ? "animate-spin" : ""
                  }`}
                />
                Genera / Ruota token
              </button>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2">
              <code className="min-w-0 flex-1 truncate font-mono text-xs text-zinc-800">
                {settings.webhook_url}
              </code>
              <button
                type="button"
                onClick={() => handleCopy(settings.webhook_url, "url")}
                aria-label="Copia URL webhook"
                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100"
              >
                {copiedField === "url" ? (
                  <Check className="h-3 w-3 text-emerald-600" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
                Copia URL
              </button>
            </div>

            {rotatedToken && (
              <div className="space-y-2 rounded-xl border border-amber-200 bg-amber-50/80 p-3.5 text-xs text-amber-950">
                <div className="flex items-start gap-2">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-semibold">
                      Nuovo token generato (mostrato una sola volta):
                    </p>
                    <div className="flex items-center gap-2 rounded-lg border border-amber-300/70 bg-white px-2.5 py-1.5">
                      <code className="min-w-0 flex-1 break-all font-mono text-xs font-semibold text-zinc-900">
                        {rotatedToken}
                      </code>
                      <button
                        type="button"
                        onClick={() => handleCopy(rotatedToken, "token")}
                        aria-label="Copia token webhook"
                        className="inline-flex shrink-0 items-center gap-1 rounded-md bg-zinc-900 px-2 py-1 text-[11px] font-medium text-white hover:bg-zinc-800"
                      >
                        {copiedField === "token" ? (
                          <Check className="h-3 w-3" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        Copia
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div className="rounded-xl border border-zinc-200/80 bg-zinc-50/60 p-3 text-xs leading-relaxed text-zinc-600">
              <p className="font-semibold text-zinc-800">
                Configurazione rapida OwnTracks (iOS / Android):
              </p>
              <p className="mt-1">
                Imposta <strong>Mode: HTTP</strong>, incolla l&apos;
                <strong>URL</strong> qui sopra, attiva{" "}
                <strong>Authentication</strong> con Username{" "}
                <code className="rounded bg-zinc-200/70 px-1">owntracks</code> e{" "}
                <strong>Password = token</strong> (in alternativa usa header{" "}
                <code className="rounded bg-zinc-200/70 px-1">
                  X-Webhook-Token
                </code>
                ).
              </p>
            </div>
          </div>

          {/* Google Timeline Import */}
          <div className="space-y-3 border-t border-zinc-100 pt-5">
            <div>
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
                <Upload className="h-4 w-4 text-zinc-500" />
                Importa Google Spostamenti (Timeline.json)
              </h3>
              <p className="text-xs text-zinc-500">
                Carica il file esportato dal telefono (supporta sia{" "}
                <code>semanticSegments</code> che <code>timelineObjects</code>
                ).
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <div>
                <label
                  htmlFor="timeline-days"
                  className="sr-only"
                >
                  Finestra temporale
                </label>
                <select
                  id="timeline-days"
                  aria-label="Finestra temporale"
                  value={timelineDays}
                  onChange={(e) =>
                    setTimelineDays(Number(e.target.value) as 7 | 14 | 30)
                  }
                  className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-800 focus:border-zinc-400 focus:outline-none"
                >
                  <option value={7}>Ultimi 7 giorni</option>
                  <option value={14}>Ultimi 14 giorni</option>
                  <option value={30}>Ultimi 30 giorni</option>
                </select>
              </div>

              <input
                id="timeline-file"
                type="file"
                accept=".json,application/json"
                aria-label="File Timeline.json"
                onChange={(e) => {
                  const f = e.target.files?.[0] ?? null;
                  setSelectedFile(f);
                }}
                className="block flex-1 text-xs text-zinc-600 file:mr-3 file:rounded-lg file:border file:border-zinc-200 file:bg-zinc-50 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-zinc-700 hover:file:bg-zinc-100"
              />

              <button
                type="button"
                disabled={!selectedFile || importTimeline.isPending}
                onClick={handleImportTimeline}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Upload className="h-3.5 w-3.5" />
                {importTimeline.isPending ? "Importo..." : "Importa Timeline"}
              </button>
            </div>

            {importSummary && (
              <div
                data-testid="timeline-import-summary"
                className="grid grid-cols-3 gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 text-center text-xs text-emerald-950"
              >
                <div>
                  <span className="block text-base font-bold tabular-nums">
                    {importSummary.segments_scanned}
                  </span>
                  <span className="text-[11px] text-emerald-700">
                    Segmenti letti
                  </span>
                </div>
                <div>
                  <span className="block text-base font-bold tabular-nums">
                    {importSummary.visits_matched}
                  </span>
                  <span className="text-[11px] text-emerald-700">
                    Visite abbinate
                  </span>
                </div>
                <div>
                  <span className="block text-base font-bold tabular-nums">
                    {importSummary.pending_created}
                  </span>
                  <span className="text-[11px] text-emerald-700">
                    Da confermare
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
