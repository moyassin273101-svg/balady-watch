"use client";

import { useTranslate } from "@refinedev/core";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { AssetStatusBadge } from "@/components/ui/asset-status-badge";
import { Notice } from "@/components/ui/form-bits";
import { ErrorState, LoadingState } from "@/components/ui/screen-state";
import { StatusBadge } from "@/components/ui/status-badge";
import { pillClass } from "@/components/ui/status-pill";
import { useLoad } from "@/hooks/use-load";
import { assetHref, isBlockedStatus } from "@/lib/asset-status";
import { formatDate, formatDateTime } from "@/lib/datetime";
import { hasVersions, listAssetVersions } from "@/lib/license-intake";
import { can } from "@/lib/permissions";
import { isNotFoundError } from "@/lib/query-retry";
import { toneFromDaysLeft } from "@/lib/status";
import { openedCaseHref } from "@/lib/status-preview";
import { daysLeftText } from "@/lib/time-text";
import { useAuth } from "@/providers/auth-provider";
import type { AssetItem } from "@/types";

import { AssetDocuments } from "./asset-documents";
import { AssetVersions } from "./asset-versions";
import { StatusChange } from "./status-change";

/** A license: its fields and status, the status change, its documents and its versions. */
export function AssetPage({ id, branch, kind }: { id: number; branch: string; kind: string }) {
  const t = useTranslate();
  const { user } = useAuth();
  const versions = useLoad(() => listAssetVersions(branch, kind), `${branch}|${kind}`);
  const asset = versions.data?.find((item) => item.id === id) ?? null;
  const missing = versions.data !== null && asset === null;
  const gone = missing || (versions.error !== null && isNotFoundError(versions.error));
  // The case the last status change opened (kept here: the card is rebuilt when the status changes).
  const [opened, setOpened] = useState<{ assetId: number; caseId: number } | null>(null);
  const openedCase = opened?.assetId === id ? opened.caseId : null;

  return (
    <section>
      <Link href="/assets" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowRight className="size-4" aria-hidden />
        {t("intake.back")}
      </Link>
      {versions.loading && <LoadingState />}
      {!versions.loading && gone && (
        <div className="mt-4">
          <ErrorState error={{ message: t("assetPage.notFound") }} />
        </div>
      )}
      {!versions.loading && !gone && versions.error && (
        <div className="mt-4">
          <ErrorState error={versions.error} onRetry={versions.reload} />
        </div>
      )}
      {asset && versions.data && (
        <div className="mt-2 space-y-4">
          <AssetHeader asset={asset} canSeeCases={can(user?.permissions, "cases", "read")} />
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-4">
              {can(user?.permissions, "assets", "update") && asset.superseded_at == null && (
                <StatusChange
                  key={asset.status}
                  asset={asset}
                  onChanged={(result) => {
                    setOpened(result.opened_case_id ? { assetId: id, caseId: result.opened_case_id } : null);
                    versions.reload();
                  }}
                />
              )}
              {openedCase !== null && <OpenedCase caseId={openedCase} />}
              <AssetDocuments assetId={asset.id} />
            </div>
            {hasVersions(asset.kind) && <AssetVersions versions={versions.data} currentId={asset.id} />}
          </div>
        </div>
      )}
    </section>
  );
}

/** After a save that opened a case: say so, with the way to it. */
function OpenedCase({ caseId }: { caseId: number }) {
  const t = useTranslate();
  const href = openedCaseHref({ opened_case_id: caseId });
  return (
    <Notice tone="ok">
      <span className="font-semibold">{t("assetStatus.openedCase")}</span>{" "}
      {href && <Link href={href} className="underline">{t("assetStatus.openCase", { id: caseId })}</Link>}
    </Notice>
  );
}

function AssetHeader({ asset, canSeeCases }: { asset: AssetItem; canSeeCases: boolean }) {
  const t = useTranslate();
  const archived = asset.superseded_at != null;
  return (
    <header className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-bold">{t(`assetKinds.${asset.kind}`, asset.kind)}</h1>
        <AssetStatusBadge status={asset.status} />
        {archived && <span className={pillClass("neutral")}>{t("assetPage.archived")}</span>}
        {!archived && <StatusBadge tone={toneFromDaysLeft(asset.days_left)}>{daysLeftText(asset.days_left, t)}</StatusBadge>}
      </div>
      <p className="text-sm text-muted">
        <span className="font-mono" dir="ltr">{asset.number ?? "—"}</span> • {asset.branch_name} ({asset.branch_code})
      </p>
      <dl className="flex flex-wrap gap-x-8 gap-y-1 text-sm">
        <div><dt className="inline text-muted">{t("assets.issue")}: </dt><dd className="inline">{asset.issue_date ? formatDate(asset.issue_date) : "—"}</dd></div>
        <div><dt className="inline text-muted">{t("assets.expiry")}: </dt><dd className="inline">{formatDate(asset.expiry_date)}</dd></div>
      </dl>
      {isBlockedStatus(asset.status) && (
        <Notice tone="danger">
          <span className="font-semibold">{t(`assetPage.blocked.${asset.status}`)}</span>
          {asset.status_reason && <> {t("assetPage.reason", { reason: asset.status_reason })}</>}
        </Notice>
      )}
      {archived && asset.superseded_at && (
        <Notice tone="info">
          {t("assetPage.archivedAt", { at: formatDateTime(asset.superseded_at) })}{" "}
          {asset.superseded_by_id != null && (
            <Link href={assetHref({ ...asset, id: asset.superseded_by_id })} className="font-semibold underline">
              {t("assetPage.openNewer")}
            </Link>
          )}
        </Notice>
      )}
      {canSeeCases && asset.open_case_id !== null && (
        <Link href={`/cases/${asset.open_case_id}`} className="inline-block text-sm font-semibold text-brand underline">
          {t("assetPage.openCase")}
        </Link>
      )}
    </header>
  );
}
