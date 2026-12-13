import {
  CalendarDays,
  ChartColumn,
  Files,
  LayoutDashboard,
  ListTodo,
  Monitor,
  ScrollText,
  Settings,
  ShieldCheck,
  SquareKanban,
  Store,
  type LucideIcon,
} from "lucide-react";

import { canPermission } from "@/lib/permissions";

export interface NavItem {
  href: string;
  labelKey: string;
  icon: LucideIcon;
  /** "resource:action" from GET /me needed to see the link (the API still enforces it). */
  permission?: string;
  /** Match only the exact path, not sub-routes. */
  exact?: boolean;
}

/** Sidebar order; Dashboard was added ahead of the DESIGN.md §6 list. */
export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", labelKey: "nav.dashboard", icon: LayoutDashboard },
  { href: "/tasks", labelKey: "nav.tasks", icon: ListTodo },
  { href: "/robots", labelKey: "nav.robots", icon: Monitor, permission: "robots:diagnose" },
  { href: "/admin/robots", labelKey: "nav.manageRobots", icon: Settings, permission: "robots:manage" },
  { href: "/cases", labelKey: "nav.cases", icon: SquareKanban },
  { href: "/assets", labelKey: "nav.assets", icon: Files },
  { href: "/branches", labelKey: "nav.branches", icon: Store },
  { href: "/calendar", labelKey: "nav.calendar", icon: CalendarDays },
  { href: "/reports", labelKey: "nav.reports", icon: ChartColumn },
  { href: "/admin", labelKey: "nav.admin", icon: ShieldCheck, exact: true },
  { href: "/audit", labelKey: "nav.audit", icon: ScrollText },
];

/** The links the signed-in user may see, from `MeOut.permissions` (wildcards included). */
export function visibleNavItems(permissions: readonly string[]): NavItem[] {
  return NAV_ITEMS.filter((item) => !item.permission || canPermission(permissions, item.permission));
}
