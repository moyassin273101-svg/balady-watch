import type { LicenseBand } from "@/lib/license-dashboard";

/**
 * The eight band colours of the design, as literal classes (Tailwind must see them):
 * `bar` fills a bar segment or legend dot, `number` colours a card's figure, `card` adds the
 * card's own accent (suspended is an orange outline, cancelled grey).
 */
export const BAND_STYLE: Record<LicenseBand, { bar: string; number: string; card: string }> = {
  valid: { bar: "bg-ok", number: "text-ok-ink", card: "border-t-4 border-t-ok" },
  d0_30: { bar: "bg-danger", number: "text-danger", card: "border-t-4 border-t-danger" },
  d31_60: { bar: "bg-escalated", number: "text-escalated-ink", card: "border-t-4 border-t-escalated" },
  d61_90: { bar: "bg-warning", number: "text-warning-ink", card: "border-t-4 border-t-warning" },
  in_renewal: { bar: "bg-brand", number: "text-brand", card: "border-t-4 border-t-brand" },
  expired: { bar: "bg-danger-ink", number: "text-danger-ink", card: "border-t-4 border-t-danger-ink" },
  suspended: { bar: "bg-escalated-soft ring-1 ring-inset ring-escalated", number: "text-escalated-ink", card: "border-escalated border-2" },
  cancelled: { bar: "bg-muted", number: "text-muted", card: "border-t-4 border-t-muted" },
};

/** The design's card: white, 1px line, 14px radius. */
export const PANEL = "rounded-[14px] border border-line bg-surface";
