import { Scale } from "lucide-react";
import { cn } from "@/lib/utils";

export default function Logo({ size = 36, className }: { size?: number; className?: string }) {
  return (
    <div
      className={cn(
        "shrink-0 inline-flex items-center justify-center bg-brand-600 text-white",
        className,
      )}
      style={{ width: size, height: size, borderRadius: size * 0.28 }}
      aria-hidden
    >
      <Scale size={Math.round(size * 0.55)} />
    </div>
  );
}
