"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Bot,
  Check,
  Send,
  Settings,
  Sparkles,
  Trash2,
  User,
  Wand2,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  useAIChatHistory,
  useAISettings,
  useAnnualPlan,
  useAreas,
  useClearAIChat,
  useGoalCoachDraft,
  useInvalidateGtd,
  useSendAIChat,
} from "@/lib/hooks";
import type {
  AIMessageOut,
  GoalCoachDraftResponse,
  SmartActionItem,
} from "@/lib/types";
import { useAiChat, useToast } from "./Providers";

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
  const [draft, setDraft] = useState<GoalCoachDraftResponse | null>(null);
  const [isApplyingDraft, setIsApplyingDraft] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const { coachingContext, clearCoachingContext } = useAiChat();
  const sessionId = coachingContext
    ? `goal_coach_${coachingContext.year}_${coachingContext.mode}${
        coachingContext.quarterNumber ? `_q${coachingContext.quarterNumber}` : ""
      }`
    : "default";

  const { data: settings } = useAISettings();
  const { data: messages = EMPTY_MESSAGES, isLoading } = useAIChatHistory(
    sessionId,
    open
  );
  const sendChat = useSendAIChat(
    sessionId,
    coachingContext
      ? {
          coaching_mode: coachingContext.mode,
          year: coachingContext.year,
          quarter_number: coachingContext.quarterNumber ?? null,
        }
      : undefined
  );
  const clearChat = useClearAIChat(sessionId);
  const generateDraft = useGoalCoachDraft();
  const invalidateGtd = useInvalidateGtd();
  const { data: areas = [] } = useAreas();
  const { data: annualPlan } = useAnnualPlan(
    coachingContext?.year ?? new Date().getFullYear()
  );
  const { showToast } = useToast();

  useEffect(() => {
    setDraft(null);
    setErrorMessage(null);
  }, [sessionId]);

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
      setDraft(null);
      setErrorMessage(null);
      showToast("Cronologia chat pulita", "info");
    } catch {
      showToast("Impossibile pulire la chat", "error");
    }
  };

  const handleGenerateDraft = async () => {
    if (!coachingContext || generateDraft.isPending) return;
    setErrorMessage(null);
    try {
      const res = await generateDraft.mutateAsync({
        coaching_mode: coachingContext.mode,
        session_id: sessionId,
        year: coachingContext.year,
        quarter_number: coachingContext.quarterNumber ?? null,
      });
      setDraft(res);
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Impossibile generare la bozza dal Coach AI";
      setErrorMessage(msg);
    }
  };

  const handleApplyDraft = async () => {
    if (!draft || !coachingContext || isApplyingDraft) return;
    setIsApplyingDraft(true);
    setErrorMessage(null);
    const year = coachingContext.year;
    try {
      if (draft.annual_plan_patch) {
        await api.updateAnnualPlan(year, draft.annual_plan_patch);
      }

      if (draft.quarter_patch) {
        const qNum =
          draft.quarter_patch.quarter_number ??
          coachingContext.quarterNumber ??
          1;
        if (draft.quarter_patch.quarterly_review) {
          await api.updateQuarterlyReview(
            year,
            qNum,
            draft.quarter_patch.quarterly_review
          );
        } else {
          await api.updateQuarter(year, qNum, {
            theme: draft.quarter_patch.theme,
            notes: draft.quarter_patch.notes,
            micro_goals: draft.quarter_patch.micro_goals,
            weekly_hours_budget: draft.quarter_patch.weekly_hours_budget,
          });
        }
      }

      if (draft.suggested_goals && draft.suggested_goals.length > 0) {
        for (const sg of draft.suggested_goals) {
          const matchedArea = sg.area_name
            ? areas.find(
                (a) =>
                  a.name.toLowerCase() === sg.area_name!.trim().toLowerCase()
              )
            : undefined;
          const matchedQuarter =
            sg.quarter_number && annualPlan
              ? annualPlan.quarters.find(
                  (q) => q.quarter_number === sg.quarter_number
                )
              : undefined;
          await api.createGoal({
            year,
            title: sg.title,
            area_id: matchedArea?.id ?? null,
            quarter_id: matchedQuarter?.id ?? null,
            expected_outcome: sg.expected_outcome ?? null,
            is_domino: sg.is_domino ?? false,
            target_value: sg.target_value ?? null,
            unit: sg.unit ?? null,
            status: sg.status ?? "active",
          });
        }
      }

      if (
        draft.suggested_smart_actions &&
        draft.suggested_smart_actions.length > 0 &&
        annualPlan
      ) {
        const actionsByGoalId = new Map<string, SmartActionItem[]>();
        for (const sa of draft.suggested_smart_actions) {
          const targetGoal =
            (sa.goal_id
              ? annualPlan.goals.find((g) => g.id === sa.goal_id)
              : undefined) ??
            (sa.goal_title
              ? annualPlan.goals.find(
                  (g) =>
                    g.title.toLowerCase() ===
                    sa.goal_title!.trim().toLowerCase()
                )
              : undefined);
          if (!targetGoal) continue;
          const current =
            actionsByGoalId.get(targetGoal.id) ?? [...targetGoal.smart_actions];
          current.push({
            id: `sa-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            text: sa.text,
            completed: false,
            due_date: sa.due_date ?? null,
            estimated_hours: sa.estimated_hours ?? null,
            is_specific_measurable: sa.is_specific_measurable ?? true,
            is_realistic: sa.is_realistic ?? true,
          });
          actionsByGoalId.set(targetGoal.id, current);
        }
        for (const [goalId, smart_actions] of actionsByGoalId.entries()) {
          await api.updateGoal(goalId, { smart_actions });
        }
      }

      invalidateGtd();
      setDraft(null);
      showToast("Bozza applicata ai campi con successo!", "success");
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Errore nell'applicazione della bozza";
      setErrorMessage(msg);
      showToast("Errore nell'applicazione della bozza", "error");
    } finally {
      setIsApplyingDraft(false);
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

        {/* Coaching Mode Banner */}
        {coachingContext && (
          <div className="border-b border-indigo-100 bg-indigo-50/70 px-4 py-2.5 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-900">
                <Sparkles className="h-3.5 w-3.5 text-indigo-600" />
                <span>Coach AI · {coachingContext.title}</span>
              </div>
              <button
                type="button"
                onClick={clearCoachingContext}
                className="text-[11px] font-medium text-indigo-600 hover:text-indigo-800"
              >
                Esci da Coach
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => handleSend("Iniziamo questo passo")}
                disabled={sendChat.isPending}
                className="rounded-md border border-indigo-200 bg-white px-2.5 py-1 text-[11px] font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-50"
              >
                Iniziamo questo passo
              </button>
              <button
                type="button"
                onClick={() => void handleGenerateDraft()}
                disabled={generateDraft.isPending || messages.length === 0}
                className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
              >
                <Wand2 className="h-3 w-3" />
                {generateDraft.isPending ? "Generazione..." : "Genera bozza"}
              </button>
            </div>

            {draft && (
              <div className="rounded-lg border border-emerald-200 bg-white p-2.5 text-xs space-y-2">
                <div className="font-semibold text-emerald-800">
                  Bozza pronta per l&apos;applicazione
                </div>
                <p className="text-zinc-600">{draft.summary}</p>
                <div className="flex flex-wrap gap-1 text-[10px] text-zinc-500">
                  {draft.annual_plan_patch && (
                    <span className="rounded bg-zinc-100 px-1.5 py-0.5">
                      Piano annuale
                    </span>
                  )}
                  {draft.quarter_patch && (
                    <span className="rounded bg-zinc-100 px-1.5 py-0.5">
                      Trimestre / Review
                    </span>
                  )}
                  {draft.suggested_goals && draft.suggested_goals.length > 0 && (
                    <span className="rounded bg-zinc-100 px-1.5 py-0.5">
                      {draft.suggested_goals.length} obiettivi
                    </span>
                  )}
                  {draft.suggested_smart_actions &&
                    draft.suggested_smart_actions.length > 0 && (
                      <span className="rounded bg-zinc-100 px-1.5 py-0.5">
                        {draft.suggested_smart_actions.length} azioni SMART
                      </span>
                    )}
                </div>
                <div className="flex items-center gap-2 pt-0.5">
                  <button
                    type="button"
                    onClick={() => void handleApplyDraft()}
                    disabled={isApplyingDraft}
                    className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <Check className="h-3 w-3" />
                    {isApplyingDraft
                      ? "Applicazione..."
                      : "Applica bozza ai campi"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setDraft(null)}
                    className="rounded-md px-2 py-1 text-[11px] text-zinc-500 hover:bg-zinc-100"
                  >
                    Scarta
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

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
