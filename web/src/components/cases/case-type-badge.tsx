"use client";

import { useTranslate } from "@refinedev/core";

import { pillClass } from "@/components/ui/status-pill";

/**
 * Which kind of case this is, by the situation that opened it (`trigger`): shown for a
 * suspension-lift or reissue case; a renewal (`expiring`, the usual case) shows nothing.
 * An unknown value is shown as the API sent it.
 */
export function CaseTypeBadge({ trigger }: { trigger: string | null | undefined }) {
  const t = useTranslate();
  if (!trigger || trigger === "expiring") return null;
  return (
    <span className={pillClass("escalated")}>
      {t(`caseTriggers.caseType.${trigger}`, trigger)}
    </span>
  );
}
