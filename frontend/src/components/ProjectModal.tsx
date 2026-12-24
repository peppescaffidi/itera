"use client";

import React, { useEffect, useState } from "react";
import { X } from "lucide-react";
import { useCreateProject, useGoals } from "@/lib/hooks";
import type { AreaWithProjects, GoalOut, ProjectNode } from "@/lib/types";
import { useToast } from "./Providers";

interface ProjectModalProps {
  isOpen: boolean;
  onClose: () => void;
  areas: AreaWithProjects[];
  defaultAreaId?: string;
  defaultParentId?: string | null;
}

const COLORS = [
  "#6366f1",
  "#10b981",
  "#f59e0b",
  "#ef4444",
  "#3b82f6",
  "#ec4899",
  "#8b5cf6",
];

function flattenAreaProjects(projects: ProjectNode[], prefix = ""): Array<{ id: string; name: string }> {
  const res: Array<{ id: string; name: string }> = [];
  for (const p of projects) {
    if (p.is_archived) continue;
    const label = prefix ? `${prefix} / ${p.name}` : p.name;
    res.push({ id: p.id, name: label });
    if (p.subprojects?.length) {
      res.push(...flattenAreaProjects(p.subprojects, label));
    }
  }
  return res;
}

const EMPTY_GOALS: GoalOut[] = [];

export function ProjectModal({
  isOpen,
  onClose,
  areas,
  defaultAreaId,
  defaultParentId = null,
}: ProjectModalProps) {
  const [name, setName] = useState("");
  const [areaId, setAreaId] = useState(defaultAreaId || areas[0]?.id || "");
  const [parentId, setParentId] = useState<string>(defaultParentId || "");
  const [goalId, setGoalId] = useState<string>("");
  const [color, setColor] = useState(COLORS[0]);

  const { data: goals = EMPTY_GOALS } = useGoals();
  const createProject = useCreateProject();
  const { showToast } = useToast();

  useEffect(() => {
    if (!isOpen) return;
    setAreaId(defaultAreaId || areas[0]?.id || "");
    setParentId(defaultParentId || "");
    setGoalId("");
  }, [isOpen, defaultAreaId, defaultParentId, areas]);

  if (!isOpen) return null;

  const selectedArea = areas.find((a) => a.id === (areaId || areas[0]?.id));
  const parentOptions = selectedArea
    ? flattenAreaProjects(selectedArea.projects)
    : [];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetAreaId = areaId || areas[0]?.id;
    if (!name.trim() || !targetAreaId) return;

    try {
      await createProject.mutateAsync({
        name: name.trim(),
        area_id: targetAreaId,
        parent_id: parentId || null,
        goal_id: goalId || null,
        color,
      });
      showToast(`Progetto "${name.trim()}" creato`, "success");
      setName("");
      setParentId("");
      onClose();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore nella creazione del progetto",
        "error"
      );
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-label="Nuovo progetto"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-5 shadow-2xl"
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-zinc-900">Nuovo progetto</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi modale"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="proj-name"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Nome progetto
            </label>
            <input
              id="proj-name"
              type="text"
              autoFocus
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="es. Regali, Ristrutturazione, Q1..."
              className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="proj-area"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Area
              </label>
              <select
                id="proj-area"
                value={areaId || areas[0]?.id || ""}
                onChange={(e) => {
                  setAreaId(e.target.value);
                  setParentId("");
                }}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                {areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="proj-parent"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Progetto padre (opzionale)
              </label>
              <select
                id="proj-parent"
                value={parentId}
                onChange={(e) => setParentId(e.target.value)}
                className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
              >
                <option value="">Nessuno (principale)</option>
                {parentOptions.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label
              htmlFor="proj-goal"
              className="mb-1 block text-xs font-medium text-zinc-600"
            >
              Obiettivo collegato (opzionale)
            </label>
            <select
              id="proj-goal"
              value={goalId}
              onChange={(e) => setGoalId(e.target.value)}
              className="w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-400 focus:outline-none"
            >
              <option value="">Nessun obiettivo</option>
              {goals.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.title}
                </option>
              ))}
            </select>
          </div>

          <div>
            <span className="mb-1.5 block text-xs font-medium text-zinc-600">
              Colore
            </span>
            <div className="flex items-center gap-2">
              {COLORS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setColor(c)}
                  aria-label={`Colore ${c}`}
                  className={`h-6 w-6 rounded-full transition-transform ${
                    color === c ? "scale-110 ring-2 ring-zinc-900 ring-offset-2" : ""
                  }`}
                  style={{ backgroundColor: c }}
                />
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg px-3 py-2 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
            >
              Annulla
            </button>
            <button
              type="submit"
              disabled={!name.trim() || createProject.isPending}
              className="rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
            >
              {createProject.isPending ? "Creo..." : "Crea progetto"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
