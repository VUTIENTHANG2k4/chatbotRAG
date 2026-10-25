"use client";

import { Fragment, ReactNode } from "react";

// "1. ..." starts a khoản, "a) ..." starts an điểm. Other OCR line breaks fall
// mid-sentence and are joined back.
const BLOCK_START = /^(\d{1,2}\.|[a-zđ]\))\s/;
const ARTICLE_REF = /Điều\s+(\d{1,3})\b/g;
// "Điều 29 của Luật Dân số" points into another law; only this Bộ luật links.
export const OTHER_LAW_AFTER = /^\s*,?\s*(?:của\s+)?(?:Luật|Nghị định|Nghị quyết|Thông tư|Pháp lệnh|Bộ luật\s+(?!này|Lao động))/i;

function paragraphs(text: string): string[] {
  const out: string[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    if (!out.length || BLOCK_START.test(line)) out.push(line);
    else out[out.length - 1] += ` ${line}`;
  }
  return out;
}

/** Turn "Điều 29" cross-references into buttons; `self` stays plain text. */
export function linkArticles(
  text: string,
  onOpenArticle: (n: number) => void,
  self?: number,
): ReactNode[] {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(ARTICLE_REF)) {
    const n = Number(m[1]);
    const end = (m.index ?? 0) + m[0].length;
    if (n === self || OTHER_LAW_AFTER.test(text.slice(end, end + 40))) continue;
    parts.push(text.slice(last, m.index));
    parts.push(
      <button
        key={`${m.index}-${n}`}
        type="button"
        onClick={() => onOpenArticle(n)}
        className="font-medium text-brand-600 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-600"
      >
        {m[0]}
      </button>,
    );
    last = (m.index ?? 0) + m[0].length;
  }
  parts.push(text.slice(last));
  return parts;
}

export function ArticleText({
  text,
  self,
  onOpenArticle,
}: {
  text: string;
  self?: number;
  onOpenArticle: (n: number) => void;
}) {
  return (
    <div className="space-y-2 text-[15px] leading-[25px] text-ink">
      {paragraphs(text).map((p, i) => {
        const point = /^[a-zđ]\)\s/.test(p);
        return (
          <p key={i} className={point ? "pl-5" : undefined}>
            {linkArticles(p, onOpenArticle, self).map((part, j) => (
              <Fragment key={j}>{part}</Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}
