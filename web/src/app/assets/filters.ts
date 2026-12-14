export const PAGE_SIZE = 20;

export const KINDS = ["balady", "civil_defense", "commercial_register", "signboard", "other"] as const;

/** Server-side expiry filters. `all` and the windows map to `expires_within`/`expired`. */
export const EXPIRY_OPTIONS = [
  { value: "all", key: "assets.anyExpiry" },
  { value: "expired", key: "assets.expiredOnly" },
  { value: "90", key: "assets.withinDays", days: 90 },
  { value: "30", key: "assets.withinDays", days: 30 },
  { value: "7", key: "assets.withinDays", days: 7 },
] as const;

export function buildFilters(
  branch: string,
  kind: string,
  search: string,
  expiry: string,
  status = "all",
): { field: string; operator: "eq"; value: unknown }[] {
  const items: { field: string; operator: "eq"; value: unknown }[] = [];
  if (branch !== "all") items.push({ field: "branch_code", operator: "eq", value: branch });
  if (kind !== "all") items.push({ field: "kind", operator: "eq", value: kind });
  if (status !== "all") items.push({ field: "status", operator: "eq", value: status });
  if (search !== "") items.push({ field: "q", operator: "eq", value: search });
  if (expiry === "expired") items.push({ field: "expired", operator: "eq", value: true });
  if (expiry !== "all" && expiry !== "expired") {
    items.push({ field: "expires_within", operator: "eq", value: Number(expiry) });
  }
  return items;
}
