"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Calendar,
  CheckCircle2,
  Save,
  Trophy,
  Wand2,
} from "lucide-react";
import { useUpdateQuarterlyReview } from "@/lib/hooks";
import type {
  AnnualPlanOut,
  QuarterlyGoalAssessment,
  QuarterlyReviewData,
} from "@/lib/types";
import { useAiChat, useToast } from "../Providers";

function normalizeList(items: string[] | undefined): string[] {
  const arr = [...(items ?? [])];
  while (arr.length < 3) arr.push("");
  return arr.slice(0, 3);
}

export function QuarterlyReviewTab({ plan }: { plan: AnnualPlanOut }) {
  const [quarterNumber, setQuarterNumber] = useState<number>(1);
  const updateReview = useUpdateQuarterlyReview(plan.year);
  const { showToast } = useToast();
  const { openCoachingChat } = useAiChat();

  const currentQuarter = useMemo(
    () => plan.quarters.find((q) => q.quarter_number === quarterNumber),
    [plan.quarters, quarterNumber]
  );

  const quarterGoals = useMemo(
    () =>
      plan.goals.filter(
        (g) => g.quarter_id === currentQuarter?.id && g.status !== "someday"
      ),
    [plan.goals, currentQuarter]
  );

  const [freeWriting, setFreeWriting] = useState("");
  const [assessments, setAssessments] = useState<
    Record<string, QuarterlyGoalAssessment>
  >({});
  const [wins, setWins] = useState<string[]>(["", "", ""]);
  const [challenges, setChallenges] = useState<string[]>(["", "", ""]);
  const [feelingsAndTitleCheck, setFeelingsAndTitleCheck] = useState("");
  const [mentorsAndVision, setMentorsAndVision] = useState("");
  const [applyGoalMoves, setApplyGoalMoves] = useState(true);

  useEffect(() => {
    const rev: QuarterlyReviewData | null | undefined =
      currentQuarter?.quarterly_review;
    setFreeWriting(rev?.free_writing ?? "");
    const map: Record<string, QuarterlyGoalAssessment> = {};
    for (const g of quarterGoals) {
      const existing = rev?.goal_assessments?.find((a) => a.goal_id === g.id);
      map[g.id] = existing ?? {
        goal_id: g.id,
        outcome: g.status === "completed" ? "achieved" : "partial",
        obstacles: "",
        next_action: "",
        moved_to_quarter: null,
        moved_to_someday: false,
      };
    }
    setAssessments(map);
    setWins(normalizeList(rev?.wins));
    setChallenges(normalizeList(rev?.challenges));
    setFeelingsAndTitleCheck(rev?.feelings_and_title_check ?? "");
    setMentorsAndVision(rev?.mentors_and_vision ?? "");
  }, [currentQuarter, quarterGoals]);

  const handleSave = async (status: "draft" | "completed") => {
    try {
      await updateReview.mutateAsync({
        quarterNumber,
        data: {
          status,
          free_writing: freeWriting.trim() || null,
          goal_assessments: Object.values(assessments),
          wins: wins.map((w) => w.trim()).filter(Boolean),
          challenges: challenges.map((c) => c.trim()).filter(Boolean),
          feelings_and_title_check: feelingsAndTitleCheck.trim() || null,
          mentors_and_vision: mentorsAndVision.trim() || null,
          apply_goal_moves: status === "completed" && applyGoalMoves,
        },
      });
      showToast(
        status === "completed"
          ? `Review Q${quarterNumber} completata!`
          : `Bozza review Q${quarterNumber} salvata`,
        "success"
      );
    } catch {
      showToast("Errore nel salvataggio della review trimestrale", "error");
    }
  };

  const reviewStatus = currentQuarter?.quarterly_review?.status ?? "draft";

  return (
    <div className="space-y-6">
      {/* Header + Quarter Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-200/80 bg-indigo-50/40 px-4 py-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-zinc-900">
              Review Trimestrale (90 min) · Q{quarterNumber}
            </h2>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                reviewStatus === "completed"
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-zinc-200 text-zinc-700"
              }`}
            >
              {reviewStatus === "completed" ? "Completata" : "Bozza"}
            </span>
          </div>
          {currentQuarter?.review_date && (
            <div className="inline-flex items-center gap-1 text-xs text-zinc-500">
              <Calendar className="h-3 w-3" />
              Data pianificata: {currentQuarter.review_date}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-zinc-200 bg-white p-0.5 text-xs">
            {[1, 2, 3, 4].map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => setQuarterNumber(q)}
                className={`rounded-md px-2.5 py-1 font-semibold transition-colors ${
                  quarterNumber === q
                    ? "bg-zinc-900 text-white"
                    : "text-zinc-600 hover:bg-zinc-100"
                }`}
              >
                Q{q}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() =>
              openCoachingChat({
                mode: "quarterly_review",
                year: plan.year,
                quarterNumber,
                title: `Review Trimestrale Q${quarterNumber}`,
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-50"
          >
            <Wand2 className="h-3.5 w-3.5" />
            Coach AI — Review Trimestrale
          </button>
        </div>
      </div>

      {/* 1. Free writing */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2">
        <h3 className="text-sm font-semibold text-zinc-900">
          1. Scrittura libera (15 min)
        </h3>
        <p className="text-xs text-zinc-500">
          Come ti senti rispetto a questo trimestre? Cosa emerge senza filtri?
        </p>
        <textarea
          rows={4}
          value={freeWriting}
          onChange={(e) => setFreeWriting(e.target.value)}
          placeholder="Scrivi liberamente sul trimestre appena concluso..."
          className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900"
        />
      </section>

      {/* 2. Goal assessments */}
      <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-3">
        <h3 className="text-sm font-semibold text-zinc-900">
          2. Bilancio obiettivi Q{quarterNumber}
        </h3>
        {quarterGoals.length === 0 ? (
          <p className="text-xs text-zinc-400">
            Nessun obiettivo assegnato a Q{quarterNumber}.
          </p>
        ) : (
          <div className="space-y-3">
            {quarterGoals.map((g) => {
              const a = assessments[g.id] ?? {
                goal_id: g.id,
                outcome: "partial",
              };
              const updateA = (patch: Partial<QuarterlyGoalAssessment>) =>
                setAssessments((prev) => ({
                  ...prev,
                  [g.id]: { ...a, ...patch },
                }));

              return (
                <div
                  key={g.id}
                  className="rounded-lg border border-zinc-200/80 bg-zinc-50/50 p-3 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-zinc-900">
                      {g.title}
                    </span>
                    <div className="flex items-center gap-1">
                      {(
                        [
                          { val: "achieved", label: "✅ Raggiunto" },
                          { val: "partial", label: "➖ A metà" },
                          { val: "missed", label: "❌ No" },
                        ] as const
                      ).map((opt) => (
                        <button
                          key={opt.val}
                          type="button"
                          onClick={() => updateA({ outcome: opt.val })}
                          className={`rounded-md px-2 py-1 text-xs font-medium ${
                            a.outcome === opt.val
                              ? "bg-zinc-900 text-white"
                              : "bg-white text-zinc-600 ring-1 ring-zinc-200"
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="grid gap-2 sm:grid-cols-3">
                    <input
                      type="text"
                      value={a.obstacles ?? ""}
                      onChange={(e) => updateA({ obstacles: e.target.value })}
                      placeholder="Ostacoli incontrati"
                      className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                    />
                    <input
                      type="text"
                      value={a.next_action ?? ""}
                      onChange={(e) => updateA({ next_action: e.target.value })}
                      placeholder="Cosa cambio / prossima azione"
                      className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-xs text-zinc-700"
                    />
                    <div className="flex items-center gap-1.5">
                      {quarterNumber < 4 && (
                        <button
                          type="button"
                          onClick={() =>
                            updateA({
                              moved_to_quarter:
                                a.moved_to_quarter === quarterNumber + 1
                                  ? null
                                  : quarterNumber + 1,
                              moved_to_someday: false,
                            })
                          }
                          className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                            a.moved_to_quarter === quarterNumber + 1
                              ? "bg-indigo-600 text-white"
                              : "bg-white text-zinc-700 ring-1 ring-zinc-200"
                          }`}
                        >
                          Sposta a Q{quarterNumber + 1}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() =>
                          updateA({
                            moved_to_someday: !a.moved_to_someday,
                            moved_to_quarter: null,
                          })
                        }
                        className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                          a.moved_to_someday
                            ? "bg-violet-600 text-white"
                            : "bg-white text-zinc-700 ring-1 ring-zinc-200"
                        }`}
                      >
                        Un giorno forse
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* 3. Wins & Challenges */}
      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2.5">
          <div className="flex items-center gap-2">
            <Trophy className="h-4 w-4 text-emerald-600" />
            <h3 className="text-sm font-semibold text-zinc-900">
              3 Successi del trimestre
            </h3>
          </div>
          {wins.map((w, idx) => (
            <input
              key={idx}
              type="text"
              value={w}
              onChange={(e) =>
                setWins((prev) =>
                  prev.map((item, i) => (i === idx ? e.target.value : item))
                )
              }
              placeholder={`Successo #${idx + 1}`}
              className="w-full rounded-md border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-800"
            />
          ))}
        </section>

        <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2.5">
          <h3 className="text-sm font-semibold text-zinc-900">
            3 Sfide principali
          </h3>
          {challenges.map((c, idx) => (
            <input
              key={idx}
              type="text"
              value={c}
              onChange={(e) =>
                setChallenges((prev) =>
                  prev.map((item, i) => (i === idx ? e.target.value : item))
                )
              }
              placeholder={`Sfida #${idx + 1}`}
              className="w-full rounded-md border border-zinc-200 px-2.5 py-1.5 text-xs text-zinc-800"
            />
          ))}
        </section>
      </div>

      {/* 4. Feelings & Mentors */}
      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2">
          <h3 className="text-sm font-semibold text-zinc-900">
            Sensazioni & Check titolo dell&apos;anno
          </h3>
          <textarea
            rows={3}
            value={feelingsAndTitleCheck}
            onChange={(e) => setFeelingsAndTitleCheck(e.target.value)}
            placeholder="Il titolo dell'anno rispecchia ancora questo percorso?"
            className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-xs text-zinc-900"
          />
        </section>

        <section className="rounded-xl border border-zinc-200 bg-white p-5 space-y-2">
          <h3 className="text-sm font-semibold text-zinc-900">
            Mentori & Allineamento Vision
          </h3>
          <textarea
            rows={3}
            value={mentorsAndVision}
            onChange={(e) => setMentorsAndVision(e.target.value)}
            placeholder="Chi può aiutarti nel prossimo trimestre? La vision 3-5 anni è allineata?"
            className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-xs text-zinc-900"
          />
        </section>
      </div>

      {/* Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-200 bg-white p-4">
        <label className="flex items-center gap-2 text-xs text-zinc-700">
          <input
            type="checkbox"
            checked={applyGoalMoves}
            onChange={(e) => setApplyGoalMoves(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-zinc-300 text-zinc-900"
          />
          Applica gli spostamenti obiettivi selezionati al completamento
        </label>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void handleSave("draft")}
            disabled={updateReview.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3.5 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
          >
            <Save className="h-3.5 w-3.5" />
            Salva bozza
          </button>
          <button
            type="button"
            onClick={() => void handleSave("completed")}
            disabled={updateReview.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-emerald-700"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Completa Review Trimestrale
          </button>
        </div>
      </div>
    </div>
  );
}
