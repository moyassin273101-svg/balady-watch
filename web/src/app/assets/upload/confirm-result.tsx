"use client";

import { useTranslate } from "@refinedev/core";
import { CircleCheck } from "lucide-react";
import Link from "next/link";

import { BTN_PRIMARY, BTN_SECONDARY, Notice } from "@/components/ui/form-bits";
import { assetHref } from "@/lib/asset-status";
import { formatDate } from "@/lib/datetime";
import type { ConfirmResult } from "@/types";

/** Step 3: what was saved, what was archived, and the dependency warnings the API returned. */
export function ConfirmResultView({ result, onAnother }: { result: ConfirmResult; onAnother: () => void }) {
  const t = useTranslate();
  const { asset } = result;
  return (
    <div className="space-y-4 rounded-xl border border-line bg-surface p-5">
      <p className="flex items-center gap-2 text-lg font-semibold text-ok-ink">
        <CircleCheck className="size-5" aria-hidden />
        {t("intake.saved.title")}
      </p>
      <p className="text-sm">
        {t("intake.saved.body", { kind: t(`assetKinds.${asset.kind}`, asset.kind), branch: asset.branch_code, expiry: formatDate(asset.expiry_date) })}
      </p>
      {result.superseded_asset_ids.length > 0 && <Notice tone="info">{t("intake.saved.archived")}</Notice>}
      {result.dependency_warnings.length > 0 && (
        <Notice tone="warning">
          <p className="font-semibold">{t("intake.saved.warnings")}</p>
          <ul className="mt-1 list-disc ps-5">
            {result.dependency_warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </Notice>
      )}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onAnother} className={BTN_SECONDARY}>
          {t("intake.saved.another")}
        </button>
        <Link href={assetHref(asset)} className={BTN_PRIMARY}>
          {t("intake.saved.open")}
        </Link>
      </div>
    </div>
  );
}
