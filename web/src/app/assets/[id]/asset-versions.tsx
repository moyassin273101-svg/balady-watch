"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { AssetStatusBadge } from "@/components/ui/asset-status-badge";
import { assetHref } from "@/lib/asset-status";
import { formatDate, formatDateTime } from "@/lib/datetime";
import type { AssetItem } from "@/types";

/**
 * Every version of this branch's license of this kind: the current one and the archived
 * ones (GET /assets with `include_archived`). Nothing is ever deleted; a new license
 * archives the one before it.
 */
export function AssetVersions({ versions, currentId }: { versions: AssetItem[]; currentId: number }) {
  const t = useTranslate();
  return (
    <section className="rounded-xl border border-line bg-surface">
      <h2 className="border-b border-line px-4 py-3 text-base font-semibold">{t("assetVersions.title")}</h2>
      {versions.length <= 1 && <p className="px-4 py-3 text-sm text-muted">{t("assetVersions.none")}</p>}
      {versions.length > 1 && (
        <ol className="divide-y divide-line">
          {versions.map((version) => (
            <li key={version.id} className={`px-4 py-3 text-sm ${version.id === currentId ? "bg-brand-soft/40" : ""}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-xs" dir="ltr">{version.number ?? "—"}</span>
                <span className="flex items-center gap-2">
                  <AssetStatusBadge status={version.status} />
                  <span className="rounded-full bg-canvas px-2 py-0.5 text-xs text-muted">
                    {t(version.superseded_at == null ? "assetVersions.current" : "assetPage.archived")}
                  </span>
                </span>
              </div>
              <p className="mt-1 text-xs text-muted">
                {t("assetVersions.expiry", { date: formatDate(version.expiry_date) })}
                {version.superseded_at && <> • {t("assetVersions.archivedAt", { at: formatDateTime(version.superseded_at) })}</>}
              </p>
              {version.id === currentId ? (
                <p className="mt-1 text-xs font-medium text-brand">{t("assetVersions.thisOne")}</p>
              ) : (
                <Link href={assetHref(version)} className="mt-1 inline-block text-xs font-semibold text-brand underline">
                  {t("assetVersions.open")}
                </Link>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
