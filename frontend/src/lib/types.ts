export type ChatRole = "user" | "assistant";

/** Who is asking. null = not chosen (general answer). */
export type Audience = "worker" | "employer" | null;

/** rag = generated; article = whole article, no LLM; refusal = nothing relevant. */
export type AnswerMode = "rag" | "article" | "refusal";

export interface Session {
  id: string;           // crypto.randomUUID()
  title: string;        // câu hỏi đầu tiên, tối đa 60 ký tự; "" khi phiên mới chưa có câu hỏi
  createdAt: number;    // Date.now()
  messages: ChatMessage[];
  audience?: Audience;
  /** Set by the first question; the role cannot change after it, even if the chat is cleared. */
  roleLocked?: boolean;
}

export interface ChatMessage {
  role: ChatRole;
  content: string;
  sources?: Source[];
  isStreaming?: boolean;
  error?: string;
  mode?: AnswerMode;
  /** Card for the conversation's role (where to get help, procedure); not AI text. */
  guide?: RoleGuide | null;
}

export interface RoleGuide {
  key: string;
  title: string;
  items: { text: string; dieu?: number | null }[];
  /** Information that is not from the indexed law. */
  note?: string | null;
}

export interface Source {
  label: string;
  source: string;
  title?: string;
  doc_type?: string;
  year?: string | null;
  page?: number | null;
  chunk_index?: number | null;
  snippet: string;
  rrf_score: number;
  dieu?: string | null;
  /** Article openable in the catalog; null for other documents or lettered articles. */
  article?: number | null;
}

export type ArticleAudience = "worker" | "employer" | "general";

export interface ArticleSummary {
  number: number;
  title: string;
  audience: ArticleAudience;
}

export interface ArticleIndex {
  source: string;
  total: number;
  chapters: { numeral: string; title: string; articles: ArticleSummary[] }[];
  missing: number[];
}

export interface Article {
  number: number;
  title: string;
  text: string;
  source: string;
  pages: number[];
  chapter: string | null;
  chapter_title: string | null;
  audience: ArticleAudience;
}

export interface DocumentInfo {
  source: string;
  title: string;
  doc_type: string;
  year?: string | null;
  chunk_count: number;
}

export interface DocumentListResponse {
  total_documents: number;
  total_chunks: number;
  documents: DocumentInfo[];
}

export interface HealthResponse {
  status: string;
  app_name: string;
  app_version: string;
  llm_provider: string;
  embed_provider: string;
  total_chunks: number;
  /** False while the backend loads its models at startup. */
  ready?: boolean;
}
