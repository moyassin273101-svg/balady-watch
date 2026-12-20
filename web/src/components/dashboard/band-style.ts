import type { LicenseBand } from "@/lib/license-dashboard";

/**
 * The eight band colours of the design, as literal classes (Tailwind must see them):
 * `bar` fills a bar segment or legend dot, `strip` is the card's 36×4 line, `number` colours
 * a card's figure. «قيد التجديد» keeps the brand pink (owner, 2026-12-20).
 */
export const BAND_STYLE: Record<LicenseBand, { bar: string; strip: string; number: string }> = {
  valid: { bar: "bg-ok", strip: "bg-ok", number: "text-ok" },
  d0_30: { bar: "bg-danger", strip: "bg-danger", number: "text-danger" },
  d31_60: { bar: "bg-escalated", strip: "bg-escalated", number: "text-escalated-ink" },
  d61_90: { bar: "bg-warning", strip: "bg-warning", number: "text-warning-ink" },
  in_renewal: { bar: "bg-brand", strip: "bg-brand", number: "text-brand" },
  expired: { bar: "bg-danger-ink", strip: "bg-danger-ink", number: "text-danger-ink" },
  suspended: { bar: "bg-escalated-soft ring-1 ring-inset ring-escalated", strip: "bg-escalated-ink", number: "text-escalated-ink" },
  cancelled: { bar: "bg-muted", strip: "bg-muted", number: "text-muted" },
};

/** The design's card: white, 1px line, 12px radius. */
export const PANEL = "rounded-xl border border-line bg-surface";
