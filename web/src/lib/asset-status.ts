/**
 * How a license's status is shown everywhere (lists, the asset page, the case page).
 * `status` is plain text in the contract (app/models/assets.py ASSET_STATUSES); a value the
 * web does not know is shown as the API sent it, in the neutral style.
 */
export const ASSET_STATUSES = ["active", "renewing", "in_renewal", "expired", "suspended", "cancelled"] as const;
/**
 * The status filter's options. `renewing` is left out: the system now writes `in_renewal`
 * (#111), and both read «قيد التجديد». Old rows still show their label and badge.
 */
export const FILTER_STATUSES = ASSET_STATUSES.filter((status) => status !== "renewing");
/** The statuses a person records by hand (AssetStatusChange). */
export const MANUAL_STATUSES = ["active", "suspended", "cancelled"] as const;
export type ManualStatus = (typeof MANUAL_STATUSES)[number];

const NEUTRAL = "bg-canvas text-muted";
/** Literal class names so Tailwind can see them. Suspended is orange, cancelled is red. */
const STATUS_CLASSES: Record<string, string> = {
  active: "bg-ok-soft text-ok-ink",
  renewing: "bg-brand-soft text-brand",
  in_renewal: "bg-brand-soft text-brand",
  expired: "bg-warning-soft text-warning-ink",
  suspended: "bg-escalated-soft text-escalated-ink",
  cancelled: "bg-danger-soft text-danger-ink",
};

export function assetStatusClass(status: string): string {
  return Object.hasOwn(STATUS_CLASSES, status) ? STATUS_CLASSES[status] : NEUTRAL;
}

/** The i18n key of a status label; callers pass the status itself as the fallback. */
export function assetStatusKey(status: string): string {
  return `assets.assetStatus.${status}`;
}

/** Suspended or cancelled: the license is not valid, whatever its expiry date says. */
export function isBlockedStatus(status: string): boolean {
  return status === "suspended" || status === "cancelled";
}

/** Where a license's page lives: the id, plus the branch and kind its versions are listed by. */
export function assetHref(asset: { id: number; branch_code: string; kind: string }): string {
  const query = new URLSearchParams({ branch: asset.branch_code, kind: asset.kind });
  return `/assets/${asset.id}?${query.toString()}`;
}
