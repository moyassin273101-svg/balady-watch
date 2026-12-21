import type { ReactNode } from "react";

import type { StatusTone } from "@/lib/status";

import { PILL, PILL_TONE } from "./status-pill";

/** Literal class names so Tailwind can see them. The badge is the status pill (status-pill.ts). */
export const TONE_CLASSES: Record<StatusTone, { badge: string; dot: string; border: string }> = {
  ok: { badge: PILL_TONE.ok, dot: "bg-ok", border: "border-s-ok" },
  warning: { badge: PILL_TONE.warning, dot: "bg-warning", border: "border-s-warning" },
  escalated: { badge: PILL_TONE.escalated, dot: "bg-escalated", border: "border-s-escalated" },
  danger: { badge: PILL_TONE.danger, dot: "bg-danger", border: "border-s-danger" },
};

/** A status pill (Deraah brand): the tone's colour, 12 SemiBold, AA contrast (status-pill.ts). */
export function StatusBadge({ tone, children }: { tone: StatusTone; children: ReactNode }) {
  return <span className={`${PILL} ${TONE_CLASSES[tone].badge}`}>{children}</span>;
}
