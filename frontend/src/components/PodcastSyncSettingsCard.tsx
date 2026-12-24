"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  Copy,
  Headphones,
  KeyRound,
  Laptop,
  Music,
  RefreshCw,
  Save,
  ShieldAlert,
  SlidersHorizontal,
  Unlink,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  useDisconnectSpotify,
  usePodcastIntegrationsStatus,
  useRotateApplePodcastsToken,
  useSyncSpotifyPodcasts,
  useUpdatePodcastSyncSettings,
} from "@/lib/hooks";
import { useToast } from "./Providers";

const LOOKBACK_OPTIONS: Array<{ value: number; label: string }> = [
  { value: 90, label: "90 giorni" },
  { value: 180, label: "180 giorni" },
  { value: 365, label: "12 mesi" },
  { value: 0, label: "Tutto lo storico" },
];

export function PodcastSyncSettingsCard() {
  const { showToast } = useToast();
  const { data: status, isLoading, isError } = usePodcastIntegrationsStatus();
  const updateSettings = useUpdatePodcastSyncSettings();
  const rotateToken = useRotateApplePodcastsToken();
  const syncSpotify = useSyncSpotifyPodcasts();
  const disconnectSpotify = useDisconnectSpotify();

  const [appleEnabled, setAppleEnabled] = useState(true);
  const [lookbackDays, setLookbackDays] = useState(180);
  const [minPlayedMinutes, setMinPlayedMinutes] = useState(3);
  const [minPlayedPct, setMinPlayedPct] = useState(15);

  const [rotatedToken, setRotatedToken] = useState<string | null>(null);
  const [rotatedWebhookUrl, setRotatedWebhookUrl] = useState<string | null>(
    null
  );
  const [copiedField, setCopiedField] = useState<
    "url" | "token" | "snippet" | null
  >(null);
  const [connectingSpotify, setConnectingSpotify] = useState(false);

  useEffect(() => {
    if (!status) return;
    setAppleEnabled(status.apple_podcasts.enabled);
    setLookbackDays(status.filters.lookback_days);
    setMinPlayedMinutes(Math.round(status.filters.min_played_seconds / 60));
    setMinPlayedPct(status.filters.min_played_pct);
  }, [status]);

  const handleCopy = async (
    text: string,
    field: "url" | "token" | "snippet"
  ) => {
    try {
      if (!navigator.clipboard) {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(text);
      setCopiedField(field);
      setTimeout(() => setCopiedField(null), 2000);
      showToast("Copiato negli appunti", "success");
    } catch {
      showToast("Impossibile copiare automaticamente", "warning");
    }
  };

  const handleConnectSpotify = async () => {
    setConnectingSpotify(true);
    try {
      const { auth_url } = await api.startSpotifyOAuth();
      window.location.href = auth_url;
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore avvio OAuth Spotify",
        "error"
      );
      setConnectingSpotify(false);
    }
  };

  const handleSyncSpotify = async () => {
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
          : "Errore durante la sincronizzazione Spotify",
        "error"
      );
    }
  };

  const handleDisconnectSpotify = async () => {
    try {
      await disconnectSpotify.mutateAsync();
      showToast("Spotify disconnesso", "info");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore disconnessione Spotify",
        "error"
      );
    }
  };

  const handleRotateAppleToken = async () => {
    try {
      const res = await rotateToken.mutateAsync();
      setRotatedToken(res.token);
      setRotatedWebhookUrl(res.webhook_url);
      showToast("Nuovo token Apple Podcasts generato", "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore rotazione token",
        "error"
      );
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await updateSettings.mutateAsync({
        apple_podcasts_enabled: appleEnabled,
        lookback_days: Number(lookbackDays),
        min_played_seconds: Math.max(0, Math.round(Number(minPlayedMinutes) * 60)),
        min_played_pct: Number(minPlayedPct),
      });
      showToast("Impostazioni sync podcast salvate", "success");
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Errore salvataggio impostazioni podcast",
        "error"
      );
    }
  };

  const spotifyStatusBadge = (() => {
    if (!status) return null;
    if (!status.spotify.configured) {
      return (
        <span className="inline-flex items-center rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800 ring-1 ring-amber-200">
          Non configurato
        </span>
      );
    }
    if (status.spotify.connected) {
      return (
        <span className="inline-flex items-center rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-200">
          Connesso
        </span>
      );
    }
    return (
      <span className="inline-flex items-center rounded-full bg-zinc-100 px-2.5 py-0.5 text-[11px] font-semibold text-zinc-700 ring-1 ring-zinc-200">
        Non connesso
      </span>
    );
  })();

  const effectiveWebhookUrl =
    rotatedWebhookUrl || status?.apple_podcasts.webhook_url || "";
  const configEnvSnippet = rotatedToken
    ? `ITERA_SYNC_URL=${effectiveWebhookUrl}\nITERA_PODCAST_WEBHOOK_TOKEN=${rotatedToken}`
    : "";

  const lookbackOptions = LOOKBACK_OPTIONS.some(
    (opt) => opt.value === lookbackDays
  )
    ? LOOKBACK_OPTIONS
    : [
        ...LOOKBACK_OPTIONS,
        { value: lookbackDays, label: `${lookbackDays} giorni` },
      ];

  return (
    <section
      aria-label="Integrazioni Podcast"
      className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Headphones className="h-5 w-5 text-fuchsia-600" />
          <div>
            <h2 className="text-base font-semibold text-zinc-900">
              Integrazioni Podcast (Spotify &amp; Apple Podcasts)
            </h2>
            <p className="text-xs text-zinc-500">
              Sincronizza automaticamente gli episodi ascoltati nel tuo Tempo
              libero.
            </p>
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="h-44 animate-pulse rounded-xl bg-zinc-100" />
      ) : isError || !status ? (
        <p className="text-xs text-red-600">
          Impossibile caricare lo stato delle integrazioni podcast.
        </p>
      ) : (
        <div className="space-y-6">
          {/* 1. Spotify Section */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-semibold text-zinc-900">Spotify</h3>
                {spotifyStatusBadge}
                {status.spotify.music_ready && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-800">
                    <Music className="h-3 w-3" />
                    Pronto per Musica
                  </span>
                )}
              </div>
            </div>

            {!status.spotify.configured ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-xs leading-relaxed text-amber-900">
                <p className="font-semibold">
                  Credenziali OAuth2 Spotify non ancora configurate.
                </p>
                <p className="mt-1">
                  Per abilitare la sincronizzazione dei podcast da Spotify,
                  imposta{" "}
                  <code className="rounded bg-amber-100 px-1 font-mono">
                    SPOTIFY_CLIENT_ID
                  </code>{" "}
                  e{" "}
                  <code className="rounded bg-amber-100 px-1 font-mono">
                    SPOTIFY_CLIENT_SECRET
                  </code>{" "}
                  nel file{" "}
                  <code className="rounded bg-amber-100 px-1">.env</code>.
                </p>
              </div>
            ) : !status.spotify.connected ? (
              <div className="flex flex-col items-start justify-between gap-3 rounded-xl border border-zinc-200 bg-zinc-50/60 px-4 py-3 sm:flex-row sm:items-center">
                <p className="text-xs text-zinc-600">
                  Collega il tuo account Spotify per importare gli show salvati
                  e l&apos;avanzamento degli episodi ascoltati.
                </p>
                <button
                  type="button"
                  onClick={handleConnectSpotify}
                  disabled={connectingSpotify}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
                >
                  <Headphones className="h-3.5 w-3.5" />
                  {connectingSpotify ? "Reindirizzamento..." : "Collega Spotify"}
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3">
                  <div className="min-w-0 space-y-0.5">
                    <p className="text-sm font-semibold text-emerald-950">
                      Connesso come{" "}
                      {status.spotify.display_name ||
                        status.spotify.email ||
                        "Account Spotify"}
                    </p>
                    {status.spotify.display_name && status.spotify.email && (
                      <p className="text-xs text-emerald-800">
                        {status.spotify.email}
                      </p>
                    )}
                    {status.spotify.last_synced_at && (
                      <p className="text-xs text-emerald-700">
                        Ultimo sync:{" "}
                        {new Date(status.spotify.last_synced_at).toLocaleString(
                          "it-IT"
                        )}
                      </p>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleSyncSpotify}
                      disabled={syncSpotify.isPending}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-white px-3 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-50 disabled:opacity-50"
                    >
                      <RefreshCw
                        className={`h-3.5 w-3.5 ${
                          syncSpotify.isPending ? "animate-spin" : ""
                        }`}
                      />
                      Sincronizza ora
                    </button>
                    <button
                      type="button"
                      onClick={handleDisconnectSpotify}
                      disabled={disconnectSpotify.isPending}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-50"
                    >
                      <Unlink className="h-3.5 w-3.5" />
                      Disconnetti
                    </button>
                  </div>
                </div>

                {status.spotify.last_sync_error && (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                    <span>
                      Ultimo errore sync Spotify:{" "}
                      {status.spotify.last_sync_error}
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* 2. Apple Podcasts (Mac Bridge) + 3. Shared Anti-Noise Filters */}
          <form onSubmit={handleSaveSettings} className="space-y-6">
            <div className="space-y-3 border-t border-zinc-100 pt-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
                    <KeyRound className="h-4 w-4 text-zinc-500" />
                    Apple Podcasts (Mac Bridge)
                  </h3>
                  <p className="text-xs text-zinc-500">
                    Token attuale:{" "}
                    <code className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[11px] text-zinc-700">
                      {status.apple_podcasts.webhook_configured
                        ? status.apple_podcasts.webhook_token_masked
                        : "Non ancora generato"}
                    </code>
                  </p>
                </div>

                <button
                  type="button"
                  onClick={handleRotateAppleToken}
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

              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-zinc-200 bg-zinc-50/70 px-3.5 py-2.5">
                <div>
                  <span className="block text-sm font-medium text-zinc-900">
                    Abilita sync Apple Podcasts
                  </span>
                  <span className="text-xs text-zinc-500">
                    Accetta gli aggiornamenti inviati dallo script locale sul
                    tuo Mac.
                  </span>
                </div>
                <input
                  id="podcast-apple-enabled"
                  type="checkbox"
                  aria-label="Abilita sync Apple Podcasts"
                  checked={appleEnabled}
                  onChange={(e) => setAppleEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-zinc-300"
                />
              </label>

              <div className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2">
                <code className="min-w-0 flex-1 truncate font-mono text-xs text-zinc-800">
                  {status.apple_podcasts.webhook_url}
                </code>
                <button
                  type="button"
                  onClick={() =>
                    handleCopy(status.apple_podcasts.webhook_url, "url")
                  }
                  aria-label="Copia URL webhook Apple Podcasts"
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

              {(status.apple_podcasts.last_synced_at ||
                status.apple_podcasts.client_hostname ||
                status.apple_podcasts.last_counts) && (
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-xl border border-zinc-200/80 bg-zinc-50/60 px-3.5 py-2.5 text-xs text-zinc-600">
                  {status.apple_podcasts.client_hostname && (
                    <span className="inline-flex items-center gap-1 font-medium text-zinc-800">
                      <Laptop className="h-3.5 w-3.5 text-zinc-500" />
                      {status.apple_podcasts.client_hostname}
                    </span>
                  )}
                  {status.apple_podcasts.last_synced_at && (
                    <span>
                      Ultimo sync:{" "}
                      {new Date(
                        status.apple_podcasts.last_synced_at
                      ).toLocaleString("it-IT")}
                    </span>
                  )}
                  {status.apple_podcasts.last_counts && (
                    <span className="inline-flex items-center gap-2 tabular-nums text-[11px]">
                      <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-medium text-emerald-800">
                        {status.apple_podcasts.last_counts.created} creati
                      </span>
                      <span className="rounded bg-sky-50 px-1.5 py-0.5 font-medium text-sky-800">
                        {status.apple_podcasts.last_counts.updated} aggiornati
                      </span>
                      <span className="rounded bg-zinc-100 px-1.5 py-0.5 font-medium text-zinc-600">
                        {status.apple_podcasts.last_counts.skipped} saltati
                      </span>
                    </span>
                  )}
                </div>
              )}

              {rotatedToken && (
                <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/80 p-3.5 text-xs text-amber-950">
                  <div className="flex items-start gap-2">
                    <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                    <div className="min-w-0 flex-1 space-y-2">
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
                          aria-label="Copia token Apple Podcasts"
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

                      <div className="space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-amber-900">
                            Snippet pronto per <code>config.env</code> (Mac):
                          </span>
                          <button
                            type="button"
                            onClick={() =>
                              handleCopy(configEnvSnippet, "snippet")
                            }
                            aria-label="Copia config.env"
                            className="inline-flex items-center gap-1 rounded-md border border-amber-300 bg-white px-2 py-0.5 text-[11px] font-medium text-amber-900 hover:bg-amber-100/60"
                          >
                            {copiedField === "snippet" ? (
                              <Check className="h-3 w-3 text-emerald-600" />
                            ) : (
                              <Copy className="h-3 w-3" />
                            )}
                            Copia config.env
                          </button>
                        </div>
                        <pre className="overflow-x-auto rounded-lg border border-amber-200 bg-white p-2.5 font-mono text-[11px] leading-relaxed text-zinc-800">
                          {configEnvSnippet}
                        </pre>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* 3. Shared Anti-Noise Filters */}
            <div className="space-y-4 border-t border-zinc-100 pt-5">
              <div>
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
                  <SlidersHorizontal className="h-4 w-4 text-zinc-500" />
                  Filtri anti-rumore condivisi
                </h3>
                <p className="text-xs text-zinc-500">
                  Evita di importare episodi aperti per sbaglio o troppo
                  datati. Si applicano sia a Spotify che ad Apple Podcasts.
                </p>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label
                    htmlFor="podcast-lookback-days"
                    className="mb-1 block text-xs font-medium text-zinc-600"
                  >
                    Finestra temporale
                  </label>
                  <select
                    id="podcast-lookback-days"
                    value={lookbackDays}
                    onChange={(e) => setLookbackDays(Number(e.target.value))}
                    className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  >
                    {lookbackOptions.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="podcast-min-minutes"
                    className="mb-1 block text-xs font-medium text-zinc-600"
                  >
                    Ascolto minimo (minuti)
                  </label>
                  <input
                    id="podcast-min-minutes"
                    type="number"
                    min={0}
                    max={120}
                    step={1}
                    value={minPlayedMinutes}
                    onChange={(e) =>
                      setMinPlayedMinutes(Number(e.target.value))
                    }
                    className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="podcast-min-pct"
                    className="mb-1 block text-xs font-medium text-zinc-600"
                  >
                    Percentuale minima (%)
                  </label>
                  <input
                    id="podcast-min-pct"
                    type="number"
                    min={0}
                    max={100}
                    step={1}
                    value={minPlayedPct}
                    onChange={(e) => setMinPlayedPct(Number(e.target.value))}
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
                  {updateSettings.isPending ? "Salvo..." : "Salva impostazioni"}
                </button>
              </div>
            </div>
          </form>
        </div>
      )}
    </section>
  );
}
