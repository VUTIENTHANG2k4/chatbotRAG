"use client";

import { ArrowUp, ArrowUpRight, BookOpen, ShieldCheck, Square, Trash2 } from "lucide-react";
import {
  KeyboardEvent,
  RefObject,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { _historyToApi, askChat, friendlyError, streamChat } from "@/lib/api";
import { AUDIENCES, audienceLabel } from "@/lib/audience";
import type { Audience, ChatMessage, HealthResponse, Session } from "@/lib/types";
import { cn } from "@/lib/utils";
import MessageBubble from "./MessageBubble";

type Suggestion = { category: string; question: string };

const GENERAL_QUESTIONS: Suggestion[] = [
  {
    category: "Hợp đồng",
    question: "Tôi ký hợp đồng xác định thời hạn 24 tháng, khi hết hạn có được ký tiếp không?",
  },
  {
    category: "Nghỉ việc",
    question: "Người lao động đơn phương nghỉ việc thì phải báo trước bao nhiêu ngày?",
  },
  {
    category: "Thử việc",
    question: "Thời gian thử việc tối đa cho vị trí chuyên viên nhân sự là bao lâu?",
  },
  {
    category: "Tiền lương",
    question: "Doanh nghiệp chậm trả lương 10 ngày có vi phạm không và bị xử lý thế nào?",
  },
];

const WORKER_QUESTIONS: Suggestion[] = [
  { category: "Nghỉ việc", question: "Công ty nợ lương 2 tháng, tôi có được nghỉ việc ngay mà không cần báo trước không?" },
  { category: "Trợ cấp", question: "Tôi làm việc 5 năm rồi nghỉ việc thì có được trợ cấp thôi việc không?" },
  { category: "Thai sản", question: "Tôi đang mang thai, công ty có được đơn phương chấm dứt hợp đồng với tôi không?" },
  { category: "Làm thêm", question: "Làm thêm giờ vào ngày lễ thì được trả lương ít nhất bao nhiêu?" },
];

const EMPLOYER_QUESTIONS: Suggestion[] = [
  { category: "Chấm dứt HĐ", question: "Doanh nghiệp muốn đơn phương chấm dứt hợp đồng với nhân viên thì phải báo trước bao lâu?" },
  { category: "Nội quy", question: "Doanh nghiệp có 15 lao động có bắt buộc đăng ký nội quy lao động không?" },
  { category: "Kỷ luật", question: "Thủ tục xử lý kỷ luật sa thải gồm những bước nào?" },
  { category: "Thử việc", question: "Thời gian thử việc tối đa và lương thử việc tối thiểu là bao nhiêu?" },
];

const SUGGESTIONS: Record<"worker" | "employer" | "general", Suggestion[]> = {
  worker: WORKER_QUESTIONS,
  employer: EMPLOYER_QUESTIONS,
  general: GENERAL_QUESTIONS,
};

const PROVIDER_NAMES: Record<string, string> = {
  gemini: "Gemini",
  ollama: "Ollama (cục bộ)",
  openai: "OpenAI",
};

interface Props {
  session: Session;
  onUpdate: (session: Session) => void;
  health: HealthResponse | null;
  onOpenArticle: (n: number) => void;
  onOpenToc: () => void;
}

export default function ChatPanel({
  session,
  onUpdate,
  health,
  onOpenArticle,
  onOpenToc,
}: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>(session.messages);
  // Who is asking. Sets the prompt, the articles added for the topic and the
  // help/procedure card (backend role_guide.py). Chosen before the first
  // question and fixed after it, so one conversation keeps one role; another
  // role needs a new conversation.
  const [audience, setAudience] = useState<Audience>(session.audience ?? null);
  const [roleLocked, setRoleLocked] = useState(
    Boolean(session.roleLocked) || session.messages.some((m) => m.role === "user"),
  );
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const isDesktop = useIsDesktop();
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);
  // Theo dõi session id để reset khi chuyển phiên
  const sessionIdRef = useRef(session.id);

  const external = Boolean(
    process.env.NEXT_PUBLIC_BACKEND_ORIGIN ||
      (health && (health.llm_provider !== "ollama" || health.embed_provider === "hf-inference")),
  );

  // Khi chuyển sang phiên khác → load messages mới, dừng stream cũ
  useEffect(() => {
    if (session.id === sessionIdRef.current) return;
    sessionIdRef.current = session.id;

    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
    setMessages(session.messages);
    setAudience(session.audience ?? null);
    setRoleLocked(
      Boolean(session.roleLocked) || session.messages.some((m) => m.role === "user"),
    );
    setInput("");
  }, [session.id, session.messages, session.audience, session.roleLocked]);

  // Đồng bộ messages về parent và lưu
  useEffect(() => {
    const updated: Session = {
      ...session,
      messages,
      audience,
      roleLocked,
      // Tự đặt title từ câu hỏi đầu tiên
      title:
        session.title ||
        (messages[0]?.role === "user"
          ? messages[0].content.slice(0, 60)
          : ""),
    };
    onUpdate(updated);
    // Không thêm session vào deps để tránh vòng lặp
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages, audience, roleLocked]);

  // Auto-scroll on new content
  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages]);

  // Auto-grow textarea
  useEffect(() => {
    if (!taRef.current) return;
    taRef.current.style.height = "auto";
    taRef.current.style.height = `${Math.min(taRef.current.scrollHeight, 200)}px`;
  }, [input]);

  const stopStreaming = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
    setMessages((prev) =>
      prev.map((m) => (m.isStreaming ? { ...m, isStreaming: false } : m)),
    );
  };

  const patchLast = (patch: (last: ChatMessage) => ChatMessage) =>
    setMessages((prev) => {
      const copy = [...prev];
      const last = copy[copy.length - 1];
      if (last?.role === "assistant") copy[copy.length - 1] = patch(last);
      return copy;
    });

  /** Ask `text` after `base`, the thread the question is appended to. */
  const send = useCallback(
    async (text: string, base: ChatMessage[] = messages) => {
      const question = text.trim();
      if (!question || streaming) return;

      const userMsg: ChatMessage = { role: "user", content: question };
      const assistantMsg: ChatMessage = {
        role: "assistant",
        content: "",
        isStreaming: true,
        sources: [],
      };

      setMessages([...base, userMsg, assistantMsg]);
      setRoleLocked(true);
      setInput("");
      setStreaming(true);

      const ctrl = new AbortController();
      abortRef.current = ctrl;

      const history = _historyToApi(base.filter((m) => !m.error));
      // Public site calls Render directly. Streaming tokens are buffered there,
      // so the bubble stays empty. Ask for the full answer instead.
      const directApi = Boolean(process.env.NEXT_PUBLIC_BACKEND_ORIGIN);

      if (directApi) {
        try {
          const result = await askChat({
            question,
            chatHistory: history,
            audience,
            signal: ctrl.signal,
          });
          patchLast((last) => ({
            ...last,
            content: result.answer,
            sources: result.sources,
            mode: result.mode,
            guide: result.guide,
            isStreaming: false,
          }));
        } catch (e) {
          if ((e as Error).name === "AbortError") return;
          patchLast((last) => ({ ...last, isStreaming: false, error: friendlyError(e) }));
        } finally {
          setStreaming(false);
        }
        return;
      }

      try {
        await streamChat({
          question,
          chatHistory: history,
          audience,
          signal: ctrl.signal,
          onMode: (mode) => patchLast((last) => ({ ...last, mode })),
          onSources: (sources) => patchLast((last) => ({ ...last, sources })),
          onGuide: (guide) => patchLast((last) => ({ ...last, guide })),
          onToken: (token) => patchLast((last) => ({ ...last, content: last.content + token })),
          onDone: () => {
            patchLast((last) => ({ ...last, isStreaming: false }));
            setStreaming(false);
          },
          onError: (err) => {
            patchLast((last) => ({ ...last, isStreaming: false, error: err }));
            setStreaming(false);
          },
        });
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
        patchLast((last) => ({ ...last, isStreaming: false, error: friendlyError(e) }));
        setStreaming(false);
      }
    },
    [messages, streaming, audience],
  );

  /** Re-ask the last question, replacing its answer (or error). */
  const retryLast = useCallback(() => {
    const lastUser = messages.length - 2;
    if (lastUser < 0 || messages[lastUser].role !== "user") return;
    send(messages[lastUser].content, messages.slice(0, lastUser));
  }, [messages, send]);

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(input);
    }
  };

  const clearChat = () => {
    if (!messages.length) return;
    if (!confirm("Xóa toàn bộ tin nhắn trong phiên này?")) return;
    setMessages([]);
  };

  // Desktop empty state shows the composer under the hero; mobile keeps it docked.
  const inlineComposer = messages.length === 0 && isDesktop;
  const questionCount = messages.filter((m) => m.role === "user").length;
  const providerName = health
    ? (PROVIDER_NAMES[health.llm_provider] ?? health.llm_provider)
    : null;

  const composer = (
    <Composer
      taRef={taRef}
      value={input}
      onChange={setInput}
      onKey={onKey}
      onSend={() => send(input)}
      onStop={stopStreaming}
      streaming={streaming}
      external={external}
      compact={!isDesktop}
      audience={audience}
      onAudience={setAudience}
      roleLocked={roleLocked}
    />
  );

  return (
    <main className="flex min-h-0 min-w-0 flex-1 flex-col bg-paper">
      {/* Top bar (desktop) */}
      <div className="hidden items-center justify-between gap-4 border-b border-line px-7 py-3.5 md:flex">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold">
            {session.title || "Cuộc hỏi đáp mới"}
          </p>
          <p className="text-xs text-ink-3">
            {questionCount === 0
              ? "Chưa có câu hỏi"
              : `${questionCount} câu hỏi · lưu trên trình duyệt này`}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button
            onClick={onOpenToc}
            className="inline-flex items-center gap-1.5 rounded-[10px] border border-line bg-white px-2.5 py-1.5 text-[13px] font-medium text-ink-2 transition-colors hover:text-brand-600"
          >
            <BookOpen size={15} />
            Mục lục
          </button>
          {providerName && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-2.5 py-1 text-xs font-medium text-ink-2">
              <span className="h-[7px] w-[7px] rounded-full bg-green-600" />
              {providerName} · Hybrid search
            </span>
          )}
          <button
            onClick={clearChat}
            disabled={!messages.length || streaming}
            className="inline-flex items-center gap-1.5 rounded-[10px] border border-line bg-white px-2.5 py-1.5 text-[13px] font-medium text-ink-2 transition-colors hover:text-red-600 disabled:opacity-40 disabled:hover:text-ink-2"
          >
            <Trash2 size={15} />
            Xóa
          </button>
        </div>
      </div>

      {messages.length === 0 ? (
        <div className="flex-1 overflow-y-auto px-4 py-6 md:px-10 md:py-10">
          <EmptyState
            onPick={(q) => send(q)}
            composer={inlineComposer ? composer : null}
            suggestions={SUGGESTIONS[audience ?? "general"]}
            onOpenToc={onOpenToc}
          />
        </div>
      ) : (
        <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-5 md:px-10 md:py-7">
          <div className="mx-auto max-w-[760px] space-y-7">
            {messages.map((m, i) => (
              <MessageBubble
                key={i}
                id={`${session.id}-${i}`}
                msg={m}
                onRetry={
                  i === messages.length - 1 && m.role === "assistant" && !streaming
                    ? retryLast
                    : undefined
                }
                onOpenArticle={onOpenArticle}
              />
            ))}
          </div>
        </div>
      )}
      {!inlineComposer && (
        <div className="px-3 pb-3 pt-2 md:px-10 md:pb-5">
          <div className="mx-auto max-w-[760px]">{composer}</div>
        </div>
      )}
    </main>
  );
}

