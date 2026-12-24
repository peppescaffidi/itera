"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Bot,
  Send,
  Settings,
  Trash2,
  User,
  Wand2,
  X,
} from "lucide-react";
import {
  useAIChatHistory,
  useAISettings,
  useClearAIChat,
  useSendAIChat,
} from "@/lib/hooks";
import type { AIMessageOut } from "@/lib/types";
import { useToast } from "./Providers";

interface AiChatSidebarProps {
  open: boolean;
  onClose: () => void;
}

const EMPTY_MESSAGES: AIMessageOut[] = [];

const QUICK_PROMPTS = [
  "Ho 30 minuti e poca energia, cosa faccio?",
  "Quali task sono più allineati ai miei obiettivi?",
  "Riassumi le mie scadenze di oggi e domani.",
  "Cosa posso fare stasera? Consigliami qualcosa per rilassarmi",
];

export function AiChatSidebar({ open, onClose }: AiChatSidebarProps) {
  const [input, setInput] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const { data: settings } = useAISettings();
  const { data: messages = EMPTY_MESSAGES, isLoading } = useAIChatHistory(
    "default",
    open
  );
  const sendChat = useSendAIChat("default");
  const clearChat = useClearAIChat("default");
  const { showToast } = useToast();

  useEffect(() => {
    if (open && bottomRef.current && typeof bottomRef.current.scrollIntoView === "function") {
      bottomRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, open]);

  if (!open) return null;

  const handleSend = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || sendChat.isPending) return;
    setErrorMessage(null);
    setInput("");
    try {
      await sendChat.mutateAsync(trimmed);
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Errore di comunicazione con il provider AI";
      setErrorMessage(msg);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    handleSend(input);
  };

  const handleClear = async () => {
    try {
      await clearChat.mutateAsync();
      setErrorMessage(null);
      showToast("Cronologia chat pulita", "info");
    } catch {
      showToast("Impossibile pulire la chat", "error");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/20 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <aside
        role="dialog"
        aria-label="Assistente AI"
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-md flex-col border-l border-zinc-200 bg-white shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-zinc-100 px-4 py-3.5">
          <div className="flex items-center gap-2">
            <Wand2 className="h-4 w-4 text-indigo-600" />
            <div>
              <h2 className="text-sm font-semibold text-zinc-900">
                Assistente AI
              </h2>
              {settings && (
                <span className="text-[11px] text-zinc-500">
                  {settings.provider} · {settings.model}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={handleClear}
              disabled={clearChat.isPending}
              title="Pulisci chat"
              aria-label="Pulisci chat"
              className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
            >
              <Trash2 className="h-4 w-4" />
            </button>
            <Link
              href="/settings"
              onClick={onClose}
              title="Impostazioni AI"
              aria-label="Impostazioni AI"
              className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
            >
              <Settings className="h-4 w-4" />
            </Link>
            <button
              type="button"
              onClick={onClose}
              aria-label="Chiudi Assistente AI"
              className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {isLoading ? (
            <div className="space-y-2">
              <div className="h-12 w-3/4 animate-pulse rounded-xl bg-zinc-100" />
              <div className="ml-auto h-10 w-2/3 animate-pulse rounded-xl bg-indigo-50" />
            </div>
          ) : messages.length === 0 ? (
            <div className="space-y-3 py-6 text-center">
              <Bot className="mx-auto h-8 w-8 text-indigo-500" />
              <p className="text-xs text-zinc-500">
                Chiedi qualsiasi cosa sui tuoi task, obiettivi, impegni in
                calendario o priorità di oggi.
              </p>
              <div className="space-y-1.5 pt-2 text-left">
                {QUICK_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => handleSend(p)}
                    className="block w-full rounded-lg border border-zinc-200 bg-zinc-50/70 px-3 py-2 text-xs text-zinc-700 transition-colors hover:bg-zinc-100"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`flex gap-2.5 ${
                  m.role === "user" ? "justify-end" : "justify-start"
                }`}
              >
                {m.role === "assistant" && (
                  <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-indigo-600">
                    <Bot className="h-3.5 w-3.5" />
                  </span>
                )}
                <div
                  className={`max-w-[82%] rounded-2xl px-3.5 py-2 text-xs leading-relaxed whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-zinc-900 text-white"
                      : "border border-zinc-200 bg-zinc-50 text-zinc-800"
                  }`}
                >
                  {m.content}
                </div>
                {m.role === "user" && (
                  <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-zinc-200 text-zinc-600">
                    <User className="h-3.5 w-3.5" />
                  </span>
                )}
              </div>
            ))
          )}

          {sendChat.isPending && (
            <div className="flex items-center gap-2 text-xs text-zinc-400">
              <Bot className="h-4 w-4 animate-pulse text-indigo-500" />
              Sto pensando...
            </div>
          )}

          {errorMessage && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800">
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                <div className="space-y-1">
                  <p>{errorMessage}</p>
                  <Link
                    href="/settings"
                    onClick={onClose}
                    className="inline-block font-semibold underline hover:text-red-900"
                  >
                    Verifica configurazione provider in Impostazioni →
                  </Link>
                </div>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <form
          onSubmit={handleSubmit}
          className="border-t border-zinc-100 p-3 flex items-center gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Chiedi all'assistente AI..."
            aria-label="Messaggio assistente AI"
            className="flex-1 rounded-xl border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
          />
          <button
            type="submit"
            disabled={!input.trim() || sendChat.isPending}
            aria-label="Invia messaggio"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-zinc-900 text-white hover:bg-zinc-800 disabled:opacity-40"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </aside>
    </div>
  );
}
