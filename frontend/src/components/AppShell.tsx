"use client";

import React, { useEffect, useState } from "react";
import { Menu, Plus, Wand2 } from "lucide-react";
import { AiChatSidebar } from "./AiChatSidebar";
import { useAiChat, useQuickAddModal } from "./Providers";
import { QuickAddModal } from "./QuickAddModal";
import { Sidebar } from "./Sidebar";
import { VisitPromptHost } from "./VisitPromptHost";

export function AppShell({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { openModal } = useQuickAddModal();
  const { isOpen: isAiChatOpen, closeChat, toggleChat } = useAiChat();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);

      if (!isTyping && (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") {
        e.preventDefault();
        toggleChat();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [toggleChat]);

  return (
    <div className="group/shell flex min-h-screen bg-[#fafafa] text-zinc-900 lg:h-screen lg:overflow-hidden">
      <div className="shrink-0 group-has-[[data-shell-focus=true]]/shell:hidden">
        <Sidebar
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
        />
      </div>

      <div className="flex min-w-0 flex-1 flex-col lg:overflow-y-auto has-[[data-wiki-wide=true]]:lg:overflow-hidden">
        {/* Mobile Header */}
        <header className="flex items-center justify-between border-b border-zinc-200/80 bg-white px-4 py-2.5 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Apri menu"
            className="rounded-lg p-1.5 text-zinc-600 hover:bg-zinc-100"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
            <img
              src="/itera-icon.png"
              alt="Itera"
              className="h-5 w-5 rounded-md object-contain"
            />
            Itera
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={toggleChat}
              aria-label="Assistente AI"
              className="rounded-lg p-1.5 text-indigo-600 hover:bg-indigo-50"
            >
              <Wand2 className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={openModal}
              aria-label="Aggiungi attività"
              className="rounded-lg bg-zinc-900 p-1.5 text-white hover:bg-zinc-800"
            >
              <Plus className="h-4 w-4" />
            </button>
          </div>
        </header>

        <VisitPromptHost />

        <main className="mx-auto w-full max-w-4xl has-[[data-calendar-wide=true]]:max-w-none has-[[data-wiki-wide=true]]:max-w-none has-[[data-wiki-wide=true]]:p-0 has-[[data-wiki-wide=true]]:h-full has-[[data-wiki-wide=true]]:overflow-hidden has-[[data-shell-wide=true]]:max-w-5xl has-[[data-shell-focus=true]]:max-w-5xl flex-1 px-4 py-6 sm:px-8 sm:py-8">
          {children}
        </main>
      </div>

      <QuickAddModal />
      <AiChatSidebar open={isAiChatOpen} onClose={closeChat} />
    </div>
  );
}