/** Matches Tailwind's `md` breakpoint. */
function useIsDesktop(): boolean {
  const [desktop, setDesktop] = useState(true);
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 768px)");
    const update = () => setDesktop(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);
  return desktop;
}

function Composer({
  taRef,
  value,
  onChange,
  onKey,
  onSend,
  onStop,
  streaming,
  external,
  compact,
  audience,
  onAudience,
  roleLocked,
}: {
  compact: boolean;
  audience: Audience;
  onAudience: (a: Audience) => void;
  roleLocked: boolean;
  taRef: RefObject<HTMLTextAreaElement>;
  value: string;
  onChange: (v: string) => void;
  onKey: (e: KeyboardEvent<HTMLTextAreaElement>) => void;
  onSend: () => void;
  onStop: () => void;
  streaming: boolean;
  external: boolean;
}) {
  const canSend = Boolean(value.trim());
  return (
    <div className="space-y-2">
      {roleLocked ? (
        <RoleLock value={audience} />
      ) : (
        <AudienceSwitch value={audience} onChange={onAudience} disabled={streaming} />
      )}
      <div className="rounded-2xl border border-line bg-white p-3 shadow-composer transition focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-100 md:p-3.5">
        <div className="flex items-end gap-2.5 md:flex-col md:items-stretch">
          <textarea
            ref={taRef}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={onKey}
            placeholder={
              compact
                ? "Mô tả tình huống của bạn…"
                : "Mô tả tình huống của bạn, ví dụ: hợp đồng 12 tháng, công ty báo nghỉ trước 10 ngày…"
            }
            rows={1}
            maxLength={2000}
            disabled={streaming}
            aria-label="Câu hỏi"
            className="max-h-[200px] flex-1 resize-none bg-transparent px-1 py-1.5 text-base leading-[22px] outline-none placeholder:text-ink-3 disabled:opacity-50 md:text-[15px]"
          />
          <div className="flex items-center justify-between gap-3">
            <span className="hidden text-xs text-ink-3 md:inline">
              Enter để gửi · Shift + Enter xuống dòng
            </span>
            {streaming ? (
              <button
                onClick={onStop}
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-ink text-white hover:bg-ink-2"
                aria-label="Dừng"
              >
                <Square size={14} fill="currentColor" />
              </button>
            ) : (
              <button
                onClick={onSend}
                disabled={!canSend}
                className={cn(
                  "inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] transition-colors",
                  canSend
                    ? "bg-brand-600 text-white hover:bg-brand-700"
                    : "cursor-not-allowed bg-paper-muted text-ink-3",
                )}
                aria-label="Gửi"
              >
                <ArrowUp size={18} />
              </button>
            )}
          </div>
        </div>
      </div>
      <p className="px-2 text-center text-[11px] leading-4 text-ink-3 md:text-[11.5px]">
        {compact ? (
          <>
            Không thay thế tư vấn pháp lý
            {external && " · Xử lý qua AI bên ngoài, đừng nhập thông tin nhạy cảm"}
          </>
        ) : (
          <>
            Chỉ trả lời dựa trên văn bản đã nạp, không thay thế tư vấn pháp lý.
            {external &&
              " Câu hỏi được xử lý qua dịch vụ AI bên ngoài — đừng nhập thông tin cá nhân nhạy cảm."}
          </>
        )}
      </p>
    </div>
  );
}

