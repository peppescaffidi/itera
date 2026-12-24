"use client";

import React, { useEffect, useState } from "react";
import { Check, Compass, Save } from "lucide-react";
import { useUpdateAnnualPlan } from "@/lib/hooks";
import type { AnnualPlanOut, RetrospectiveData } from "@/lib/types";
import { useToast } from "./Providers";

interface GoalsCompassProps {
  plan: AnnualPlanOut;
}

const RETRO_FIELDS: Array<{ key: keyof RetrospectiveData; label: string }> = [
  { key: "work", label: "Lavoro" },
  { key: "relationships_personal", label: "Relazioni e vita personale" },
  { key: "health", label: "Salute" },
  { key: "finances", label: "Finanze" },
  { key: "other", label: "Altro" },
];

export function GoalsCompass({ plan }: GoalsCompassProps) {
  const updatePlan = useUpdateAnnualPlan(plan.year);
  const { showToast } = useToast();

  const [vision, setVision] = useState(plan.vision_3_5y ?? "");
  const [retro, setRetro] = useState<RetrospectiveData>({
    work: plan.retrospective?.work ?? "",
    relationships_personal: plan.retrospective?.relationships_personal ?? "",
    health: plan.retrospective?.health ?? "",
    finances: plan.retrospective?.finances ?? "",
    other: plan.retrospective?.other ?? "",
  });
  const [moneyNoObject, setMoneyNoObject] = useState(plan.money_no_object ?? "");
  const [principles, setPrinciples] = useState(plan.principles ?? "");
  const [mission, setMission] = useState(plan.mission ?? "");
  const [yearTitle, setYearTitle] = useState(plan.year_title ?? "");
  const [savedJustNow, setSavedJustNow] = useState(false);

  useEffect(() => {
    setVision(plan.vision_3_5y ?? "");
    setRetro({
      work: plan.retrospective?.work ?? "",
      relationships_personal: plan.retrospective?.relationships_personal ?? "",
      health: plan.retrospective?.health ?? "",
      finances: plan.retrospective?.finances ?? "",
      other: plan.retrospective?.other ?? "",
    });
    setMoneyNoObject(plan.money_no_object ?? "");
    setPrinciples(plan.principles ?? "");
    setMission(plan.mission ?? "");
    setYearTitle(plan.year_title ?? "");
  }, [plan]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await updatePlan.mutateAsync({
        vision_3_5y: vision || null,
        retrospective: retro,
        money_no_object: moneyNoObject || null,
        principles: principles || null,
        mission: mission || null,
        year_title: yearTitle || null,
      });
      setSavedJustNow(true);
      showToast("Bussola annuale salvata", "success");
      setTimeout(() => setSavedJustNow(false), 2500);
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore nel salvataggio",
        "error"
      );
    }
  };

  return (
    <form onSubmit={handleSave} className="space-y-6">
      <div className="flex items-center justify-between rounded-xl border border-zinc-200 bg-white px-4 py-3">
        <div className="flex items-center gap-2 text-sm text-zinc-700">
          <Compass className="h-4 w-4 text-rose-600" />
          <span className="font-medium">
            Bussola & Strategia {plan.year} (Passi 1–6)
          </span>
        </div>
        <button
          type="submit"
          disabled={updatePlan.isPending}
          className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
        >
          {savedJustNow ? (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-400" />
              Salvato
            </>
          ) : (
            <>
              <Save className="h-3.5 w-3.5" />
              {updatePlan.isPending ? "Salvo..." : "Salva bussola"}
            </>
          )}
        </button>
      </div>

      {/* 6. Titolo dell'anno */}
      <div className="rounded-xl border border-zinc-200 bg-white p-4">
        <label
          htmlFor="compass-year-title"
          className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-zinc-500"
        >
          6. Titolo dell&apos;anno ({plan.year})
        </label>
        <input
          id="compass-year-title"
          type="text"
          value={yearTitle}
          onChange={(e) => setYearTitle(e.target.value)}
          placeholder="es. L'anno della chiarezza e dell'esecuzione"
          className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm font-medium text-zinc-900 focus:border-zinc-400 focus:outline-none"
        />
      </div>

      {/* 1. Visione 3-5 anni */}
      <div className="rounded-xl border border-zinc-200 bg-white p-4">
        <label
          htmlFor="compass-vision"
          className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-zinc-500"
        >
          1. Visione 3–5 anni ({plan.year + 4})
        </label>
        <textarea
          id="compass-vision"
          rows={3}
          value={vision}
          onChange={(e) => setVision(e.target.value)}
          placeholder="Dove vuoi essere tra 3–5 anni? Che tipo di vita stai costruendo?"
          className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
        />
      </div>

      {/* 2. Retrospettiva */}
      <div className="rounded-xl border border-zinc-200 bg-white p-4">
        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">
          2. Retrospettiva per aree ({plan.year - 1})
        </h3>
        <div className="grid gap-3 sm:grid-cols-2">
          {RETRO_FIELDS.map((f) => (
            <div key={f.key} className={f.key === "other" ? "sm:col-span-2" : ""}>
              <label
                htmlFor={`retro-${f.key}`}
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                {f.label}
              </label>
              <textarea
                id={`retro-${f.key}`}
                rows={2}
                value={retro[f.key]}
                onChange={(e) =>
                  setRetro((prev) => ({ ...prev, [f.key]: e.target.value }))
                }
                className="w-full rounded-lg border border-zinc-200 px-3 py-1.5 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>
          ))}
        </div>
      </div>

      {/* 3, 4, 5 */}
      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-zinc-200 bg-white p-4">
          <label
            htmlFor="compass-money"
            className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-zinc-500"
          >
            3. Se il denaro non fosse un problema
          </label>
          <textarea
            id="compass-money"
            rows={4}
            value={moneyNoObject}
            onChange={(e) => setMoneyNoObject(e.target.value)}
            placeholder="Cosa faresti se non dovessi preoccuparti dei soldi?"
            className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
          />
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-4">
          <label
            htmlFor="compass-principles"
            className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-zinc-500"
          >
            4. Principi non negoziabili
          </label>
          <textarea
            id="compass-principles"
            rows={4}
            value={principles}
            onChange={(e) => setPrinciples(e.target.value)}
            placeholder="Valori e regole che guidano le tue scelte..."
            className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
          />
        </div>

        <div className="rounded-xl border border-zinc-200 bg-white p-4">
          <label
            htmlFor="compass-mission"
            className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-zinc-500"
          >
            5. Mission statement personale
          </label>
          <textarea
            id="compass-mission"
            rows={4}
            value={mission}
            onChange={(e) => setMission(e.target.value)}
            placeholder="La tua dichiarazione di missione..."
            className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
          />
        </div>
      </div>
    </form>
  );
}
