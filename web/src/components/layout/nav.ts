import {
  CalendarDays,
  ChartColumn,
  Files,
  GitBranch,
  KeyRound,
  LayoutDashboard,
  ListTodo,
  Monitor,
  MonitorPlay,
  ScrollText,
  Settings,
  ShieldCheck,
  SquareKanban,
  Store,
  Workflow,
  type LucideIcon,
} from "lucide-react";

import { canOpenPage } from "@/lib/page-permissions";

export interface NavItem {
  href: string;
  labelKey: string;
  icon: LucideIcon;
  /** Match only the exact path, not sub-routes. */
  exact?: boolean;
  /** Listed under «المزيد» in the top bar, not in the bar itself. */
  more?: boolean;
}

/**
 * Top bar order (Deraah brand, owner 2026-12-20): the bar's links first, then the «المزيد»
 * menu's. «مهامي» sits in the bar after «الحالات»: most people work from it.
 */
export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", labelKey: "nav.dashboard", icon: LayoutDashboard },
  { href: "/cases", labelKey: "nav.cases", icon: SquareKanban },
  { href: "/tasks", labelKey: "nav.tasks", icon: ListTodo },
  { href: "/assets", labelKey: "nav.assets", icon: Files },
  { href: "/branches", labelKey: "nav.branches", icon: Store },
  { href: "/robots", labelKey: "nav.robots", icon: Monitor },
  { href: "/audit", labelKey: "nav.audit", icon: ScrollText },
  { href: "/calendar", labelKey: "nav.calendar", icon: CalendarDays, more: true },
  { href: "/reports", labelKey: "nav.reports", icon: ChartColumn, more: true },
  { href: "/robot-console", labelKey: "nav.robotConsole", icon: MonitorPlay, more: true },
  { href: "/admin/robots", labelKey: "nav.manageRobots", icon: Settings, more: true },
  { href: "/admin/robot-clients", labelKey: "nav.robotClients", icon: KeyRound, more: true },
  { href: "/admin/case-triggers", labelKey: "nav.caseTriggers", icon: Workflow, more: true },
  { href: "/admin/renewal-versions", labelKey: "nav.renewalVersions", icon: GitBranch, more: true },
  { href: "/admin", labelKey: "nav.admin", icon: ShieldCheck, exact: true, more: true },
];

/** Whether `pathname` is the item's page (or one under it, unless the item is exact). */
export function isActiveNav(item: NavItem, pathname: string): boolean {
  return item.exact ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`);
}

/**
 * The links the signed-in user may see: exactly the pages they may open
 * (lib/page-permissions.ts, wildcards included). The API still enforces every call.
 */
export function visibleNavItems(permissions: readonly string[]): NavItem[] {
  return NAV_ITEMS.filter((item) => canOpenPage(permissions, item.href));
}
