"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import type { CoachingContext } from "@/lib/types";

type ToastTone = "info" | "success" | "warning" | "error";

interface ToastItem {
  id: string;
  message: string;
  tone: ToastTone;
}

interface ToastContextValue {
  showToast: (message: string, tone?: ToastTone) => void;
}

const ToastContext = createContext<ToastContextValue>({
  showToast: () => {},
});

export function useToast() {
  return useContext(ToastContext);
}

interface QuickAddModalContextValue {
  isOpen: boolean;
  openModal: () => void;
  closeModal: () => void;
}

const QuickAddModalContext = createContext<QuickAddModalContextValue>({
  isOpen: false,
  openModal: () => {},
  closeModal: () => {},
});

export function useQuickAddModal() {
  return useContext(QuickAddModalContext);
}

interface AiChatContextValue {
  isOpen: boolean;
  openChat: () => void;
  closeChat: () => void;
  toggleChat: () => void;
  coachingContext: CoachingContext | null;
  openCoachingChat: (ctx: CoachingContext) => void;
  clearCoachingContext: () => void;
}

const AiChatContext = createContext<AiChatContextValue>({
  isOpen: false,
  openChat: () => {},
  closeChat: () => {},
  toggleChat: () => {},
  coachingContext: null,
  openCoachingChat: () => {},
  clearCoachingContext: () => {},
});

export function useAiChat() {
  return useContext(AiChatContext);
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            retry: 1,
          },
        },
      })
  );

  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [isQuickAddOpen, setIsQuickAddOpen] = useState(false);
  const [isAiChatOpen, setIsAiChatOpen] = useState(false);
  const [coachingContext, setCoachingContext] = useState<CoachingContext | null>(
    null
  );

  const openCoachingChat = useCallback((ctx: CoachingContext) => {
    setCoachingContext(ctx);
    setIsAiChatOpen(true);
  }, []);

  const clearCoachingContext = useCallback(() => {
    setCoachingContext(null);
  }, []);

  const showToast = useCallback((message: string, tone: ToastTone = "info") => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { id, message, tone }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <ToastContext.Provider value={{ showToast }}>
        <QuickAddModalContext.Provider
          value={{
            isOpen: isQuickAddOpen,
            openModal: () => setIsQuickAddOpen(true),
            closeModal: () => setIsQuickAddOpen(false),
          }}
        >
          <AiChatContext.Provider
            value={{
              isOpen: isAiChatOpen,
              openChat: () => setIsAiChatOpen(true),
              closeChat: () => setIsAiChatOpen(false),
              toggleChat: () => setIsAiChatOpen((v) => !v),
              coachingContext,
              openCoachingChat,
              clearCoachingContext,
            }}
          >
            {children}
          </AiChatContext.Provider>
          {/* Toast Container */}
          <div
            aria-live="polite"
            className="fixed bottom-4 right-4 z-50 flex max-w-sm flex-col gap-2"
          >
            {toasts.map((t) => (
              <div
                key={t.id}
                role="status"
                className={`flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-sm shadow-lg backdrop-blur-sm transition-all ${
                  t.tone === "warning"
                    ? "border-amber-200 bg-amber-50/95 text-amber-900"
                    : t.tone === "error"
                    ? "border-red-200 bg-red-50/95 text-red-900"
                    : t.tone === "success"
                    ? "border-emerald-200 bg-emerald-50/95 text-emerald-900"
                    : "border-zinc-200 bg-white/95 text-zinc-800"
                }`}
              >
                {t.tone === "warning" && (
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                )}
                {t.tone === "success" && (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                )}
                {(t.tone === "info" || t.tone === "error") && (
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-zinc-500" />
                )}
                <span className="flex-1 leading-snug">{t.message}</span>
                <button
                  type="button"
                  onClick={() => dismissToast(t.id)}
                  aria-label="Chiudi notifica"
                  className="rounded p-0.5 text-zinc-400 hover:bg-black/5 hover:text-zinc-600"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </QuickAddModalContext.Provider>
      </ToastContext.Provider>
    </QueryClientProvider>
  );
}
