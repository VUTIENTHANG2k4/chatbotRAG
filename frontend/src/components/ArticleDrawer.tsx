"use client";

import { ArrowLeft, BookOpen, ChevronDown, Search, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { friendlyError, getArticle, getArticleIndex } from "@/lib/api";
import type { Article, ArticleAudience, ArticleIndex } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ArticleText } from "./ArticleText";

/** What the drawer shows. null = closed. */
export type ArticleView = { kind: "toc" } | { kind: "article"; number: number } | null;

const AUDIENCE_LABEL: Record<ArticleAudience, string> = {
  worker: "Người lao động",
  employer: "Người sử dụng lao động",
  general: "Chung",
};
const AUDIENCE_SHORT: Record<ArticleAudience, string> = {
  worker: "NLĐ",
  employer: "NSDLĐ",
  general: "Chung",
};

const FILTERS: { value: ArticleAudience | "all"; label: string }[] = [
  { value: "all", label: "Tất cả" },
  { value: "worker", label: "Người lao động" },
  { value: "employer", label: "Doanh nghiệp" },
];

function fold(s: string): string {
  return s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase();
}

export function AudienceBadge({ audience, full }: { audience: ArticleAudience; full?: boolean }) {
  if (audience === "general") return null;
  return (
    <span
      title={AUDIENCE_LABEL[audience]}
      aria-label={AUDIENCE_LABEL[audience]}
      className={cn(
        "inline-flex shrink-0 items-center rounded-full border px-2 py-0.5 text-[11px] font-medium",
        audience === "worker"
          ? "border-brand-200 bg-brand-100 text-brand-600"
          : "border-cite-line bg-cite-soft text-cite",
      )}
    >
      {full ? AUDIENCE_LABEL[audience] : AUDIENCE_SHORT[audience]}
    </span>
  );
}

interface Props {
  view: ArticleView;
  onNavigate: (view: ArticleView) => void;
}

export default function ArticleDrawer({ view, onNavigate }: Props) {
  const open = view !== null;
  const close = () => onNavigate(null);
  const panelRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = panelRef.current;
    if (!el) return;
    el.toggleAttribute("inert", !open);
    // The ToC focuses its search box itself; otherwise focus the panel.
    if (open && !el.contains(document.activeElement)) el.focus();
  }, [open, view]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  return (
    <>
      <div
        className={cn(
          "fixed inset-0 z-40 bg-ink/30 transition-opacity",
          open ? "opacity-100" : "pointer-events-none opacity-0",
        )}
        onClick={close}
        aria-hidden
      />
      <aside
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-label="Tra cứu Bộ luật Lao động"
        aria-hidden={!open}
        className={cn(
          "fixed inset-y-0 right-0 z-50 flex w-full flex-col bg-paper shadow-2xl outline-none transition-transform duration-200 sm:w-[520px] sm:border-l sm:border-line",
          open ? "translate-x-0" : "translate-x-full",
        )}
      >
        {view?.kind === "article" ? (
          <ArticlePane
            key={view.number}
            number={view.number}
            onBack={() => onNavigate({ kind: "toc" })}
            onClose={close}
            onOpen={(n) => onNavigate({ kind: "article", number: n })}
          />
        ) : (
          <TocPane
            active={open}
            onClose={close}
            onOpen={(n) => onNavigate({ kind: "article", number: n })}
          />
        )}
      </aside>
    </>
  );
}

function PaneHeader({
  title,
  onBack,
  onClose,
}: {
  title: string;
  onBack?: () => void;
  onClose: () => void;
}) {
  return (
    <div className="flex items-center gap-2 border-b border-line px-3 py-2.5 sm:px-4">
      {onBack ? (
        <button
          onClick={onBack}
          className="inline-flex h-9 w-9 items-center justify-center rounded-[10px] text-ink-2 hover:bg-paper-muted"
          aria-label="Về mục lục"
        >
          <ArrowLeft size={18} />
        </button>
      ) : (
        <span className="inline-flex h-9 w-9 items-center justify-center text-brand-600">
          <BookOpen size={18} />
        </span>
      )}
      <p className="min-w-0 flex-1 truncate text-sm font-semibold">{title}</p>
      <button
        onClick={onClose}
        className="inline-flex h-9 w-9 items-center justify-center rounded-[10px] text-ink-2 hover:bg-paper-muted"
        aria-label="Đóng"
      >
        <X size={18} />
      </button>
    </div>
  );
}

