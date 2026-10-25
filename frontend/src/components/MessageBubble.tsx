"use client";

import { AlertTriangle, BookOpen, Check, Copy, FileText, RefreshCw } from "lucide-react";
import { useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ChatMessage } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ArticleText, OTHER_LAW_AFTER } from "./ArticleText";
import Logo from "./Logo";
import RoleGuideCard from "./RoleGuideCard";
import SourceCard from "./SourceCard";

// The prompt asks for these three bold titles; render them as section labels.
const SECTION_TITLE = /\*\*\s*(Quy định áp dụng|Căn cứ pháp lý|Lưu ý thực tiễn)\s*:?\s*\*\*\s*:?/g;
// [n] citations that are not already markdown links.
const CITATION = /\[(\d{1,2})\](?!\()/g;
const CITE_HREF = "#cite-";
// "Điều 35" mentioned in an answer opens that article. The character before is
// captured, not looked behind: Safari before 16.4 rejects lookbehind.
const ARTICLE_MENTION = /(^|[^[])Điều\s+(\d{1,3})\b(?!\])/g;
const ARTICLE_HREF = "#article-";

function prepare(content: string): string {
  return content
    .replace(SECTION_TITLE, "\n\n#### $1\n\n")
    .replace(CITATION, `[$1](${CITE_HREF}$1)`)
    .replace(ARTICLE_MENTION, (match, before: string, n: string, offset: number, all: string) => {
      const end = offset + match.length;
      return OTHER_LAW_AFTER.test(all.slice(end, end + 40))
        ? match
        : `${before}[Điều ${n}](${ARTICLE_HREF}${n})`;
    });
}

interface Props {
  id: string;
  msg: ChatMessage;
  /** Present on the last answer: re-ask its question. */
  onRetry?: () => void;
  onOpenArticle: (n: number) => void;
}

export default function MessageBubble({ id, msg, onRetry, onOpenArticle }: Props) {
  const [showSources, setShowSources] = useState(true);
  const [copied, setCopied] = useState(false);

  if (msg.role === "user") {
    return (
      <div className="flex justify-end animate-fade-in">
        <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-[4px] bg-brand-600 px-4 py-3 text-[15px] leading-[22px] text-white md:max-w-[75%]">
          {msg.content}
        </p>
      </div>
    );
  }

  if (msg.error) {
    return (
      <div className="flex items-start gap-3 rounded-[14px] border border-red-200 bg-red-50 p-4 animate-fade-in">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-red-700" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-red-700">Chưa nhận được câu trả lời</p>
          <p className="mt-1 text-[13px] leading-[19px] text-red-900/80">{msg.error}</p>
        </div>
        {onRetry && (
          <button
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-[10px] border border-red-200 bg-white px-2.5 py-1.5 text-[13px] font-medium text-red-700 hover:bg-red-100"
          >
            <RefreshCw size={14} />
            Thử lại
          </button>
        )}
      </div>
    );
  }

  const sources = msg.sources ?? [];
  const sourceId = (n: number) => `${id}-src-${n}`;

  const jumpTo = (n: number) => {
    setShowSources(true);
    requestAnimationFrame(() => {
      const el = document.getElementById(sourceId(n));
      if (!el) return;
      el.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
      el.classList.remove("source-flash");
      void el.offsetWidth;
      el.classList.add("source-flash");
    });
  };

  const components: Components = {
    a: ({ href, children }) => {
      if (href?.startsWith(ARTICLE_HREF)) {
        return (
          <button
            type="button"
            onClick={() => onOpenArticle(Number(href.slice(ARTICLE_HREF.length)))}
            className="font-medium text-brand-600 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-600"
          >
            {children}
          </button>
        );
      }
      if (href?.startsWith(CITE_HREF)) {
        const n = Number(href.slice(CITE_HREF.length));
        const known = n >= 1 && n <= sources.length;
        return (
          <button
            type="button"
            onClick={() => known && jumpTo(n)}
            className={cn(
              "mx-[1px] inline-flex min-w-[22px] items-center justify-center rounded-md border border-cite-line bg-cite-soft px-1 align-[1px] text-[12px] font-bold leading-[18px] text-cite",
              known ? "hover:bg-cite-line" : "cursor-default opacity-60",
            )}
            aria-label={`Nguồn ${n}`}
          >
            {n}
          </button>
        );
      }
      return (
        <a href={href} target="_blank" rel="noreferrer" className="text-brand-600 underline">
          {children}
        </a>
      );
    },
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(msg.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {}
  };

  const done = !msg.isStreaming && Boolean(msg.content);

  if (msg.mode === "article" && done) {
    return (
      <ArticleAnswer
        content={msg.content}
        number={sources[0]?.dieu ? Number(sources[0].dieu) : null}
        onOpenArticle={onOpenArticle}
      />
    );
  }

  return (
    <div className="space-y-3.5 animate-fade-in">
      <div className="flex items-center gap-2.5">
        <Logo size={28} />
        <span className="text-[13px] font-semibold">Trợ lý pháp luật</span>
        {sources.length > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-cite-line bg-cite-soft px-2.5 py-0.5 text-xs font-medium text-cite">
            <BookOpen size={12} />
            {sources.length} nguồn trích dẫn
          </span>
        )}
      </div>

      <div className="rounded-2xl border border-line bg-white p-4 shadow-card md:p-[22px]">
        {msg.content ? (
          <div className={cn("prose-answer", msg.isStreaming && "streaming-cursor")}>
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
              {prepare(msg.content)}
            </ReactMarkdown>
          </div>
        ) : msg.isStreaming ? (
          <div className="flex items-center gap-2 text-sm text-ink-3">
            <span className="flex gap-1">
              {[0, 1, 2].map((d) => (
                <span
                  key={d}
                  className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink-3"
                  style={{ animationDelay: `${d * 0.2}s` }}
                />
              ))}
            </span>
            Đang tra cứu văn bản…
          </div>
        ) : (
          <p className="text-sm text-ink-3">(Không có phản hồi)</p>
        )}
      </div>

      {done && msg.guide && <RoleGuideCard guide={msg.guide} onOpenArticle={onOpenArticle} />}

      {sources.length > 0 && (
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-semibold">Nguồn trích dẫn</span>
            <button
              onClick={() => setShowSources((v) => !v)}
              className="text-xs font-medium text-ink-3 hover:text-ink-2"
            >
              {showSources ? "Ẩn nguồn" : `Hiện ${sources.length} nguồn`}
            </button>
          </div>
          {showSources && (
            <div className="-mx-4 flex snap-x gap-2.5 overflow-x-auto px-4 pb-1 md:mx-0 md:grid md:grid-cols-3 md:gap-3.5 md:overflow-visible md:px-0">
              {sources.map((src, i) => (
                <SourceCard
                  key={i}
                  id={sourceId(i + 1)}
                  index={i + 1}
                  source={src}
                  onOpenArticle={onOpenArticle}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {done && (
        <div className="flex items-center gap-1">
          <button
            onClick={copy}
            className="inline-flex items-center gap-1.5 rounded-[10px] px-1.5 py-1.5 text-[13px] font-medium text-ink-2 hover:bg-paper-muted"
          >
            {copied ? <Check size={14} /> : <Copy size={14} />}
            {copied ? "Đã chép" : "Sao chép"}
          </button>
          {onRetry && (
            <button
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-[10px] px-1.5 py-1.5 text-[13px] font-medium text-ink-2 hover:bg-paper-muted"
            >
              <RefreshCw size={14} />
              Hỏi lại
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** Whole article returned for "Điều N nói gì?": shown as text, not as an AI answer. */
function ArticleAnswer({
  content,
  number,
  onOpenArticle,
}: {
  content: string;
  number: number | null;
  onOpenArticle: (n: number) => void;
}) {
  const [, heading = "", body = content] = content.match(/^\*\*(.+?)\*\*\n+([\s\S]*)$/) ?? [];
  return (
    <div className="space-y-3.5 animate-fade-in">
      <div className="flex flex-wrap items-center gap-2.5">
        <Logo size={28} />
        <span className="text-[13px] font-semibold">Trợ lý pháp luật</span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-100 px-2.5 py-0.5 text-xs font-medium text-brand-600">
          <FileText size={12} />
          Toàn văn · không qua AI
        </span>
      </div>
      <div className="rounded-2xl border border-line bg-white p-4 shadow-card md:p-[22px]">
        {heading && (
          <h3 className="mb-3 font-serif text-[19px] font-semibold leading-[26px]">{heading}</h3>
        )}
        {number === null ? (
          <p className="text-[15px] leading-[24px] text-ink-2">{body}</p>
        ) : (
          <ArticleText text={body} self={number} onOpenArticle={onOpenArticle} />
        )}
      </div>
      {number !== null && (
        <button
          onClick={() => onOpenArticle(number)}
          className="inline-flex items-center gap-1.5 rounded-[10px] px-1.5 py-1.5 text-[13px] font-medium text-ink-2 hover:bg-paper-muted"
        >
          <BookOpen size={14} />
          Mở trong mục lục
        </button>
      )}
    </div>
  );
}
