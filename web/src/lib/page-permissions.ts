import { canPermission } from "@/lib/permissions";

/**
 * The one map page → permission ("resource:action" of GET /me). The sidebar and the page
 * guard of the app shell both read it, so a link is shown exactly when its page opens.
 * `null` = every signed-in user. This is convenience only: the API refuses on its own.
 *
 * The permission is the one the page's first API call needs (api/*.py):
 * - /admin and /audit: `require_global("users", "manage")` / `("audit", "read")`.
 * - /robot-console: `require_global("rpa_console", "listen")`, the robot PC's own role.
 * - /reports has no endpoint and no role holds `reports:read`, so only `*:*` sees it.
 */
const PAGE_PERMISSIONS: readonly (readonly [string, string | null])[] = [
  ["/dashboard", "assets:read"],
  ["/tasks/open", null], // email links: the token decides, for any signed-in user
  ["/tasks", "tasks:read"],
  ["/robots", "robots:diagnose"],
  ["/robot-console", "rpa_console:listen"],
  ["/admin/robots", "robots:manage"],
  ["/admin/robot-clients", "robots:manage"],
  ["/admin/case-triggers", "case_triggers:manage"],
  ["/admin/renewal-versions", "case_settings:manage"],
  ["/cases", "cases:read"],
  ["/assets", "assets:read"],
  ["/assets/upload", "assets:create"],
  ["/assets/import", "imports:create"],
  ["/branches", "branches:read"],
  ["/branches/import", "imports:create"],
  ["/calendar", "assets:read"],
  ["/reports", "reports:read"],
  ["/admin", "users:manage"],
  ["/audit", "audit:read"],
];

/** The permission of the page at `pathname` (longest matching route), null when it needs none. */
export function pagePermission(pathname: string): string | null {
  let best: readonly [string, string | null] | null = null;
  for (const entry of PAGE_PERMISSIONS) {
    const [route] = entry;
    const matches = pathname === route || pathname.startsWith(`${route}/`);
    if (matches && (!best || route.length > best[0].length)) best = entry;
  }
  return best ? best[1] : null;
}

/** Whether the user may open the page (wildcards included, see lib/permissions.ts). */
export function canOpenPage(permissions: readonly string[] | null | undefined, pathname: string): boolean {
  const permission = pagePermission(pathname);
  return permission === null || canPermission(permissions, permission);
}
