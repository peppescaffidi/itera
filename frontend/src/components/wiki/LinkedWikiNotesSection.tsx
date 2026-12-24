"use client";

import React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { BookOpen, CalendarDays, FilePlus2, FileText } from "lucide-react";
import {
  useAddWikiEntityLink,
  useCreateWikiNote,
  useWikiLinksByEntity,
} from "@/lib/hooks";
import type { WikiEntityType } from "@/lib/types";
import { slugifyNoteName } from "./obsidianLivePreview";

interface LinkedWikiNotesSectionProps {
  entityType: WikiEntityType;
  entityId: string;
  defaultNoteTitle: string;
  className?: string;
}

export function LinkedWikiNotesSection({
  entityType,
  entityId,
  defaultNoteTitle,
  className = "",
}: LinkedWikiNotesSectionProps) {
  const router = useRouter();
  const { data: linkedNotes = [], isLoading } = useWikiLinksByEntity(
    entityType,
    entityId
  );
  const createNote = useCreateWikiNote();
  const addLink = useAddWikiEntityLink();

  const handleCreateLinkedNote = async () => {
    const slug = slugifyNoteName(defaultNoteTitle) || `${entityType}-${entityId.slice(0, 8)}`;
    const folder = entityType === "project" ? "projects" : "notes";
    const notePath = `${folder}/${slug}.md`;
    const initialContent = `# ${defaultNoteTitle.trim() || "Nuova nota"}\n\n`;

    let finalPath = notePath;
    try {
      const created = await createNote.mutateAsync({
        path: notePath,
        content: initialContent,
      });
      finalPath = created.path;
    } catch {
      // If note already exists, fallback to a unique timestamped suffix
      const fallbackPath = `${folder}/${slug}-${Date.now().toString().slice(-4)}.md`;
      const created = await createNote.mutateAsync({
        path: fallbackPath,
        content: initialContent,
      });
      finalPath = created.path;
    }

    await addLink.mutateAsync({
      note_path: finalPath,
      entity_type: entityType,
      entity_id: entityId,
    });

    router.push(`/wiki?path=${encodeURIComponent(finalPath)}`);
  };

  return (
    <div
      className={`rounded-xl border border-zinc-200/80 bg-zinc-50/70 p-3 ${className}`}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-zinc-700">
          <BookOpen className="h-3.5 w-3.5 text-sky-600" />
          Note Wiki collegate
        </div>
        <button
          type="button"
          onClick={handleCreateLinkedNote}
          disabled={createNote.isPending || addLink.isPending || !entityId}
          className="inline-flex items-center gap-1 rounded-lg bg-white px-2 py-1 text-[11px] font-medium text-sky-700 ring-1 ring-sky-200 transition-colors hover:bg-sky-50 disabled:opacity-50"
        >
          <FilePlus2 className="h-3 w-3" />
          Crea nota collegata
        </button>
      </div>

      {isLoading ? (
        <div className="h-5 w-1/2 animate-pulse rounded bg-zinc-200" />
      ) : linkedNotes.length === 0 ? (
        <p className="text-[11px] text-zinc-400">
          Nessuna nota collegata ancora.
        </p>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {linkedNotes.map((n) => (
            <Link
              key={n.link_id}
              href={`/wiki?path=${encodeURIComponent(n.note_path)}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-xs font-medium text-zinc-700 transition-colors hover:border-sky-300 hover:bg-sky-50 hover:text-sky-900"
            >
              {n.is_daily ? (
                <CalendarDays className="h-3 w-3 text-sky-600" />
              ) : (
                <FileText className="h-3 w-3 text-zinc-400" />
              )}
              <span className="truncate max-w-[200px]">{n.note_title}</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
