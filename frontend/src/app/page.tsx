"use client";

import { useCallback, useEffect, useState } from "react";
import ArticleDrawer, { type ArticleView } from "@/components/ArticleDrawer";
import ChatPanel from "@/components/ChatPanel";
import Header from "@/components/Header";
import SessionSidebar from "@/components/SessionSidebar";
import {
  deleteSession,
  getOrCreateInitialSession,
  loadActiveId,
  loadSessions,
  newSession,
  saveActiveId,
  saveSession,
} from "@/lib/sessions";
import { health as fetchHealth } from "@/lib/api";
import type { HealthResponse, Session } from "@/lib/types";

export default function Home() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeId, setActiveId] = useState<string>("");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthFailed, setHealthFailed] = useState(false);
  const [articleView, setArticleView] = useState<ArticleView>(null);
  const openArticle = useCallback((n: number) => setArticleView({ kind: "article", number: n }), []);
  const openToc = useCallback(() => {
    setDrawerOpen(false);
    setArticleView({ kind: "toc" });
  }, []);

  // Render Free sleeps; the first health call also wakes it up.
  useEffect(() => {
    // While the backend warms up its models, check again until it is ready.
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = () =>
      fetchHealth()
        .then((h) => {
          setHealth(h);
          if (h.ready === false) timer = setTimeout(poll, 3000);
        })
        .catch(() => setHealthFailed(true));
    poll();
    return () => clearTimeout(timer);
  }, []);

  // Khởi tạo từ localStorage một lần (client-only)
  useEffect(() => {
    const stored = loadSessions();
    const initial = getOrCreateInitialSession(stored);
    const allSessions = stored.some((s) => s.id === initial.id)
      ? stored
      : [initial, ...stored];
    setSessions(allSessions);

    const savedId = loadActiveId();
    const validId = allSessions.find((s) => s.id === savedId)?.id ?? initial.id;
    setActiveId(validId);
  }, []);

  const activeSession: Session =
    sessions.find((s) => s.id === activeId) ??
    (sessions[0] ?? newSession());

  // Lưu activeId khi đổi
  useEffect(() => {
    if (activeId) saveActiveId(activeId);
  }, [activeId]);

  const handleUpdate = useCallback((updated: Session) => {
    saveSession(updated);
    setSessions((prev) => {
      const idx = prev.findIndex((s) => s.id === updated.id);
      if (idx >= 0) {
        const copy = [...prev];
        copy[idx] = updated;
        return copy;
      }
      return [updated, ...prev];
    });
  }, []);

  const handleNew = useCallback(() => {
    const s = newSession();
    saveSession(s);
    setSessions((prev) => [s, ...prev]);
    setActiveId(s.id);
    setDrawerOpen(false);
  }, []);

  const handleDelete = useCallback(
    (id: string) => {
      deleteSession(id);
      setSessions((prev) => {
        const next = prev.filter((s) => s.id !== id);
        // Nếu xóa phiên đang active, chuyển sang phiên đầu hoặc tạo mới
        if (id === activeId) {
          if (next.length > 0) {
            setActiveId(next[0].id);
          } else {
            const fresh = newSession();
            saveSession(fresh);
            setActiveId(fresh.id);
            return [fresh];
          }
        }
        return next;
      });
    },
    [activeId],
  );

  const handleSelect = useCallback((id: string) => {
    setActiveId(id);
    setDrawerOpen(false);
  }, []);

  return (
    <div className="flex h-dvh bg-paper text-ink">
      <SessionSidebar
        sessions={sessions}
        activeId={activeId}
        open={sidebarOpen}
        drawerOpen={drawerOpen}
        health={health}
        healthFailed={healthFailed}
        onToggle={() => setSidebarOpen((v) => !v)}
        onCloseDrawer={() => setDrawerOpen(false)}
        onSelect={handleSelect}
        onNew={handleNew}
        onDelete={handleDelete}
        onOpenToc={openToc}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header onMenu={() => setDrawerOpen(true)} onNew={handleNew} onOpenToc={openToc} />
        <ChatPanel
          session={activeSession}
          onUpdate={handleUpdate}
          health={health}
          onOpenArticle={openArticle}
          onOpenToc={openToc}
        />
      </div>
      <ArticleDrawer view={articleView} onNavigate={setArticleView} />
    </div>
  );
}
