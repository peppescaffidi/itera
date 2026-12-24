"use client";

import React, { useEffect } from "react";
import { X } from "lucide-react";
import { useQuickAddModal } from "./Providers";
import { QuickAddBar } from "./QuickAddBar";

export function QuickAddModal() {
  const { isOpen, openModal, closeModal } = useQuickAddModal();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (isOpen) closeModal();
        else openModal();
        return;
      }

      if (!isTyping && e.key.toLowerCase() === "q" && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        openModal();
        return;
      }

      if (e.key === "Escape" && isOpen) {
        e.preventDefault();
        closeModal();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, openModal, closeModal]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 px-4 pt-[14vh] backdrop-blur-[1px]"
      onClick={closeModal}
    >
      <div
        role="dialog"
        aria-label="Quick Add globale"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl rounded-2xl border border-zinc-200 bg-white p-4 shadow-2xl"
      >
        <div className="mb-3 flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
            Nuova attività rapida
          </span>
          <button
            type="button"
            onClick={closeModal}
            aria-label="Chiudi Quick Add"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <QuickAddBar autoFocus onSuccess={closeModal} />
        <p className="mt-3 text-[11px] text-zinc-400">
          Suggerimenti: <code className="rounded bg-zinc-100 px-1">#Progetto</code>{" "}
          <code className="rounded bg-zinc-100 px-1">@luogo</code>{" "}
          <code className="rounded bg-zinc-100 px-1">!!1..!!4</code>{" "}
          <code className="rounded bg-zinc-100 px-1">domani</code>{" "}
          <code className="rounded bg-zinc-100 px-1">~30m</code>{" "}
          <code className="rounded bg-zinc-100 px-1">@attesa</code>{" "}
          <code className="rounded bg-zinc-100 px-1">@someday</code>
        </p>
      </div>
    </div>
  );
}
