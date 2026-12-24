"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  Bot,
  Calendar,
  CheckCircle2,
  KeyRound,
  RefreshCw,
  Save,
  Settings,
  Unlink,
  Zap,
} from "lucide-react";
import { HealthSettingsCard } from "@/components/HealthSettingsCard";
import { LocationSettingsCard } from "@/components/LocationSettingsCard";
import { McpSettingsCard } from "@/components/McpSettingsCard";
import { PodcastSyncSettingsCard } from "@/components/PodcastSyncSettingsCard";
import { useToast } from "@/components/Providers";
import { extensions } from "@/lib/extensions";
import { api } from "@/lib/api";
import {
  useAISettings,
  useCalendarStatus,
  useDisconnectCalendar,
  useSyncCalendar,
  useTestAISettings,
  useUpdateAISettings,
  useUpdateSelectedCalendars,
} from "@/lib/hooks";
import type { AIProviderType, AITestOut } from "@/lib/types";

const PROVIDER_PRESETS: Record<
  AIProviderType,
  { label: string; baseUrl: string; defaultModel: string; needsBaseUrl: boolean }
> = {
  ollama: {
    label: "Ollama (Locale)",
    baseUrl: "http://host.docker.internal:11434/v1",
    defaultModel: "llama3.2",
    needsBaseUrl: true,
  },
  openrouter: {
    label: "OpenRouter",
    baseUrl: "https://openrouter.ai/api/v1",
    defaultModel: "google/gemini-2.5-flash",
    needsBaseUrl: true,
  },
  gemini: {
    label: "Google Gemini",
    baseUrl: "",
    defaultModel: "gemini-2.5-flash",
    needsBaseUrl: false,
  },
  anthropic: {
    label: "Anthropic Claude",
    baseUrl: "",
    defaultModel: "claude-sonnet-4-20250514",
    needsBaseUrl: false,
  },
  openai: {
    label: "OpenAI",
    baseUrl: "https://api.openai.com/v1",
    defaultModel: "gpt-4o-mini",
    needsBaseUrl: true,
  },
  custom: {
    label: "Custom OpenAI-Compatible",
    baseUrl: "",
    defaultModel: "",
    needsBaseUrl: true,
  },
};

function SettingsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { showToast } = useToast();

  const { data: aiSettings, isLoading: aiLoading } = useAISettings();
  const SettingsAccountSection = extensions.SettingsAccountSection;
  const updateAI = useUpdateAISettings();
  const testAI = useTestAISettings();

  const { data: calStatus, isLoading: calLoading } = useCalendarStatus();
  const syncCal = useSyncCalendar();
  const disconnectCal = useDisconnectCalendar();
  const updateCalendars = useUpdateSelectedCalendars();

  const [provider, setProvider] = useState<AIProviderType>("ollama");
  const [model, setModel] = useState("llama3.2");
  const [baseUrl, setBaseUrl] = useState("http://host.docker.internal:11434/v1");
  const [apiKey, setApiKey] = useState("");
  const [clearApiKey, setClearApiKey] = useState(false);
  const [temperature, setTemperature] = useState(0.3);
  const [timezone, setTimezone] = useState("Europe/Rome");
  const [workStartHour, setWorkStartHour] = useState(8);
  const [workEndHour, setWorkEndHour] = useState(20);
  const [testResult, setTestResult] = useState<AITestOut | null>(null);

  // Sync OAuth redirect query params
  const calParam = searchParams.get("calendar");
  const calReason = searchParams.get("reason");
  const spotifyParam = searchParams.get("spotify");
  const spotifyReason = searchParams.get("reason");
  const [spotifyNotice, setSpotifyNotice] = useState<{
    status: "connected" | "error";
    reason: string | null;
  } | null>(null);
  const handledSpotifyRef = useRef<string | null>(null);

  useEffect(() => {
    if (spotifyParam !== "connected" && spotifyParam !== "error") return;
    const key = `${spotifyParam}:${spotifyReason ?? ""}`;
    if (handledSpotifyRef.current === key) return;
    handledSpotifyRef.current = key;

    setSpotifyNotice({ status: spotifyParam, reason: spotifyReason });
    if (spotifyParam === "connected") {
      showToast("Spotify collegato con successo!", "success");
    } else {
      showToast(
        `Errore collegamento Spotify${spotifyReason ? `: ${spotifyReason}` : "."}`,
        "error"
      );
    }
    router.replace("/settings");
  }, [spotifyParam, spotifyReason, router, showToast]);

  useEffect(() => {
    if (!aiSettings) return;
    setProvider(aiSettings.provider);
    setModel(aiSettings.model);
    setBaseUrl(aiSettings.base_url ?? "");
    setTemperature(aiSettings.temperature);
    setTimezone(aiSettings.timezone);
    setWorkStartHour(aiSettings.work_start_hour);
    setWorkEndHour(aiSettings.work_end_hour);
  }, [aiSettings]);

  const handleProviderChange = (next: AIProviderType) => {
    setProvider(next);
    const preset = PROVIDER_PRESETS[next];
    setBaseUrl(preset.baseUrl);
    if (preset.defaultModel) {
      setModel(preset.defaultModel);
    }
    setTestResult(null);
  };

  const handleTest = async () => {
    setTestResult(null);
    try {
      const res = await testAI.mutateAsync({
        provider,
        model: model.trim(),
        base_url: baseUrl.trim() || null,
        api_key: apiKey.trim() || undefined,
      });
      setTestResult(res);
    } catch (err) {
      setTestResult({
        ok: false,
        provider,
        model,
        message: err instanceof Error ? err.message : "Test fallito",
        latency_ms: 0,
      });
    }
  };

  const handleSaveAI = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await updateAI.mutateAsync({
        provider,
        model: model.trim(),
        base_url: baseUrl.trim() || null,
        api_key: apiKey.trim() ? apiKey.trim() : undefined,
        clear_api_key: clearApiKey,
        temperature: Number(temperature),
        timezone: timezone.trim() || "Europe/Rome",
        work_start_hour: Number(workStartHour),
        work_end_hour: Number(workEndHour),
      });
      setApiKey("");
      setClearApiKey(false);
      showToast("Impostazioni AI salvate", "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore nel salvataggio",
        "error"
      );
    }
  };

  const handleConnectCalendar = async () => {
    try {
      const { auth_url } = await api.startCalendarOAuth();
      window.location.href = auth_url;
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore avvio OAuth Google",
        "error"
      );
    }
  };

  const handleToggleCalendar = async (calId: string) => {
    if (!calStatus) return;
    const current = calStatus.selected_calendar_ids;
    const next = current.includes(calId)
      ? current.filter((id) => id !== calId)
      : [...current, calId];
    if (next.length === 0) {
      showToast("Seleziona almeno un calendario", "warning");
      return;
    }
    try {
      await updateCalendars.mutateAsync(next);
      showToast("Calendari aggiornati", "success");
    } catch {
      showToast("Errore aggiornamento calendari", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2.5">
        <Settings className="h-6 w-6 text-zinc-700" />
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-900">
            Impostazioni AI & Calendar
          </h1>
          <p className="text-sm text-zinc-500">
            Configura il tuo provider LLM preferito e collega Google Calendar in
            sola lettura.
          </p>
        </div>
      </div>

      {calParam === "connected" && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          Google Calendar collegato e sincronizzato con successo!
        </div>
      )}

      {calParam === "error" && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
          <AlertCircle className="h-4 w-4 text-red-600" />
          Errore collegamento Google Calendar
          {calReason ? `: ${calReason}` : "."}
        </div>
      )}

      {spotifyNotice?.status === "connected" && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          Spotify collegato con successo!
        </div>
      )}

      {spotifyNotice?.status === "error" && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
          <AlertCircle className="h-4 w-4 text-red-600" />
          Errore collegamento Spotify
          {spotifyNotice.reason ? `: ${spotifyNotice.reason}` : "."}
        </div>
      )}

      {/* Card 1: AI Provider */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs">
        <div className="mb-4 flex items-center gap-2">
          <Bot className="h-5 w-5 text-indigo-600" />
          <h2 className="text-base font-semibold text-zinc-900">
            Provider AI (Provider-Agnostic)
          </h2>
        </div>

        {aiLoading ? (
          <div className="h-40 animate-pulse rounded-xl bg-zinc-100" />
        ) : (
          <form onSubmit={handleSaveAI} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="ai-provider"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Provider AI
                </label>
                <select
                  id="ai-provider"
                  value={provider}
                  onChange={(e) =>
                    handleProviderChange(e.target.value as AIProviderType)
                  }
                  className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                >
                  {Object.entries(PROVIDER_PRESETS).map(([key, info]) => (
                    <option key={key} value={key}>
                      {info.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="ai-model"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Modello
                </label>
                <input
                  id="ai-model"
                  type="text"
                  required
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  placeholder={PROVIDER_PRESETS[provider].defaultModel || "es. gpt-4o-mini"}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>
            </div>

            {PROVIDER_PRESETS[provider].needsBaseUrl && (
              <div>
                <label
                  htmlFor="ai-base-url"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Base URL
                </label>
                <input
                  id="ai-base-url"
                  type="url"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  placeholder="https://..."
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>
            )}

            <div>
              <div className="mb-1 flex items-center justify-between">
                <label
                  htmlFor="ai-api-key"
                  className="flex items-center gap-1.5 text-xs font-medium text-zinc-600"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                  API Key
                </label>
                {aiSettings?.has_api_key && (
                  <span className="text-[11px] font-medium text-emerald-700">
                    Salvata: {aiSettings.api_key_masked}
                  </span>
                )}
              </div>
              <input
                id="ai-api-key"
                type="password"
                value={apiKey}
                onChange={(e) => {
                  setApiKey(e.target.value);
                  if (e.target.value) setClearApiKey(false);
                }}
                placeholder={
                  aiSettings?.has_api_key
                    ? "Lascia vuoto per mantenere la chiave attuale"
                    : provider === "ollama"
                    ? "Opzionale per Ollama locale"
                    : "Inserisci API key..."
                }
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
              {aiSettings?.has_api_key && (
                <label className="mt-1.5 inline-flex cursor-pointer items-center gap-1.5 text-xs text-zinc-500">
                  <input
                    type="checkbox"
                    checked={clearApiKey}
                    onChange={(e) => setClearApiKey(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-zinc-300"
                  />
                  Rimuovi chiave salvata
                </label>
              )}
            </div>

            <div className="grid gap-3 sm:grid-cols-4">
              <div>
                <label
                  htmlFor="ai-temp"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Temperatura
                </label>
                <input
                  id="ai-temp"
                  type="number"
                  min={0}
                  max={2}
                  step={0.1}
                  value={temperature}
                  onChange={(e) => setTemperature(Number(e.target.value))}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
                />
              </div>

              <div>
                <label
                  htmlFor="ai-tz"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Timezone
                </label>
                <input
                  id="ai-tz"
                  type="text"
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
                />
              </div>

              <div>
                <label
                  htmlFor="ai-start-hour"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Inizio giornata (h)
                </label>
                <input
                  id="ai-start-hour"
                  type="number"
                  min={0}
                  max={23}
                  value={workStartHour}
                  onChange={(e) => setWorkStartHour(Number(e.target.value))}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
                />
              </div>

              <div>
                <label
                  htmlFor="ai-end-hour"
                  className="mb-1 block text-xs font-medium text-zinc-600"
                >
                  Fine giornata (h)
                </label>
                <input
                  id="ai-end-hour"
                  type="number"
                  min={1}
                  max={24}
                  value={workEndHour}
                  onChange={(e) => setWorkEndHour(Number(e.target.value))}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
                />
              </div>
            </div>

            {testResult && (
              <div
                className={`flex items-center gap-2 rounded-xl border px-3.5 py-2.5 text-xs ${
                  testResult.ok
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-red-200 bg-red-50 text-red-800"
                }`}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                ) : (
                  <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
                )}
                <span>
                  {testResult.message}
                  {testResult.latency_ms > 0 ? ` (${testResult.latency_ms} ms)` : ""}
                </span>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
              <button
                type="button"
                onClick={handleTest}
                disabled={testAI.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3.5 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
              >
                <Zap className="h-3.5 w-3.5 text-amber-500" />
                {testAI.isPending ? "Test in corso..." : "Testa connessione"}
              </button>

              <button
                type="submit"
                disabled={updateAI.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                {updateAI.isPending ? "Salvo..." : "Salva impostazioni"}
              </button>
            </div>
          </form>
        )}
      </section>

      {/* Card 2: Google Calendar */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs">
        <div className="mb-4 flex items-center gap-2">
          <Calendar className="h-5 w-5 text-emerald-600" />
          <h2 className="text-base font-semibold text-zinc-900">
            Google Calendar (Sola Lettura)
          </h2>
        </div>

        {calLoading || !calStatus ? (
          <div className="h-24 animate-pulse rounded-xl bg-zinc-100" />
        ) : !calStatus.configured ? (
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-xs leading-relaxed text-amber-900">
            <p className="font-semibold">
              Credenziali OAuth2 Google non ancora configurate.
            </p>
            <p className="mt-1">
              Per abilitare la sincronizzazione degli impegni in sola lettura,
              imposta{" "}
              <code className="rounded bg-amber-100 px-1 font-mono">
                GOOGLE_CLIENT_ID
              </code>{" "}
              e{" "}
              <code className="rounded bg-amber-100 px-1 font-mono">
                GOOGLE_CLIENT_SECRET
              </code>{" "}
              nel file <code className="rounded bg-amber-100 px-1">.env</code>{" "}
              con redirect URI{" "}
              <code className="rounded bg-amber-100 px-1 font-mono">
                http://localhost:8000/api/v1/calendar/oauth/callback
              </code>
              .
            </p>
          </div>
        ) : !calStatus.connected ? (
          <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
            <p className="text-sm text-zinc-600">
              Collega il tuo account Google per visualizzare gli impegni e
              calcolare automaticamente gli slot liberi della giornata.
            </p>
            <button
              type="button"
              onClick={handleConnectCalendar}
              className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800"
            >
              <Calendar className="h-3.5 w-3.5" />
              Collega Google Calendar
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-emerald-950">
                  Connesso come {calStatus.email || "Account Google"}
                </p>
                {calStatus.last_synced_at && (
                  <p className="text-xs text-emerald-700">
                    Ultimo sync:{" "}
                    {new Date(calStatus.last_synced_at).toLocaleString("it-IT")}
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      const res = await syncCal.mutateAsync();
                      showToast(
                        `Sincronizzati ${res.synced_events} eventi`,
                        "success"
                      );
                    } catch {
                      showToast("Errore durante la sincronizzazione", "error");
                    }
                  }}
                  disabled={syncCal.isPending}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-white px-3 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-50"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${
                      syncCal.isPending ? "animate-spin" : ""
                    }`}
                  />
                  Sincronizza ora
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      await disconnectCal.mutateAsync();
                      showToast("Google Calendar disconnesso", "info");
                    } catch {
                      showToast("Errore disconnessione", "error");
                    }
                  }}
                  disabled={disconnectCal.isPending}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
                >
                  <Unlink className="h-3.5 w-3.5" />
                  Disconnetti
                </button>
              </div>
            </div>

            {calStatus.available_calendars.length > 0 && (
              <div className="space-y-2">
                <span className="block text-xs font-semibold uppercase tracking-wider text-zinc-500">
                  Calendari inclusi
                </span>
                <div className="grid gap-2 sm:grid-cols-2">
                  {calStatus.available_calendars.map((cal) => {
                    const checked = calStatus.selected_calendar_ids.includes(
                      cal.id
                    );
                    return (
                      <label
                        key={cal.id}
                        className="flex cursor-pointer items-center gap-2 rounded-lg border border-zinc-200 px-3 py-2 text-xs text-zinc-800 hover:bg-zinc-50"
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => handleToggleCalendar(cal.id)}
                          className="h-3.5 w-3.5 rounded border-zinc-300"
                        />
                        {cal.background_color && (
                          <span
                            className="h-2.5 w-2.5 shrink-0 rounded-full"
                            style={{ backgroundColor: cal.background_color }}
                          />
                        )}
                        <span className="truncate font-medium">
                          {cal.summary}
                        </span>
                      </label>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Card 3: Chatbot Esterni (MCP) */}
      <McpSettingsCard />

      {/* Card 4: Integrazioni Podcast (Spotify & Apple Podcasts) */}
      <PodcastSyncSettingsCard />

      {/* Card 5: Mappa, OwnTracks & Google Spostamenti */}
      <LocationSettingsCard />

      {/* Card 6: Apple Salute (iOS) */}
      <HealthSettingsCard />

      {/* Card 7: Account & Privacy (Cloud extension) */}
      {SettingsAccountSection && <SettingsAccountSection />}
    </div>
  );
}

export default function SettingsPage() {
  return (
    <Suspense
      fallback={<div className="h-40 animate-pulse rounded-xl bg-zinc-200/60" />}
    >
      <SettingsContent />
    </Suspense>
  );
}
