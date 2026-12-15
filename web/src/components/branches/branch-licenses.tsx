"use client";

import { useTranslate } from "@refinedev/core";
import Link from "next/link";

import { AssetStatusBadge } from "@/components/ui/asset-status-badge";
import { assetHref } from "@/lib/asset-status";
import { formatDate } from "@/lib/datetime";
import { can } from "@/lib/permissions";
import { daysLeftText } from "@/lib/time-text";
import { useAuth } from "@/providers/auth-provider";
import type { AssetItem } from "@/types";

const COLUMNS = ["kind", "number", "expiry", "days", "status", "open"] as const;

/** The branch's current licenses, soonest expiry first (the API's order). */
export function BranchLicenses({ licenses, kinds, partial }: { licenses: AssetItem[]; kinds: Map<string, string>; partial: boolean }) {
  const t = useTranslate();
  const { user } = useAuth();
  const canSeeCases = can(user?.permissions, "cases", "read");
  return (
    <section className="rounded-[14px] border border-line bg-surface p-4" aria-labelledby="branch-licenses">
      <h2 id="branch-licenses" className="mb-3 text-base font-bold">{t("branches.licenses")}</h2>
      {partial && <p className="mb-2 text-sm text-escalated-ink">{t("branches.licensesPartial")}</p>}
      {licenses.length === 0 ? (
        <p className="text-sm text-muted">{t("branches.noLicenses")}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-muted">
              <tr>
                {COLUMNS.map((column) => (
                  <th key={column} scope="col" className="px-2 py-2 text-start font-medium">{t(`branches.licenseColumns.${column}`)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {licenses.map((license) => (
                <tr key={license.id} className="border-t border-line">
                  <td className="px-2 py-2">{kinds.get(license.kind) ?? license.kind}</td>
                  <td className="px-2 py-2"><span className="font-mono text-xs" dir="ltr">{license.number ?? "—"}</span></td>
                  <td className="px-2 py-2">{license.expiry_date ? formatDate(license.expiry_date) : "—"}</td>
                  <td className="px-2 py-2">{license.days_left === null ? "—" : daysLeftText(license.days_left, t)}</td>
                  <td className="px-2 py-2"><AssetStatusBadge status={license.status} /></td>
                  <td className="px-2 py-2">
                    {canSeeCases && license.open_case_id ? (
                      <Link href={`/cases/${license.open_case_id}`} className="font-semibold text-brand hover:underline">{t("branches.openCase")}</Link>
                    ) : (
                      <Link href={assetHref(license)} className="font-semibold text-brand hover:underline">{t("branches.openLicense")}</Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
