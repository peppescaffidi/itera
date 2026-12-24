"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AlertCircle, Bot, CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import type { McpScopeType, OAuthConsentInfoOut } from "@/lib/types";

function McpAuthorizeContent() {
  const searchParams = useSearchParams();
  const consentToken = searchParams.get("consent_token") ?? "";

  const [info, setInfo] = useState<OAuthConsentInfoOut | null>(null);
  const [selectedScope, setSelectedScope] = useState<McpScopeType>("read write");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    if (!consentToken) {
      setError("Richiesta di autorizzazione non valida: token mancante.");
      setLoading(false);
      return;
    }

    api
      .getMcpOAuthConsentInfo(consentToken)
      .then((data) => {
        if (!active) return;
        setInfo(data);
        setSelectedScope(data.scope === "read" ? "read" : "read write");
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : "Richiesta scaduta o non valida. Riprova dal chatbot."
        );
        setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [consentToken]);

  const handleDecision = async (approve: boolean) => {
    setSubmitting(true);
    setError(null);
    try {
      const res = approve
        ? await api.approveMcpOAuthConsent(consentToken, selectedScope)
        : await api.denyMcpOAuthConsent(consentToken);
      window.location.assign(res.redirect_url);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Impossibile completare la richiesta di autorizzazione."
      );
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-lg py-8">
      <div className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm space-y-5">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-violet-100 text-violet-700">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-zinc-900">
              Autorizza accesso a Itera
            </h1>
            <p className="text-xs text-zinc-500">
              Connessione OAuth 2.1 al server MCP personale
            </p>
          </div>
        </div>

        {loading ? (
          <div className="h-32 animate-pulse rounded-xl bg-zinc-100" />
        ) : error ? (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs text-red-700"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        ) : info ? (
          <div className="space-y-4">
            <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-4 space-y-1.5">
              <p className="text-sm font-semibold text-zinc-900">
                {info.client_name}
              </p>
              <p className="text-xs text-zinc-600">
                sta richiedendo l&apos;accesso al tuo workspace Itera (redirect
                verso <code className="font-mono">{info.redirect_host}</code>).
              </p>
            </div>

            {!info.mcp_enabled && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                Il server MCP è attualmente disabilitato nelle Impostazioni di
                Itera. Riabilitalo per permettere l&apos;uso del token.
              </div>
            )}

            {info.read_only_mode && (
              <div className="rounded-xl border border-sky-200 bg-sky-50 p-3 text-xs text-sky-900">
                La modalità globale <strong>Sola lettura</strong> è attiva: il
                client potrà leggere i tuoi dati ma non creare o modificare
                elementi finché resta attiva.
              </div>
            )}

            <div className="space-y-2">
              <span className="block text-xs font-semibold uppercase tracking-wider text-zinc-500">
                Permessi da concedere
              </span>
              <label className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-zinc-200 p-3 hover:bg-zinc-50">
                <input
                  type="radio"
                  name="mcp-scope"
                  value="read write"
                  checked={selectedScope === "read write"}
                  onChange={() => setSelectedScope("read write")}
                  className="mt-0.5"
                />
                <div>
                  <span className="block text-xs font-semibold text-zinc-900">
                    Lettura e scrittura sicura
                  </span>
                  <span className="text-[11px] text-zinc-500">
                    Legge task, calendario, obiettivi e tempo libero; può creare
                    task, corsi e proposte &ldquo;Da approvare&rdquo; (nessuna
                    eliminazione definitiva).
                  </span>
                </div>
              </label>

              <label className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-zinc-200 p-3 hover:bg-zinc-50">
                <input
                  type="radio"
                  name="mcp-scope"
                  value="read"
                  checked={selectedScope === "read"}
                  onChange={() => setSelectedScope("read")}
                  className="mt-0.5"
                />
                <div>
                  <span className="block text-xs font-semibold text-zinc-900">
                    Solo lettura
                  </span>
                  <span className="text-[11px] text-zinc-500">
                    Può consultare task, calendario, obiettivi e libreria tempo
                    libero senza apportare modifiche.
                  </span>
                </div>
              </label>
            </div>

            <div className="flex items-center gap-1.5 text-[11px] text-zinc-500">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
              Puoi revocare questo client in qualsiasi momento da Impostazioni.
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                disabled={submitting}
                onClick={() => handleDecision(false)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-4 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-40"
              >
                <XCircle className="h-4 w-4 text-zinc-500" />
                Nega
              </button>
              <button
                type="button"
                disabled={submitting || !info.mcp_enabled}
                onClick={() => handleDecision(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
              >
                <CheckCircle2 className="h-4 w-4" />
                {submitting ? "Autorizzazione…" : "Autorizza"}
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export default function McpAuthorizePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-lg py-8">
          <div className="h-48 animate-pulse rounded-2xl bg-zinc-200/60" />
        </div>
      }
    >
      <McpAuthorizeContent />
    </Suspense>
  );
}
