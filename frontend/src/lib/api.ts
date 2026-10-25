import type {
  AnswerMode,
  Article,
  ArticleIndex,
  Audience,
  ChatMessage,
  DocumentListResponse,
  HealthResponse,
  RoleGuide,
  Source,
} from "./types";

// Local and Docker: browser calls same-origin /api/backend, and Next rewrites
// that to FastAPI /api/v1. Vercel sets NEXT_PUBLIC_BACKEND_ORIGIN so the browser
// calls Render directly (the free serverless proxy times out on cold start + RAG).
const _publicOrigin = process.env.NEXT_PUBLIC_BACKEND_ORIGIN?.replace(/\/$/, "");
const API_BASE = _publicOrigin ? `${_publicOrigin}/api/v1` : "/api/backend";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function readDetail(res: Response): Promise<string> {
  const text = await res.text().catch(() => "");
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed?.detail === "string") return parsed.detail;
  } catch {}
  return text || res.statusText;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) throw new ApiError(res.status, await readDetail(res));

  return res.json();
}

/** Message shown in the chat when a request fails. Never the raw body. */
export function friendlyError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 429)
      return "Bạn đã gửi quá nhiều câu hỏi trong thời gian ngắn. Đợi khoảng một phút rồi thử lại.";
    if (e.status === 503 || e.status === 502 || e.status === 504)
      return "Dịch vụ AI đang quá tải hoặc tạm ngừng. Câu hỏi của bạn vẫn được giữ lại, hãy thử lại sau vài giây.";
    if (e.status === 422 || e.status === 400)
      return e.message || "Câu hỏi không hợp lệ. Hãy viết ngắn gọn hơn rồi gửi lại.";
    return "Máy chủ gặp lỗi khi xử lý câu hỏi. Hãy thử lại.";
  }
  if (e instanceof TypeError)
    return "Không kết nối được máy chủ. Máy chủ miễn phí có thể đang khởi động (khoảng 30–60 giây), hãy thử lại.";
  return (e as Error)?.message || "Không nhận được câu trả lời.";
}

// ── Health ────────────────────────────────────────────────────────────

export const health = () => request<HealthResponse>("/health");

export interface ChatResult {
  answer: string;
  sources: Source[];
  mode?: AnswerMode;
  guide?: RoleGuide | null;
}

// ── Articles ──────────────────────────────────────────────────────────

let articleIndex: Promise<ArticleIndex> | null = null;
const articleCache = new Map<number, Promise<Article>>();

/** Table of contents, fetched once per page load. */
export function getArticleIndex(): Promise<ArticleIndex> {
  articleIndex ??= request<ArticleIndex>("/articles").catch((e) => {
    articleIndex = null;
    throw e;
  });
  return articleIndex;
}

export function getArticle(n: number): Promise<Article> {
  let p = articleCache.get(n);
  if (!p) {
    p = request<Article>(`/articles/${n}`).catch((e) => {
      articleCache.delete(n);
      throw e;
    });
    articleCache.set(n, p);
  }
  return p;
}

/** One-shot answer. Used when the browser calls Render directly: tiny SSE
 * chunks sit in the proxy buffer, so the UI shows sources and an empty box. */
export async function askChat(opts: {
  question: string;
  chatHistory: { role: "user" | "assistant"; content: string }[];
  topK?: number;
  filterDocType?: string;
  filterYear?: string;
  audience?: Audience;
  signal?: AbortSignal;
}): Promise<ChatResult> {
  const body = JSON.stringify({
    question: opts.question,
    chat_history: opts.chatHistory,
    ...(opts.topK ? { top_k: opts.topK } : {}),
    filter_doc_type: opts.filterDocType || null,
    filter_year: opts.filterYear || null,
    ...(opts.audience ? { audience: opts.audience } : {}),
  });
  const run = () =>
    request<ChatResult>("/chat", { method: "POST", body, signal: opts.signal });
  try {
    return await run();
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 503)) throw e;
    await new Promise((r) => setTimeout(r, 1500));
    return await run();
  }
}

// ── Documents ─────────────────────────────────────────────────────────

export const listDocuments = () =>
  request<DocumentListResponse>("/documents");

// ── Chat (SSE streaming) ──────────────────────────────────────────────

export interface StreamChatOptions {
  question: string;
  chatHistory: { role: "user" | "assistant"; content: string }[];
  topK?: number;
  filterDocType?: string;
  filterYear?: string;
  audience?: Audience;
  signal?: AbortSignal;
  onMode?: (mode: AnswerMode) => void;
  onSources: (sources: Source[]) => void;
  onGuide?: (guide: RoleGuide | null) => void;
  onToken: (token: string) => void;
  onDone: () => void;
  onError: (err: string) => void;
}

export async function streamChat(opts: StreamChatOptions): Promise<void> {
  const res = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question: opts.question,
      chat_history: opts.chatHistory,
      ...(opts.topK ? { top_k: opts.topK } : {}),
      filter_doc_type: opts.filterDocType || null,
      filter_year: opts.filterYear || null,
      ...(opts.audience ? { audience: opts.audience } : {}),
    }),
    signal: opts.signal,
  });

  if (!res.ok) {
    opts.onError(friendlyError(new ApiError(res.status, await readDetail(res))));
    return;
  }
  if (!res.body) {
    opts.onError("Streaming not supported by browser");
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      // SSE events are separated by a blank line
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";

      for (const evt of events) {
        if (!evt.trim()) continue;
        const { event, data } = parseSSE(evt);

        if (event === "mode") {
          try {
            opts.onMode?.(JSON.parse(data) as AnswerMode);
          } catch {}
        } else if (event === "sources") {
          try {
            opts.onSources(JSON.parse(data) as Source[]);
          } catch {}
        } else if (event === "guide") {
          try {
            opts.onGuide?.(JSON.parse(data) as RoleGuide | null);
          } catch {}
        } else if (event === "token") {
          try {
            opts.onToken(JSON.parse(data) as string);
          } catch {
            opts.onToken(data);
          }
        } else if (event === "done") {
          opts.onDone();
          return;
        } else if (event === "error") {
          try {
            const parsed = JSON.parse(data);
            opts.onError(parsed.message ?? data);
          } catch {
            opts.onError(data);
          }
          return;
        }
      }
    }
    opts.onDone();
  } catch (e) {
    if ((e as Error).name === "AbortError") return;
    opts.onError(friendlyError(e));
  }
}

function parseSSE(raw: string): { event: string; data: string } {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of raw.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
  }
  return { event, data: dataLines.join("\n") };
}

export function _historyToApi(messages: ChatMessage[]) {
  return messages
    .filter((m) => m.role === "user" || m.role === "assistant")
    .map((m) => ({ role: m.role, content: m.content }));
}
