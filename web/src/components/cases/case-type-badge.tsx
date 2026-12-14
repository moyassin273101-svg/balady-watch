"use client";

import { useTranslate } from "@refinedev/core";

/**
 * Which kind of case this is, by the situation that opened it (`trigger`): shown for a
 * suspension-lift or reissue case; a renewal (`expiring`, the usual case) shows nothing.
 * An unknown value is shown as the API sent it.
 */
export function CaseTypeBadge({ trigger }: { trigger: string | null | undefined }) {
  const t = useTranslate();
  if (!trigger || trigger === "expiring") return null;
  return (
    <span className="inline-flex whitespace-nowrap rounded-full bg-escalated-soft px-2 py-0.5 text-xs font-medium text-escalated-ink">
      {t(`caseTriggers.caseType.${trigger}`, trigger)}
    </span>
  );
}
