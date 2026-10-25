"use client";

import { ClipboardCheck, Info, LifeBuoy } from "lucide-react";
import type { RoleGuide } from "@/lib/types";

/** Fixed card for the conversation's role, shown under the answer. Not written by the AI. */
export default function RoleGuideCard({
  guide,
  onOpenArticle,
}: {
  guide: RoleGuide;
  onOpenArticle: (n: number) => void;
}) {
  const Icon = guide.key === "worker_help" ? LifeBuoy : ClipboardCheck;
  return (
    <section
      aria-label={guide.title}
      className="rounded-2xl border border-brand-200 bg-brand-50 p-4 md:p-5"
    >
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
        <Icon size={17} className="shrink-0 text-brand-600" />
        <h3 className="text-sm font-semibold text-ink">{guide.title}</h3>
        <span className="text-[11px] text-ink-3">Theo Bộ luật Lao động · không qua AI</span>
      </div>
      <ul className="mt-3 space-y-2">
        {guide.items.map((item, i) => (
          <li key={i} className="flex gap-2.5 text-[13.5px] leading-[20px] text-ink-2">
            <span aria-hidden className="mt-[8px] h-1.5 w-1.5 shrink-0 rounded-full bg-brand-600" />
            <span className="min-w-0">
              {item.text}
              {item.dieu != null && (
                <>
                  {" "}
                  <button
                    type="button"
                    onClick={() => onOpenArticle(item.dieu!)}
                    className="whitespace-nowrap font-medium text-brand-600 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-600"
                  >
                    Điều {item.dieu}
                  </button>
                </>
              )}
            </span>
          </li>
        ))}
      </ul>
      {guide.note && (
        <p className="mt-3 flex gap-2 border-t border-brand-200 pt-3 text-[12.5px] leading-[18px] text-ink-3">
          <Info size={14} className="mt-[2px] shrink-0" />
          <span>{guide.note}</span>
        </p>
      )}
    </section>
  );
}
