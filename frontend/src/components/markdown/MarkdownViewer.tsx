"use client";

import React, { useMemo } from "react";
import { Calendar } from "lucide-react";
import {
  CALENDAR_LINE_REGEX,
  CHECKBOX_LINE_REGEX,
  extractTaskId,
  parseCalendarLine,
  stripTaskComment,
} from "@/components/wiki/obsidianLivePreview";

export interface MarkdownViewerProps {
  value: string;
  density?: "default" | "compact";
  maxLines?: number;
  className?: string;
  emptyText?: string;
  onOpenWikilink?: (target: string) => void;
  onToggleTask?: (
    taskId: string | null,
    lineIndex: number,
    nextChecked: boolean
  ) => void;
}

const ORDERED_LIST_REGEX = /^\s*\d+\.\s+(.+)$/;

/**
 * Sanitizes a Markdown link href, allowing only http:, https:, mailto:,
 * or single-slash relative paths. Blocks javascript:, data:, vbscript:,
 * protocol-relative // URLs, and control-character obfuscation.
 */
export function sanitizeHref(url: string): string | null {
  if (!url || /[\u0000-\u001F\u007F]/.test(url)) {
    return null;
  }

  const trimmed = url.trim();
  if (!trimmed) {
    return null;
  }

  if (trimmed.startsWith("/")) {
    return trimmed.startsWith("//") ? null : trimmed;
  }

  try {
    const parsed = new URL(trimmed);
    if (
      parsed.protocol === "http:" ||
      parsed.protocol === "https:" ||
      parsed.protocol === "mailto:"
    ) {
      return trimmed;
    }
    return null;
  } catch {
    return null;
  }
}

