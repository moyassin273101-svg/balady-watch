"use client";

import { useTranslate } from "@refinedev/core";

import { pillClass } from "@/components/ui/status-pill";
import type { BranchStatus } from "@/lib/branch-profile";

export function BranchStatusBadge({ status }: { status: BranchStatus }) {
  const t = useTranslate();
  return <span className={pillClass(status === "active" ? "ok" : "neutral")}>{t(`branches.statuses.${status}`)}</span>;
}
