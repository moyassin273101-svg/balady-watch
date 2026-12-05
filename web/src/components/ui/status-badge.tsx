import type { ReactNode } from "react";

import type { StatusTone } from "@/lib/status";

/** Literal class names so Tailwind can see them. */
export const TONE_CLASSES: Record<StatusTone, { badge: string; dot: string; border: string }> = {
  ok: { badge: "bg-ok-soft text-ok-ink", dot: "bg-ok", border: "border-s-ok" },
  warning: { badge: "bg-warning-soft text-warning-ink", dot: "bg-warning", border: "border-s-warning" },
  escalated: { badge: "bg-escalated-soft text-escalated-ink", dot: "bg-escalated", border: "border-s-escalated" },
  danger: { badge: "bg-danger-soft text-danger-ink", dot: "bg-danger", border: "border-s-danger" },
};

export function StatusBadge({ tone, children }: { tone: StatusTone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone].badge}`}
    >
      <span className={`size-2 rounded-full ${TONE_CLASSES[tone].dot}`} aria-hidden />
      {children}
    </span>
  );
}
