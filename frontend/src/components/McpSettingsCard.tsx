"use client";

import React, { useState } from "react";
import {
  Bot,
  Check,
  Copy,
  KeyRound,
  Link2,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useToast } from "@/components/Providers";
import {
  useCreateMcpToken,
  useMcpSettings,
  useRevokeMcpClient,
  useRevokeMcpToken,
  useUpdateMcpSettings,
} from "@/lib/hooks";
import type { McpScopeType } from "@/lib/types";

function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "Mai usato";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "—";
  return new Intl.DateTimeFormat("it-IT", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(dt);
}

export function McpSettingsCard() {
  const { showToast } = useToast();
  const { data: settings, isLoading, isError } = useMcpSettings();
  const updateSettings = useUpdateMcpSettings();
  const createToken = useCreateMcpToken();
  const revokeToken = useRevokeMcpToken();
  const revokeClient = useRevokeMcpClient();

  const [tokenName, setTokenName] = useState("");
  const [tokenScope, setTokenScope] = useState<McpScopeType>("read write");
  const [createdSecret, setCreatedSecret] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<"url" | "token" | null>(null);

  const handleCopy = async (text: string, which: "url" | "token") => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(which);
      setTimeout(() => setCopiedKey(null), 2000);
      showToast(
        which === "url" ? "URL MCP copiato!" : "Token copiato negli appunti!",
        "success"
      );
    } catch {
      showToast("Impossibile copiare negli appunti", "error");
    }
  };

  const handleToggle = async (field: "enabled" | "read_only", next: boolean) => {
    try {
      await updateSettings.mutateAsync({ [field]: next });
      showToast(
        field === "enabled"
          ? next
            ? "Server MCP abilitato"
            : "Server MCP disabilitato"
          : next
            ? "Modalità sola lettura attivata"
            : "Scrittura via MCP riabilitata",
        "success"
      );
    } catch {
      showToast("Impossibile aggiornare le impostazioni MCP", "error");
    }
  };

  const handleCreateToken = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = tokenName.trim();
    if (!cleaned) return;
    try {
      const res = await createToken.mutateAsync({
        name: cleaned,
        scope: tokenScope,
      });
      setCreatedSecret(res.token);
      setTokenName("");
      showToast(`Token "${res.item.name}" creato`, "success");
    } catch {
      showToast("Impossibile creare il token", "error");
    }
  };

  const handleRevokeToken = async (id: string, name: string) => {
    try {
      await revokeToken.mutateAsync(id);
      showToast(`Token "${name}" revocato`, "info");
    } catch {
      showToast("Impossibile revocare il token", "error");
    }
  };

  const handleRevokeClient = async (clientId: string, clientName: string) => {
    try {
      await revokeClient.mutateAsync(clientId);
      showToast(`Accesso revocato per ${clientName}`, "info");
    } catch {
      showToast("Impossibile revocare il client OAuth", "error");
    }
  };

  return (
    <section
      aria-label="Integrazione Chatbot Esterni (MCP)"
      className="rounded-xl border border-zinc-200 bg-white p-5 shadow-xs space-y-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-violet-100 text-violet-700">
            <Bot className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-zinc-900">
              Chatbot Esterni (Server MCP)
            </h2>
            <p className="text-xs text-zinc-500">
              Collega Claude, ChatGPT, Gemini CLI o altri client MCP a Itera via
              OAuth 2.1 o Personal Access Token.
            </p>
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="h-28 animate-pulse rounded-lg bg-zinc-100" />
      ) : isError || !settings ? (
        <p className="text-xs text-red-600">
          Impossibile caricare la configurazione MCP.
        </p>
      ) : (
        <div className="space-y-5">
          {/* Endpoint URL */}
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-zinc-700">
              Endpoint MCP Remoto (Streamable HTTP)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={settings.mcp_url}
                aria-label="URL endpoint MCP"
                className="w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 font-mono text-xs text-zinc-800"
              />
              <button
                type="button"
                onClick={() => handleCopy(settings.mcp_url, "url")}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
              >
                {copiedKey === "url" ? (
                  <Check className="h-3.5 w-3.5 text-emerald-600" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
                Copia URL
              </button>
            </div>
            <p className="text-[11px] text-zinc-500">
              Su <strong>Claude.ai</strong> e <strong>ChatGPT</strong> aggiungi
              questo URL come connettore MCP remoto (OAuth 2.1 automatico). Su{" "}
              <strong>Claude Desktop / Gemini CLI / Cursor</strong> puoi usare
              anche un Personal Access Token nell&apos;header{" "}
              <code className="rounded bg-zinc-100 px-1 py-0.5">
                Authorization: Bearer &lt;token&gt;
              </code>
              .
            </p>
          </div>

          {/* Global Guardrails */}
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-zinc-200 bg-zinc-50/70 px-3.5 py-3">
              <div>
                <span className="block text-xs font-semibold text-zinc-900">
                  Server MCP attivo
                </span>
                <span className="text-[11px] text-zinc-500">
                  Disabilita per bloccare subito tutte le connessioni esterne.
                </span>
              </div>
              <input
                type="checkbox"
                checked={settings.enabled}
                disabled={updateSettings.isPending}
                onChange={(e) => handleToggle("enabled", e.target.checked)}
                aria-label="Server MCP attivo"
                className="h-4 w-4 rounded border-zinc-300 text-zinc-900"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-zinc-200 bg-zinc-50/70 px-3.5 py-3">
              <div>
                <span className="block text-xs font-semibold text-zinc-900">
                  Modalità sola lettura
                </span>
                <span className="text-[11px] text-zinc-500">
                  Consente solo query di lettura; blocca creazioni e modifiche.
                </span>
              </div>
              <input
                type="checkbox"
                checked={settings.read_only}
                disabled={updateSettings.isPending}
                onChange={(e) => handleToggle("read_only", e.target.checked)}
                aria-label="Modalità sola lettura MCP"
                className="h-4 w-4 rounded border-zinc-300 text-zinc-900"
              />
            </label>
          </div>

          {/* Connected OAuth Clients */}
          <div className="space-y-2.5 border-t border-zinc-100 pt-4">
            <div className="flex items-center gap-2">
              <Link2 className="h-4 w-4 text-zinc-500" />
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-600">
                Client OAuth connessi ({settings.oauth_clients.length})
              </h3>
            </div>
            {settings.oauth_clients.length === 0 ? (
              <p className="text-xs text-zinc-500">
                Nessun chatbot collegato via OAuth 2.1. Quando connetti Claude o
                ChatGPT comparirà qui.
              </p>
            ) : (
              <div className="space-y-2">
                {settings.oauth_clients.map((cl) => (
                  <div
                    key={cl.client_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-200 px-3 py-2.5"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-zinc-900">
                        {cl.client_name}
                      </p>
                      <p className="text-[11px] text-zinc-500">
                        Ultimo utilizzo: {formatShortDate(cl.last_used_at)} ·
                        Token attivi: {cl.active_tokens_count}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={revokeClient.isPending}
                      onClick={() =>
                        handleRevokeClient(cl.client_id, cl.client_name)
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-40"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Revoca accesso
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Personal Access Tokens */}
          <div className="space-y-3 border-t border-zinc-100 pt-4">
            <div className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-zinc-500" />
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-600">
                Personal Access Token (Desktop / CLI)
              </h3>
            </div>

            {createdSecret && (
              <div
                role="status"
                className="rounded-lg border border-amber-300 bg-amber-50 p-3 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-900">
                    <ShieldAlert className="h-4 w-4 text-amber-700" />
                    Copia ora il tuo token: non verrà più mostrato!
                  </div>
                  <button
                    type="button"
                    onClick={() => setCreatedSecret(null)}
                    className="text-[11px] font-medium text-amber-800 hover:underline"
                  >
                    Nascondi
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <code className="flex-1 overflow-x-auto rounded border border-amber-200 bg-white px-2.5 py-1.5 font-mono text-xs text-zinc-900">
                    {createdSecret}
                  </code>
                  <button
                    type="button"
                    onClick={() => handleCopy(createdSecret, "token")}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-amber-700 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-amber-800"
                  >
                    {copiedKey === "token" ? (
                      <Check className="h-3.5 w-3.5" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                    Copia token
                  </button>
                </div>
              </div>
            )}

            <form
              onSubmit={handleCreateToken}
              className="flex flex-col gap-2 sm:flex-row"
            >
              <input
                type="text"
                value={tokenName}
                onChange={(e) => setTokenName(e.target.value)}
                placeholder="Nome client (es. Gemini CLI, Claude Desktop)"
                aria-label="Nome nuovo token MCP"
                className="flex-1 rounded-lg border border-zinc-200 px-3 py-2 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
              <select
                value={tokenScope}
                onChange={(e) => setTokenScope(e.target.value as McpScopeType)}
                aria-label="Permessi token MCP"
                className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs text-zinc-800"
              >
                <option value="read write">Lettura + Scrittura</option>
                <option value="read">Solo lettura</option>
              </select>
              <button
                type="submit"
                disabled={createToken.isPending || !tokenName.trim()}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
              >
                <Plus className="h-3.5 w-3.5" />
                Genera token
              </button>
            </form>

            {settings.personal_tokens.length > 0 && (
              <div className="space-y-2">
                {settings.personal_tokens.map((tok) => (
                  <div
                    key={tok.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-200 px-3 py-2"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-zinc-900">
                          {tok.name}
                        </span>
                        <code className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[10px] text-zinc-600">
                          {tok.token_prefix}…
                        </code>
                        <span className="inline-flex items-center gap-1 rounded-full border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[10px] font-medium text-zinc-600">
                          <ShieldCheck className="h-3 w-3 text-emerald-600" />
                          {tok.scope === "read" ? "Solo lettura" : "Lettura + Scrittura"}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-zinc-500">
                        Ultimo utilizzo: {formatShortDate(tok.last_used_at)}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={revokeToken.isPending}
                      onClick={() => handleRevokeToken(tok.id, tok.name)}
                      className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-40"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Revoca
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
