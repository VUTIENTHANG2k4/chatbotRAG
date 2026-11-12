"use client";

import { ArrowUpRight } from "lucide-react";
import type { Source } from "@/lib/types";

// Chunks start with their article heading, e.g. "Điều 25. Thời gian thử việc 1. ...".
// The title ends at the first numbered khoản, newline, or sentence.
const ARTICLE = /^\s*Điều\s+(\d+[a-zđ]?)\s*[.:]\s*(.+?)(?=\s+\d+\.\s|\n|\.\s|$)/i;

function splitArticle(snippet: string): { article?: string; title?: string; body: string } {
  const m = snippet.match(ARTICLE);
  if (!m) return { body: snippet };
  const title = m[2].trim().slice(0, 80);
  return { article: `Điều ${m[1]}`, title, body: snippet.slice(m[0].length).trim() || snippet };
}

export default function SourceCard({
  id,
  index,
  source,
  onOpenArticle,
}: {
  id: string;
  index: number;
  source: Source;
  onOpenArticle: (n: number) => void;
}) {
  const { article, title, body } = splitArticle(source.snippet);
  // The backend says which article can be opened; sessions saved before it did
  // fall back to the snippet heading.
  const legacy = article ? Number(article.replace(/\D/g, "")) : NaN;
  const number =
    source.article !== undefined ? source.article : Number.isInteger(legacy) && legacy > 0 ? legacy : null;
  const meta = [source.title || source.label, source.page != null ? `Trang ${source.page}` : null]
    .filter(Boolean)
    .join(" · ");

  return (
    <div
      id={id}
      className="flex w-[244px] shrink-0 snap-start flex-col gap-2 rounded-xl border border-line bg-white p-3.5 md:w-auto"
    >
      <div className="flex items-center gap-2">
        <span className="inline-flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-md border border-cite-line bg-cite-soft text-[11px] font-bold text-cite">
          {index}
        </span>
        <span className="truncate text-[13px] font-semibold">{article ?? source.label}</span>
      </div>
      {title && <p className="text-[13px] font-medium leading-[18px]">{title}</p>}
      <p className="line-clamp-3 text-xs leading-[18px] text-ink-2">{body}</p>
      <p className="mt-auto truncate text-[11px] text-ink-3" title={meta}>
        {meta}
      </p>
      {number !== null && (
        <button
          onClick={() => onOpenArticle(number)}
          className="inline-flex w-fit items-center gap-1 text-xs font-medium text-brand-600 hover:underline"
        >
          Xem toàn văn Điều {number}
          <ArrowUpRight size={13} />
        </button>
      )}
    </div>
  );
}
