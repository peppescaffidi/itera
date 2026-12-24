"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, Sparkles, X } from "lucide-react";
import { useLeisureProfile, useUpdateLeisureProfile } from "@/lib/hooks";
import { parseTagsInput } from "@/lib/leisure";
import { useToast } from "./Providers";

interface LeisureProfileModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function LeisureProfileModal({
  isOpen,
  onClose,
}: LeisureProfileModalProps) {
  const {
    data: profile,
    isLoading,
    isError,
    refetch,
  } = useLeisureProfile(isOpen);
  const updateProfile = useUpdateLeisureProfile();
  const { showToast } = useToast();

  const [bioPreferences, setBioPreferences] = useState("");
  const [favoriteTagsInput, setFavoriteTagsInput] = useState("");
  const [avoidTagsInput, setAvoidTagsInput] = useState("");
  const initializedForOpenRef = useRef(false);

  useEffect(() => {
    if (!isOpen) {
      initializedForOpenRef.current = false;
      return;
    }
    if (!profile || initializedForOpenRef.current) return;
    initializedForOpenRef.current = true;
    setBioPreferences(profile.bio_preferences ?? "");
    setFavoriteTagsInput((profile.favorite_tags ?? []).join(", "));
    setAvoidTagsInput((profile.avoid_tags ?? []).join(", "));
  }, [isOpen, profile]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  const parsedFavorites = useMemo(
    () => parseTagsInput(favoriteTagsInput),
    [favoriteTagsInput]
  );
  const parsedAvoids = useMemo(
    () => parseTagsInput(avoidTagsInput),
    [avoidTagsInput]
  );

  if (!isOpen) return null;

  const removeFavoriteTag = (tagToRemove: string) => {
    const next = parsedFavorites.filter((t) => t !== tagToRemove);
    setFavoriteTagsInput(next.join(", "));
  };

  const removeAvoidTag = (tagToRemove: string) => {
    const next = parsedAvoids.filter((t) => t !== tagToRemove);
    setAvoidTagsInput(next.join(", "));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await updateProfile.mutateAsync({
        bio_preferences: bioPreferences.trim(),
        favorite_tags: parsedFavorites,
        avoid_tags: parsedAvoids,
      });
      showToast("Profilo gusti aggiornato!", "success");
      onClose();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore nel salvataggio preferenze",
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
        aria-modal="true"
        aria-label="I miei gusti"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-2xl border border-zinc-200 bg-white p-5 shadow-2xl"
      >
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-violet-600" />
            <h2 className="text-sm font-semibold text-zinc-900">
              I miei gusti — Profilo AI
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi modale"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {isLoading && !profile ? (
          <div className="space-y-3 py-4">
            <div className="h-20 animate-pulse rounded-lg bg-zinc-100" />
            <div className="h-10 animate-pulse rounded-lg bg-zinc-100" />
          </div>
        ) : isError && !profile ? (
          <div className="space-y-3 py-4">
            <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-800">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <span>
                Impossibile caricare il profilo gusti. Riprova per evitare di
                sovrascrivere le tue preferenze.
              </span>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg px-3 py-2 text-xs font-medium text-zinc-600 hover:bg-zinc-100"
              >
                Chiudi
              </button>
              <button
                type="button"
                onClick={() => refetch()}
                className="rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800"
              >
                Riprova
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="leisure-profile-bio"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Preferenze e gusti personali
              </label>
              <textarea
                id="leisure-profile-bio"
                rows={4}
                maxLength={2000}
                value={bioPreferences}
                onChange={(e) => setBioPreferences(e.target.value)}
                placeholder="Es. Amo fantascienza intelligente, thriller psicologici, documentari brevi su storia e design..."
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="leisure-profile-fav-tags"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Tag preferiti (separati da virgola)
              </label>
              <input
                id="leisure-profile-fav-tags"
                type="text"
                value={favoriteTagsInput}
                onChange={(e) => setFavoriteTagsInput(e.target.value)}
                placeholder="sci-fi, storia, indie, design"
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
              {parsedFavorites.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {parsedFavorites.map((tag) => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-800"
                    >
                      #{tag}
                      <button
                        type="button"
                        onClick={() => removeFavoriteTag(tag)}
                        aria-label={`Rimuovi #${tag}`}
                        className="rounded-full p-0.5 hover:bg-emerald-200/60"
                      >
                        <X className="h-2.5 w-2.5" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div>
              <label
                htmlFor="leisure-profile-avoid-tags"
                className="mb-1 block text-xs font-medium text-zinc-600"
              >
                Tag da evitare (separati da virgola)
              </label>
              <input
                id="leisure-profile-avoid-tags"
                type="text"
                value={avoidTagsInput}
                onChange={(e) => setAvoidTagsInput(e.target.value)}
                placeholder="horror, reality, gore"
                className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
              {parsedAvoids.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {parsedAvoids.map((tag) => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-800"
                    >
                      #{tag}
                      <button
                        type="button"
                        onClick={() => removeAvoidTag(tag)}
                        aria-label={`Rimuovi #${tag}`}
                        className="rounded-full p-0.5 hover:bg-rose-200/60"
                      >
                        <X className="h-2.5 w-2.5" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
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
                disabled={updateProfile.isPending}
                className="rounded-lg bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
              >
                {updateProfile.isPending ? "Salvo..." : "Salva gusti"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