export function renderInlineMarkdown(
  text: string,
  onOpenWikilink?: (target: string) => void
): React.ReactNode[] {
  const cleaned = stripTaskComment(text);
  const pattern =
    /(\[\[([^\]|]+)(?:\|([^\]]+))?\]\]|\[([^\]]+)\]\(((?:[^()\s]+|\([^()\s]*\))+)\)|\*\*([^*]+)\*\*|\*([^*]+)\*|~~([^~]+)~~|`([^`]+)`|(^|[\s(])#([a-zA-ZÀ-ÿ0-9_/-]+)\b)/g;

  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = pattern.exec(cleaned)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(cleaned.slice(lastIndex, match.index));
    }

    if (match[2] !== undefined) {
      // [[target]] or [[target|alias]]
      const target = match[2].trim();
      const label = (match[3] ?? match[2]).trim();
      if (onOpenWikilink) {
        nodes.push(
          <button
            key={`wl-${key++}`}
            type="button"
            onClick={() => onOpenWikilink(target)}
            className="inline rounded bg-sky-50 px-1 py-0.5 font-medium text-sky-700 hover:bg-sky-100 hover:underline"
          >
            {label}
          </button>
        );
      } else {
        nodes.push(
          <span
            key={`wl-${key++}`}
            className="inline rounded bg-sky-50 px-1 py-0.5 font-medium text-sky-700"
          >
            {label}
          </span>
        );
      }
    } else if (match[4] !== undefined && match[5] !== undefined) {
      // [label](url)
      const label = match[4];
      const safeHref = sanitizeHref(match[5]);
      if (safeHref) {
        const isHttp =
          safeHref.startsWith("http:") || safeHref.startsWith("https:");
        nodes.push(
          <a
            key={`a-${key++}`}
            href={safeHref}
            {...(isHttp
              ? { target: "_blank", rel: "noopener noreferrer" }
              : {})}
            className="font-medium text-sky-700 underline decoration-sky-300 underline-offset-2 hover:text-sky-800"
          >
            {label}
          </a>
        );
      } else {
        nodes.push(label);
      }
    } else if (match[6] !== undefined) {
      nodes.push(
        <strong key={`b-${key++}`} className="font-semibold text-zinc-900">
          {match[6]}
        </strong>
      );
    } else if (match[7] !== undefined) {
      nodes.push(
        <em key={`i-${key++}`} className="italic">
          {match[7]}
        </em>
      );
    } else if (match[8] !== undefined) {
      nodes.push(
        <del key={`s-${key++}`} className="text-zinc-400 line-through">
          {match[8]}
        </del>
      );
    } else if (match[9] !== undefined) {
      nodes.push(
        <code
          key={`c-${key++}`}
          className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[0.875em] text-zinc-800"
        >
          {match[9]}
        </code>
      );
    } else if (match[11] !== undefined) {
      const lead = match[10] ?? "";
      if (lead) nodes.push(lead);
      nodes.push(
        <span
          key={`t-${key++}`}
          className="rounded-full bg-indigo-50 px-2 py-0.5 text-[0.85em] font-medium text-indigo-700"
        >
          #{match[11]}
        </span>
      );
    }

    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < cleaned.length) {
    nodes.push(cleaned.slice(lastIndex));
  }

  return nodes;
}

export function MarkdownViewer({
  value,
  density = "default",
  maxLines,
  className = "",
  emptyText,
  onOpenWikilink,
  onToggleTask,
}: MarkdownViewerProps) {
  const isCompact = density === "compact";

  const blocks = useMemo(() => {
    if (!value.trim()) {
      return [];
    }

    const lines = value.split(/\r?\n/);
    const rendered: React.ReactNode[] = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];

      // Fenced code block
      if (/^\s*```/.test(line)) {
        const lang = line.trim().slice(3).trim();
        const codeLines: string[] = [];
        i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) {
          codeLines.push(lines[i]);
          i++;
        }
        i++; // skip closing fence
        rendered.push(
          <pre
            key={`code-${i}`}
            className={
              isCompact
                ? "my-1.5 overflow-x-auto rounded-md border border-zinc-200 bg-zinc-50 p-2 font-mono text-[11px] text-zinc-800"
                : "my-3 overflow-x-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-[13px] text-zinc-800"
            }
            data-lang={lang || undefined}
          >
            <code>{codeLines.join("\n")}</code>
          </pre>
        );
        continue;
      }

      // Heading
      const headingMatch = line.match(/^(#{1,6})\s+(.*)$/);
      if (headingMatch) {
        const level = headingMatch[1].length;
        const content = renderInlineMarkdown(headingMatch[2], onOpenWikilink);
        const cls = isCompact
          ? level === 1
            ? "mt-2 mb-1 text-sm font-bold tracking-tight text-zinc-950"
            : level === 2
              ? "mt-2 mb-1 text-xs font-semibold tracking-tight text-zinc-900"
              : level === 3
                ? "mt-1.5 mb-0.5 text-xs font-semibold text-zinc-900"
                : "mt-1 mb-0.5 text-xs font-semibold text-zinc-800"
          : level === 1
            ? "mt-6 mb-2 text-3xl font-bold tracking-tight text-zinc-950"
            : level === 2
              ? "mt-5 mb-2 text-2xl font-semibold tracking-tight text-zinc-900"
              : level === 3
                ? "mt-4 mb-1.5 text-lg font-semibold text-zinc-900"
                : "mt-3 mb-1 text-base font-semibold text-zinc-800";

        rendered.push(
          <div key={`h-${i}`} role="heading" aria-level={level} className={cls}>
            {content}
          </div>
        );
        i++;
        continue;
      }

      // Horizontal rule
      if (/^\s*([-*_]){3,}\s*$/.test(line)) {
        rendered.push(
          <hr
            key={`hr-${i}`}
            className={isCompact ? "my-2 border-zinc-200" : "my-4 border-zinc-200"}
          />
        );
        i++;
        continue;
      }

      // Blockquote
      const bqMatch = line.match(/^\s*>\s?(.*)$/);
      if (bqMatch) {
        rendered.push(
          <blockquote
            key={`bq-${i}`}
            className={
              isCompact
                ? "my-1 border-l-2 border-zinc-300 pl-2.5 text-xs italic text-zinc-600"
                : "my-2 border-l-3 border-zinc-300 pl-4 italic text-zinc-600"
            }
          >
            {renderInlineMarkdown(bqMatch[1], onOpenWikilink)}
          </blockquote>
        );
        i++;
        continue;
      }

      // Calendar event line: "- 📅 ..."
      const calMatch = CALENDAR_LINE_REGEX.exec(line);
      if (calMatch) {
        const parsed = parseCalendarLine(calMatch[2]);
        rendered.push(
          <div
            key={`cal-${i}`}
            className={
              isCompact
                ? "my-1 flex items-center gap-1.5 rounded-md bg-sky-50 px-2 py-1 text-xs text-sky-950"
                : "my-1.5 flex items-center gap-2 rounded-lg bg-sky-50 px-3 py-1.5 text-sm text-sky-950"
            }
          >
            <Calendar
              className={
                isCompact
                  ? "h-3.5 w-3.5 shrink-0 text-sky-600"
                  : "h-4 w-4 shrink-0 text-sky-600"
              }
              aria-hidden="true"
            />
            {parsed.timeBadge && (
              <span className="shrink-0 rounded bg-sky-100 px-1.5 py-0.5 text-xs font-semibold tabular-nums text-sky-800">
                {parsed.timeBadge}
              </span>
            )}
            <span className="min-w-0 truncate">
              {renderInlineMarkdown(parsed.title, onOpenWikilink)}
            </span>
          </div>
        );
        i++;
        continue;
      }

      // Task checkbox line: "- [ ] ..." or "- [x] ..."
      const cbMatch = CHECKBOX_LINE_REGEX.exec(line);
      if (cbMatch) {
        const lineIdx = i;
        const checked = cbMatch[2].toLowerCase() === "x";
        const taskId = extractTaskId(line);
        const rest = stripTaskComment(line.slice(cbMatch[0].length));
        const interactive = Boolean(onToggleTask);
        rendered.push(
          <label
            key={`task-${i}`}
            className={
              isCompact
                ? `my-0.5 flex items-start gap-2 text-xs leading-relaxed ${interactive ? "cursor-pointer" : ""}`
                : `my-1 flex items-start gap-2.5 text-[15px] leading-relaxed ${interactive ? "cursor-pointer" : ""}`
            }
          >
            <input
              type="checkbox"
              checked={checked}
              disabled={!interactive}
              readOnly={!interactive}
              onChange={
                onToggleTask
                  ? () => onToggleTask(taskId, lineIdx, !checked)
                  : undefined
              }
              className={
                isCompact
                  ? "mt-0.5 h-3.5 w-3.5 rounded border-zinc-300 text-sky-600 accent-sky-600"
                  : "mt-1 h-4 w-4 rounded border-zinc-300 text-sky-600 accent-sky-600"
              }
            />
            <span
              className={
                checked
                  ? "text-zinc-400 line-through"
                  : isCompact
                    ? "text-zinc-700"
                    : "text-zinc-800"
              }
            >
              {renderInlineMarkdown(rest, onOpenWikilink)}
            </span>
          </label>
        );
        i++;
        continue;
      }

      // Ordered list items grouped in <ol>
      if (ORDERED_LIST_REGEX.test(line)) {
        const startIdx = i;
        const items: React.ReactNode[] = [];
        while (i < lines.length) {
          const olMatch = lines[i].match(ORDERED_LIST_REGEX);
          if (!olMatch) break;
          items.push(
            <li key={`oli-${i}`}>
              {renderInlineMarkdown(olMatch[1], onOpenWikilink)}
            </li>
          );
          i++;
        }
        rendered.push(
          <ol
            key={`ol-${startIdx}`}
            className={
              isCompact
                ? "my-1 list-decimal space-y-0.5 pl-4 text-xs leading-relaxed text-zinc-700"
                : "my-1.5 list-decimal space-y-1 pl-5 text-[15px] leading-relaxed text-zinc-800"
            }
          >
            {items}
          </ol>
        );
        continue;
      }

      // Bullet list item
      const liMatch = line.match(/^(\s*)[-*]\s+(.*)$/);
      if (liMatch) {
        rendered.push(
          <div
            key={`li-${i}`}
            className={
              isCompact
                ? "my-0.5 flex items-start gap-1.5 text-xs leading-relaxed text-zinc-700"
                : "my-0.5 flex items-start gap-2 text-[15px] leading-relaxed text-zinc-800"
            }
            style={{ paddingLeft: `${Math.min(liMatch[1].length * 8, 48)}px` }}
          >
            <span
              className={
                isCompact
                  ? "mt-1.5 h-1 w-1 shrink-0 rounded-full bg-zinc-400"
                  : "mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-zinc-400"
              }
            />
            <span>{renderInlineMarkdown(liMatch[2], onOpenWikilink)}</span>
          </div>
        );
        i++;
        continue;
      }

      // Blank line
      if (!line.trim()) {
        rendered.push(
          <div key={`sp-${i}`} className={isCompact ? "h-1.5" : "h-2.5"} />
        );
        i++;
        continue;
      }

      // Paragraph
      rendered.push(
        <p
          key={`p-${i}`}
          className={
            isCompact
              ? "my-0.5 text-xs leading-relaxed text-zinc-700"
              : "my-1 text-[15px] leading-relaxed text-zinc-800"
          }
        >
          {renderInlineMarkdown(line, onOpenWikilink)}
        </p>
      );
      i++;
    }

    return rendered;
  }, [value, isCompact, onOpenWikilink, onToggleTask]);

  if (!value.trim()) {
    if (!emptyText) return null;
    return (
      <p
        className={`${isCompact ? "text-xs leading-relaxed" : "text-sm"} italic text-zinc-400 ${className}`.trim()}
      >
        {emptyText}
      </p>
    );
  }

  const clampStyle: React.CSSProperties | undefined =
    maxLines && maxLines > 0
      ? {
          display: "-webkit-box",
          WebkitLineClamp: maxLines,
          WebkitBoxOrient: "vertical",
          overflow: "hidden",
        }
      : undefined;

  return (
    <div
      className={`${isCompact ? "text-xs leading-relaxed" : ""} ${className}`.trim()}
      style={clampStyle}
    >
      {blocks}
    </div>
  );
}
