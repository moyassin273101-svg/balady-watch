import { apiFetch } from "@/lib/api";
import type { PortalAccountItem } from "@/types";

/** GET /admin/portal-accounts: the tenant's accounts for the robot form (no credential, no people). */
export async function listPortalAccounts(): Promise<PortalAccountItem[]> {
  const { data } = await apiFetch<PortalAccountItem[]>("/admin/portal-accounts");
  return data;
}

/** What the account select shows: still loading, the list failed, no account yet, or the list. */
export type AccountsView = "loading" | "error" | "empty" | "ready";

export function accountsView(loaded: { loading: boolean; error: Error | null; data: PortalAccountItem[] | null }): AccountsView {
  if (loaded.loading) return "loading";
  if (loaded.error || !loaded.data) return "error";
  return loaded.data.length === 0 ? "empty" : "ready";
}

/**
 * The select's options, in the API's order. An edited robot keeps its account even if the
 * list no longer has it (the account is read-only on edit), shown by its key.
 */
export function accountOptions(accounts: readonly PortalAccountItem[], current: string): PortalAccountItem[] {
  const key = current.trim();
  if (!key || accounts.some((a) => a.key === key)) return [...accounts];
  return [{ key, portal: "", display_name_ar: key }, ...accounts];
}

/** May a new robot be saved? Only once an account can be chosen from the list. */
export function canSaveWithAccounts(view: AccountsView, isEdit: boolean): boolean {
  return isEdit || view === "ready";
}

/** A portal's Arabic name (`portals.<key>`), or the key itself for a portal without one. */
export function portalLabel(portal: string, t: (key: string, fallback?: string) => string): string {
  return portal ? t(`portals.${portal}`, portal) : "";
}
