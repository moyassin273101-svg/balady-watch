"use client";

import { useTranslate } from "@refinedev/core";

import type { BranchStatus } from "@/lib/branch-profile";

export function BranchStatusBadge({ status }: { status: BranchStatus }) {
  const t = useTranslate();
  const style = status === "active" ? "bg-ok-soft text-ok-ink" : "bg-canvas text-muted";
  return <span className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${style}`}>{t(`branches.statuses.${status}`)}</span>;
}