function AudienceSwitch({
  value,
  onChange,
  disabled,
}: {
  value: Audience;
  onChange: (a: Audience) => void;
  disabled: boolean;
}) {
  return (
    <div className="flex items-center gap-2 px-1">
      <span className="hidden text-xs text-ink-3 sm:inline">Bạn hỏi với tư cách</span>
      <div
        role="radiogroup"
        aria-label="Bạn hỏi với tư cách"
        className="inline-flex rounded-full border border-line bg-white p-0.5"
      >
        {AUDIENCES.map((a) => {
          const active = a.value === value;
          return (
            <button
              key={a.label}
              role="radio"
              aria-checked={active}
              disabled={disabled}
              onClick={() => onChange(a.value)}
              className={cn(
                "rounded-full px-3 py-1 text-xs font-medium transition-colors disabled:opacity-50",
                active ? "bg-brand-600 text-white" : "text-ink-2 hover:bg-paper-muted",
              )}
            >
              <span className="sm:hidden">{a.short}</span>
              <span className="hidden sm:inline">{a.label}</span>
            </button>
          );
        })}
      </div>
      <span className="hidden text-[11px] text-ink-3 md:inline">· giữ nguyên trong cuộc hỏi này</span>
    </div>
  );
}

/** The conversation's role, fixed after the first question. */
function RoleLock({ value }: { value: Audience }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 px-1 text-xs">
      <span className="text-ink-3">Cuộc hỏi này dành cho</span>
      <span
        data-testid="role-locked"
        className="rounded-full border border-brand-200 bg-brand-100 px-2.5 py-0.5 font-medium text-brand-600"
      >
        {audienceLabel(value)}
      </span>
      <span className="text-[11px] text-ink-3">· Muốn hỏi với vai khác, tạo cuộc hỏi đáp mới</span>
    </div>
  );
}

