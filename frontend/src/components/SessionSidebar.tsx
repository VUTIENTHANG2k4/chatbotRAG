"use client";

import {
  BookOpen,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { audienceLabel } from "@/lib/audience";
import type { HealthResponse, Session } from "@/lib/types";
import { cn } from "@/lib/utils";
import Logo from "./Logo";

interface Props {
  sessions: Session[];
  activeId: string;
  /** Desktop: expanded (true) or icon rail (false). */
  open: boolean;
  /** Mobile: drawer visible. */
  drawerOpen: boolean;
  health: HealthResponse | null;
  healthFailed: boolean;
  onToggle: () => void;
  onCloseDrawer: () => void;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
  onOpenToc: () => void;
}

function formatDate(ts: number): string {
  const d = new Date(ts);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffDays = Math.floor(diffMs / 86_400_000);

  if (diffDays === 0) {
    return d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
  }
  if (diffDays === 1) return "Hôm qua";
  if (diffDays < 7) return `${diffDays} ngày trước`;
  return d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
}

export default function SessionSidebar({
  sessions,
  activeId,
  open,
  drawerOpen,
  health,
  healthFailed,
  onToggle,
  onCloseDrawer,
  onSelect,
  onNew,
  onDelete,
  onOpenToc,
}: Props) {
  // Collapsed styles only apply from md up; the mobile drawer is always full.
  const rail = !open;

  return (
    <>
      {/* Mobile scrim */}
      <div
        className={cn(
          "fixed inset-0 z-30 bg-ink/40 transition-opacity md:hidden",
          drawerOpen ? "opacity-100" : "pointer-events-none opacity-0",
        )}
        onClick={onCloseDrawer}
        aria-hidden
      />

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-[316px] max-w-[85vw] flex-col border-r border-line bg-paper-side shadow-xl transition-transform duration-200",
          "md:static md:z-auto md:max-w-none md:translate-x-0 md:shadow-none md:transition-[width]",
          drawerOpen ? "translate-x-0" : "-translate-x-full",
          rail ? "md:w-16" : "md:w-[280px]",
        )}
      >
        {/* Brand */}
        <div className={cn("flex items-center gap-2.5 px-4 py-4", rail && "md:justify-center md:px-0")}>
          <Logo size={36} className={cn(rail && "md:hidden")} />
          <div className={cn("min-w-0 flex-1", rail && "md:hidden")}>
            <p className="font-serif text-[17px] font-semibold leading-tight">Luật Lao động</p>
            <p className="truncate text-xs text-ink-3">Trả lời có trích Điều, Khoản</p>
          </div>
          <button
            onClick={onToggle}
            className="hidden md:inline-flex rounded-md p-1.5 text-ink-3 hover:bg-paper-muted hover:text-ink-2"
            aria-label={open ? "Thu gọn thanh bên" : "Mở rộng thanh bên"}
          >
            {open ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
          </button>
          <button
            onClick={onCloseDrawer}
            className="md:hidden inline-flex h-10 w-10 items-center justify-center rounded-[10px] text-ink-2 hover:bg-paper-muted"
            aria-label="Đóng"
          >
            <X size={20} />
          </button>
        </div>

        {/* New session */}
        <div className={cn("px-4 py-1", rail && "md:flex md:flex-col md:items-center md:px-2")}>
          <button
            onClick={onNew}
            className={cn(
              "flex w-full items-center justify-center gap-2 rounded-[10px] bg-brand-600 px-3.5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-brand-700",
              rail && "md:h-10 md:w-10 md:p-0",
            )}
            aria-label="Cuộc hỏi đáp mới"
          >
            <Plus size={16} className="shrink-0" />
            <span className={cn(rail && "md:hidden")}>Cuộc hỏi đáp mới</span>
          </button>
          <button
            onClick={onOpenToc}
            className={cn(
              "mt-2 flex w-full items-center justify-center gap-2 rounded-[10px] border border-line bg-white px-3.5 py-2 text-sm font-medium text-ink-2 transition-colors hover:text-brand-600",
              rail && "md:h-10 md:w-10 md:p-0",
            )}
            aria-label="Tra cứu Bộ luật"
            title="Tra cứu Bộ luật"
          >
            <BookOpen size={16} className="shrink-0" />
            <span className={cn(rail && "md:hidden")}>Tra cứu Bộ luật</span>
          </button>
        </div>

        {/* Session list */}
        <nav className={cn("flex-1 overflow-y-auto px-4 py-4", rail && "md:hidden")}>
          <p className="mb-2 px-1 text-[11px] font-semibold uppercase tracking-[0.06em] text-ink-3">
            Gần đây
          </p>
          {sessions.length === 0 && (
            <p className="px-1 pt-4 text-xs text-ink-3">Chưa có phiên nào</p>
          )}
          <ul className="space-y-0.5">
            {sessions.map((s) => {
              const isActive = s.id === activeId;
              return (
                <li key={s.id}>
                  <div
                    className={cn(
                      "group flex cursor-pointer items-center gap-2.5 rounded-[10px] border px-2.5 py-2 transition-colors",
                      isActive
                        ? "border-line bg-white shadow-sm"
                        : "border-transparent hover:bg-paper-muted",
                    )}
                    onClick={() => onSelect(s.id)}
                  >
                    <MessageSquare
                      size={15}
                      className={cn("shrink-0", isActive ? "text-brand-600" : "text-ink-3")}
                    />
                    <div className="min-w-0 flex-1">
                      <p
                        className={cn(
                          "truncate text-[13px] leading-snug",
                          isActive ? "font-semibold text-ink" : "text-ink-2",
                        )}
                      >
                        {s.title || "Cuộc hỏi đáp mới"}
                      </p>
                      <p className="mt-0.5 text-[11px] text-ink-3">
                        {formatDate(s.createdAt)}
                        {s.audience && ` · ${audienceLabel(s.audience)}`}
                      </p>
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onDelete(s.id);
                      }}
                      className="shrink-0 rounded p-1 text-ink-3 transition-colors hover:text-red-600 focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100"
                      aria-label="Xóa phiên"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </nav>

        {/* Rail: icon per session */}
        <div className={cn("hidden flex-1 flex-col items-center gap-1 overflow-y-auto px-2 py-3", rail && "md:flex")}>
          {sessions.slice(0, 20).map((s) => (
            <button
              key={s.id}
              onClick={() => onSelect(s.id)}
              className={cn(
                "rounded-md p-2 transition-colors",
                s.id === activeId
                  ? "bg-white text-brand-600 shadow-sm"
                  : "text-ink-3 hover:bg-paper-muted hover:text-ink-2",
              )}
              title={s.title || "Cuộc hỏi đáp mới"}
              aria-label={s.title || "Cuộc hỏi đáp mới"}
            >
              <MessageSquare size={15} />
            </button>
          ))}
        </div>

        {/* Corpus */}
        <div className={cn("p-4", rail && "md:hidden")}>
          <div className="space-y-2 rounded-xl border border-line bg-white p-3.5">
            <div className="flex items-center gap-2 text-xs font-semibold">
              <BookOpen size={15} className="text-brand-600" />
              Nguồn dữ liệu
            </div>
            <p className="text-xs leading-relaxed text-ink-2">
              Bộ luật Lao động 2019 — VBHN 18/VBHN-VPQH, hợp nhất ngày 12/02/2026
            </p>
            <ServerStatus health={health} failed={healthFailed} />
          </div>
        </div>
      </aside>
    </>
  );
}

function ServerStatus({ health, failed }: { health: HealthResponse | null; failed: boolean }) {
  const [dot, text] = health
    ? health.ready === false
      ? ["bg-amber-500 animate-pulse", "Đang nạp mô hình…"]
      : ["bg-green-600", `${health.total_chunks} đoạn · sẵn sàng`]
    : failed
      ? ["bg-amber-500", "Máy chủ chưa phản hồi"]
      : ["bg-ink-3 animate-pulse", "Đang kết nối máy chủ…"];
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-xs font-medium text-ink-2">
      <span className={cn("h-[7px] w-[7px] rounded-full", dot)} />
      {text}
    </span>
  );
}
