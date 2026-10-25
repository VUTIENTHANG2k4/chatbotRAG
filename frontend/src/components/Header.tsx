"use client";

import { BookOpen, Menu, Plus } from "lucide-react";
import Logo from "./Logo";

/** Mobile-only top bar. On desktop the brand lives in the sidebar. */
export default function Header({
  onMenu,
  onNew,
  onOpenToc,
}: {
  onMenu: () => void;
  onNew: () => void;
  onOpenToc: () => void;
}) {
  return (
    <header className="md:hidden sticky top-0 z-20 flex items-center gap-2 border-b border-line bg-paper px-3 py-2">
      <button
        onClick={onMenu}
        className="inline-flex h-10 w-10 items-center justify-center rounded-[10px] text-ink-2 hover:bg-paper-muted"
        aria-label="Mở danh sách phiên"
      >
        <Menu size={20} />
      </button>
      <div className="flex flex-1 items-center justify-center gap-2">
        <Logo size={24} />
        <span className="font-serif text-[15px] font-semibold">Luật Lao động</span>
      </div>
      <button
        onClick={onOpenToc}
        className="inline-flex h-10 w-10 items-center justify-center rounded-[10px] text-ink-2 hover:bg-paper-muted"
        aria-label="Mục lục Bộ luật"
      >
        <BookOpen size={19} />
      </button>
      <button
        onClick={onNew}
        className="inline-flex h-10 w-10 items-center justify-center rounded-[10px] text-brand-600 hover:bg-paper-muted"
        aria-label="Cuộc hỏi đáp mới"
      >
        <Plus size={20} />
      </button>
    </header>
  );
}
