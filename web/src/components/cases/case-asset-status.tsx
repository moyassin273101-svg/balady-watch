"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { AssetStatusBadge } from "@/components/ui/asset-status-badge";
import { useLoad } from "@/hooks/use-load";
import { assetHref, isBlockedStatus } from "@/lib/asset-status";
import { listAssetVersions } from "@/lib/license-intake";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";
import type { CaseDetail } from "@/types";

import { CaseTypeBadge } from "./case-type-badge";

/**
 * The case's license on the case page: a link to it and, when the authority suspended or
 * cancelled it, the status with its reason. CaseDetail carries no license status, so it is
 * read from the license list (`assets:read`); without it, or on a failure, nothing is shown.
 */
export function CaseAssetStatus({ c }: { c: Pick<CaseDetail, "asset_id" | "asset_kind" | "branch_code"> }) {
  const { user } = useAuth();
  if (!can(user?.permissions, "assets", "read")) return null;
  return <CaseAssetLine c={c} />;
}

function CaseAssetLine({ c }: { c: Pick<CaseDetail, "asset_id" | "asset_kind" | "branch_code"> }) {
  const t = useTranslate();
  const versions = useLoad(() => listAssetVersions(c.branch_code, c.asset_kind), `${c.branch_code}|${c.asset_kind}`);
  const asset = versions.data?.find((item) => item.id === c.asset_id);
  if (!asset) return null;
  const blocked = isBlockedStatus(asset.status);
  return (
    <p className={`mt-2 flex flex-wrap items-center gap-2 text-sm ${blocked ? "rounded-lg bg-danger-soft px-3 py-2 text-danger-ink" : "text-muted"}`}>
      {blocked && <span className="font-semibold">{t("caseAsset.blocked")}</span>}
      {blocked && <AssetStatusBadge status={asset.status} />}
      {blocked && asset.status_reason && <span>{t("assetPage.reason", { reason: asset.status_reason })}</span>}
      <Link href={assetHref(asset)} className="font-semibold underline">
        {t("caseAsset.open")}
      </Link>
    </p>
  );
}

/** The case page's title: the license kind, and which kind of case it is when not a renewal. */
export function CaseTitle({ c }: { c: Pick<CaseDetail, "asset_kind" | "trigger"> }) {
  const t = useTranslate();
  return (
    <>
      <h1 className="text-2xl font-bold">{t(`assetKinds.${c.asset_kind}`, c.asset_kind)}</h1>
      <CaseTypeBadge trigger={c.trigger} />
    </>
  );
}