function EmptyState({
  onPick,
  composer,
  suggestions,
  onOpenToc,
}: {
  onPick: (q: string) => void;
  composer: React.ReactNode;
  suggestions: Suggestion[];
  onOpenToc: () => void;
}) {
  return (
    <div className="mx-auto flex min-h-full max-w-[760px] flex-col justify-center gap-6 md:gap-7">
      <div className="flex flex-col gap-3 md:items-center md:gap-3.5 md:text-center">
        <span className="inline-flex w-fit items-center gap-1.5 rounded-full border border-brand-200 bg-brand-100 px-2.5 py-1 text-xs font-medium text-brand-600">
          <ShieldCheck size={13} />
          Bộ luật Lao động 2019 · VBHN 12/02/2026
        </span>
        <h1 className="font-serif text-[26px] font-semibold leading-[33px] md:text-[34px] md:leading-[42px]">
          Hỏi về hợp đồng lao động,
          <br className="hidden md:block" /> nhận câu trả lời có căn cứ.
        </h1>
        <p className="text-sm leading-[21px] text-ink-2 md:max-w-[620px] md:text-[15px] md:leading-[23px]">
          Mô tả tình huống của người lao động hoặc doanh nghiệp. Trợ lý trả lời
          theo ba phần — quy định áp dụng, căn cứ pháp lý, lưu ý thực tiễn — và
          dẫn đúng Điều, Khoản trong văn bản.
        </p>
      </div>

      {composer}

      <div className="space-y-3">
        <p className="text-xs font-semibold text-ink-3">Thử một câu hỏi</p>
        <div className="grid gap-2.5 sm:grid-cols-2 md:gap-3">
          {suggestions.map(({ category, question }) => (
            <button
              key={question}
              onClick={() => onPick(question)}
              className="group flex flex-col gap-2.5 rounded-[14px] border border-line bg-white px-[18px] py-4 text-left shadow-sm transition-colors hover:border-brand-200 hover:bg-brand-50"
            >
              <span className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-cite">
                  {category}
                </span>
                <ArrowUpRight size={16} className="text-ink-3 transition-colors group-hover:text-brand-600" />
              </span>
              <span className="text-sm font-medium leading-[21px]">{question}</span>
            </button>
          ))}
        </div>
        <button
          onClick={onOpenToc}
          className="inline-flex items-center gap-1.5 text-left text-[13px] font-medium text-brand-600 hover:underline"
        >
          <BookOpen size={14} className="shrink-0" />
          Hoặc tra cứu mục lục Bộ luật · gõ &quot;Điều 35&quot; để xem toàn văn
        </button>
      </div>
    </div>
  );
}
