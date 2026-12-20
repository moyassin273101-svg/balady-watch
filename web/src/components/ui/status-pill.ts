/**
 * Status badges (Deraah brand): a pill in the status colour, 12 SemiBold text. White text on
 * the dark tones; ink on warning and escalated, where white would fail WCAG AA (owner,
 * 2026-12-20). Every pair is at least 4.5:1:
 *   danger 4.8, ok 5.3, brand 6.7, neutral 5.3 (white); warning 7.0, escalated 6.7 (ink).
 */
export const PILL = "inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold";

export type PillTone = "danger" | "warning" | "escalated" | "ok" | "brand" | "neutral";

/** Literal classes so Tailwind can see them. */
export const PILL_TONE: Record<PillTone, string> = {
  danger: "bg-danger text-white",
  warning: "bg-warning text-ink",
  escalated: "bg-escalated text-ink",
  ok: "bg-ok text-white",
  brand: "bg-brand text-white",
  neutral: "bg-muted text-white",
};

export function pillClass(tone: PillTone): string {
  return `${PILL} ${PILL_TONE[tone]}`;
}
