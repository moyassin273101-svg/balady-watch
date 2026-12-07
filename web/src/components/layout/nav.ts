import {
  CalendarDays,
  ChartColumn,
  Files,
  LayoutDashboard,
  ListTodo,
  Monitor,
  ScrollText,
  ShieldCheck,
  SquareKanban,
  Store,
  type LucideIcon,
} from "lucide-react";

/** Sidebar order; Dashboard was added ahead of the DESIGN.md §6 list. */
export const NAV_ITEMS: { href: string; labelKey: string; icon: LucideIcon }[] = [
  { href: "/dashboard", labelKey: "nav.dashboard", icon: LayoutDashboard },
  { href: "/tasks", labelKey: "nav.tasks", icon: ListTodo },
  { href: "/robots", labelKey: "nav.robots", icon: Monitor },
  { href: "/cases", labelKey: "nav.cases", icon: SquareKanban },
  { href: "/assets", labelKey: "nav.assets", icon: Files },
  { href: "/branches", labelKey: "nav.branches", icon: Store },
  { href: "/calendar", labelKey: "nav.calendar", icon: CalendarDays },
  { href: "/reports", labelKey: "nav.reports", icon: ChartColumn },
  { href: "/admin", labelKey: "nav.admin", icon: ShieldCheck },
  { href: "/audit", labelKey: "nav.audit", icon: ScrollText },
];