function TocPane({
  active,
  onClose,
  onOpen,
}: {
  active: boolean;
  onClose: () => void;
  onOpen: (n: number) => void;
}) {
  const [index, setIndex] = useState<ArticleIndex | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<ArticleAudience | "all">("all");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const inputRef = useRef<HTMLInputElement>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!active || index) return;
    setError(null);
    getArticleIndex()
      .then(setIndex)
      .catch((e) => setError(friendlyError(e)));
  }, [active, index, attempt]);

  // Focus the search box when the table of contents opens.
  useEffect(() => {
    if (active && index) inputRef.current?.focus();
  }, [active, index]);

  const q = fold(query.trim()).replace(/^dieu\s*/, "");
  const chapters = useMemo(() => {
    if (!index) return [];
    return index.chapters
      .map((c) => ({
        ...c,
        articles: c.articles.filter(
          (a) =>
            (filter === "all" || a.audience === filter) &&
            (!q || String(a.number) === q || fold(a.title).includes(q)),
        ),
      }))
      .filter((c) => c.articles.length > 0);
  }, [index, q, filter]);

  const shown = chapters.reduce((n, c) => n + c.articles.length, 0);
  const missingHit = index && /^\d+$/.test(q) && index.missing.includes(Number(q));

  const toggle = (numeral: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(numeral)) next.delete(numeral);
      else next.add(numeral);
      return next;
    });

  return (
    <>
      <PaneHeader title="Mục lục Bộ luật Lao động" onClose={onClose} />
      <div className="space-y-2.5 border-b border-line px-4 py-3">
        <label className="flex items-center gap-2 rounded-[10px] border border-line bg-white px-3 py-2 focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-100">
          <Search size={15} className="text-ink-3" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && chapters[0]?.articles[0]) onOpen(chapters[0].articles[0].number);
            }}
            placeholder="Số Điều hoặc từ khóa, ví dụ: 35, thử việc"
            className="flex-1 bg-transparent text-base outline-none placeholder:text-ink-3 sm:text-sm"
            aria-label="Tìm Điều"
          />
        </label>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Lọc theo đối tượng">
          {FILTERS.map((f) => (
            <button
              key={f.value}
              onClick={() => setFilter(f.value)}
              aria-pressed={filter === f.value}
              className={cn(
                "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                filter === f.value
                  ? "border-brand-600 bg-brand-600 text-white"
                  : "border-line bg-white text-ink-2 hover:bg-paper-muted",
              )}
            >
              {f.label}
            </button>
          ))}
        </div>
        {filter !== "all" && (
          <p className="text-[11px] leading-4 text-ink-3">
            Lọc theo tên Điều có nhắc tới đối tượng; nhiều Điều &quot;Chung&quot; vẫn áp dụng cho cả hai bên.
          </p>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-2 py-2 sm:px-3">
        {error && (
          <div className="px-2 py-6 text-sm text-red-700">
            <p>{error}</p>
            <button
              onClick={() => setAttempt((n) => n + 1)}
              className="mt-2 rounded-[10px] border border-red-200 bg-white px-2.5 py-1 text-[13px] font-medium hover:bg-red-50"
            >
              Thử lại
            </button>
          </div>
        )}
        {!index && !error && <p className="px-2 py-6 text-sm text-ink-3">Đang tải mục lục…</p>}
        {index && missingHit && (
          <p className="mx-2 my-2 rounded-[10px] border border-cite-line bg-cite-soft px-3 py-2 text-xs text-cite">
            Điều {q} không có trong bản văn bản đang dùng (bản scan thiếu trang).
          </p>
        )}
        {index && shown === 0 && !missingHit && (
          <p className="px-2 py-6 text-sm text-ink-3">Không có Điều nào khớp.</p>
        )}
        {chapters.map((c) => {
          const isOpen = !!q || filter !== "all" || !collapsed.has(c.numeral);
          return (
            <section key={c.numeral} className="mb-1">
              <button
                onClick={() => toggle(c.numeral)}
                className="flex w-full items-start gap-2 rounded-[10px] px-2 py-2 text-left hover:bg-paper-muted"
                aria-expanded={isOpen}
              >
                <ChevronDown
                  size={15}
                  className={cn("mt-0.5 shrink-0 text-ink-3 transition-transform", !isOpen && "-rotate-90")}
                />
                <span className="text-[11px] font-semibold uppercase leading-[18px] tracking-[0.06em] text-ink-3">
                  Chương {c.numeral} · {c.title}
                </span>
              </button>
              {isOpen && (
                <ul className="mb-2 ml-3 border-l border-line pl-2">
                  {c.articles.map((a) => (
                    <li key={a.number}>
                      <button
                        onClick={() => onOpen(a.number)}
                        className="flex w-full items-start gap-2 rounded-[10px] px-2 py-1.5 text-left hover:bg-white"
                      >
                        <span className="w-[62px] shrink-0 text-[13px] font-semibold text-brand-600">
                          Điều {a.number}
                        </span>
                        <span className="min-w-0 flex-1 text-[13px] leading-[19px] text-ink">{a.title}</span>
                        <AudienceBadge audience={a.audience} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })}
        {index && !q && filter === "all" && index.missing.length > 0 && (
          <p className="px-2 py-3 text-[11px] leading-4 text-ink-3">
            {index.total} Điều. Bản scan đang dùng thiếu Điều {index.missing.join(", ")}.
          </p>
        )}
      </div>
    </>
  );
}

function ArticlePane({
  number,
  onBack,
  onClose,
  onOpen,
}: {
  number: number;
  onBack: () => void;
  onClose: () => void;
  onOpen: (n: number) => void;
}) {
  const [article, setArticle] = useState<Article | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getArticle(number)
      .then(setArticle)
      .catch((e) => setError(e?.status === 404 ? e.message : friendlyError(e)));
  }, [number]);

  return (
    <>
      <PaneHeader title={`Điều ${number}`} onBack={onBack} onClose={onClose} />
      <div className="flex-1 overflow-y-auto px-5 py-5 sm:px-6">
        {error && <p className="text-sm text-red-700">{error}</p>}
        {!article && !error && <p className="text-sm text-ink-3">Đang tải…</p>}
        {article && (
          <article className="space-y-4">
            <header className="space-y-2">
              {article.chapter && (
                <p className="text-[11px] font-semibold uppercase tracking-[0.06em] text-ink-3">
                  Chương {article.chapter} · {article.chapter_title}
                </p>
              )}
              <h2 className="font-serif text-[22px] font-semibold leading-[29px]">
                Điều {article.number}. {article.title}
              </h2>
              <div className="flex flex-wrap items-center gap-2 text-xs text-ink-3">
                <AudienceBadge audience={article.audience} full />
                {article.pages.length > 0 && (
                  <span>
                    VBHN 18/VBHN-VPQH · Trang {article.pages.join(", ")}
                  </span>
                )}
              </div>
            </header>
            <ArticleText text={article.text} self={article.number} onOpenArticle={onOpen} />
            <p className="border-t border-line pt-3 text-[11px] leading-4 text-ink-3">
              Văn bản lấy từ bản scan đã OCR, có thể còn lỗi chính tả. Đối chiếu bản gốc khi dùng cho việc chính thức.
            </p>
          </article>
        )}
      </div>
    </>
  );
}
