"use client";

import { useTranslate } from "@refinedev/core";

import { useLoad } from "@/hooks/use-load";
import { regionsById } from "@/lib/branches-api";
import { formatDate } from "@/lib/datetime";
import type { MasterImportLicense, MasterImportRow } from "@/types";

const BRANCH_TONE: Record<string, string> = {
  create: "bg-brand-soft text-brand",
  update: "bg-warning-soft text-warning-ink",
  unchanged: "bg-canvas text-muted",
};

function Lines({ items, tone }: { items: string[]; tone: string }) {
  if (items.length === 0) return null;
  return <ul className={`list-disc ps-4 text-xs ${tone}`}>{items.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>;
}

/** The branch part: what the commit does to the branch, or why the row is refused (the API's Arabic reasons). */
function BranchCell({ row }: { row: MasterImportRow }) {
  const t = useTranslate();
  if (!row.valid || row.branch_action === null) {
    return <Lines items={row.reasons.length > 0 ? row.reasons : [t("licenseImport.invalidRow")]} tone="text-danger-ink" />;
  }
  return (
    <div className="space-y-1">
      <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${BRANCH_TONE[row.branch_action]}`}>{t(`masterImport.branchActions.${row.branch_action}`)}</span>
      {row.branch_changes.length > 0 && <p className="text-xs text-muted">{t("masterImport.changes", { fields: row.branch_changes.map((field) => t(`masterImport.fields.${field}`, field)).join("، ") })}</p>}
    </div>
  );
}

/** One license of the row: kind, number, expiry, what happens to it, and why when it is skipped or refused. */
function LicenseLine({ license }: { license: MasterImportLicense }) {
  const t = useTranslate();
  const refused = license.action === "invalid" || license.action === "skip";
  return (
    <li className="space-y-0.5">
      <span className="font-medium">{t(`assetKinds.${license.kind}`, license.kind)}</span>
      {license.number && <span className="ms-2 font-mono text-xs text-muted" dir="ltr">{license.number}</span>}
      {license.expiry_date && <span className="ms-2 text-xs text-muted">{formatDate(license.expiry_date)}</span>}
      <span className={`ms-2 text-xs ${refused ? "text-danger-ink" : "text-ok-ink"}`}>
        {license.action ? t(`masterImport.licenseActions.${license.action}`) : "—"}
      </span>
      {license.hijri_only && <span className="ms-2 rounded-full bg-warning-soft px-2 py-0.5 text-xs text-warning-ink">{t("masterImport.hijriOnly")}</span>}
      <Lines items={license.reasons} tone="text-danger-ink" />
      <Lines items={license.warnings} tone="text-warning-ink" />
    </li>
  );
}

/** The sheet's licenses; kinds the sheet left empty (no number, no date) are counted, not listed. */
function RowLicenses({ licenses }: { licenses: MasterImportLicense[] }) {
  const t = useTranslate();
  const given = licenses.filter((license) => license.number || license.expiry_date || license.hijri_only || license.action === "invalid");
  const empty = licenses.length - given.length;
  if (given.length === 0 && empty === 0) return <span className="text-muted">—</span>;
  return (
    <div className="space-y-1.5">
      {given.length > 0 && <ul className="space-y-1.5">{given.map((license, index) => <LicenseLine key={`${license.kind}-${index}`} license={license} />)}</ul>}
      {empty > 0 && <p className="text-xs text-muted">{t("masterImport.emptyKinds", { count: empty })}</p>}
    </div>
  );
}

/** Region names by the sheet's region code; the code itself while they load or when they are not readable. */
function useRegionNames(): (code: string | null) => string | null {
  const regions = useLoad(regionsById, "regions");
  const byCode = new Map([...(regions.data?.values() ?? [])].map((region) => [region.code, region.name]));
  return (code) => (code ? byCode.get(code) ?? code : null);
}

export function MasterRowsTable({ rows }: { rows: MasterImportRow[] }) {
  const t = useTranslate();
  const regionName = useRegionNames();
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="w-full text-sm">
        <thead className="bg-canvas text-xs text-muted">
          <tr>
            {(["row", "branch", "branchAction", "licenses"] as const).map((col) => (
              <th key={col} scope="col" className="whitespace-nowrap px-3 py-2 text-start font-medium">{t(`masterImport.columns.${col}`)}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line align-top">
          {rows.map((row) => (
            <tr key={row.row} className={row.valid ? "" : "bg-danger-soft/40"}>
              <td className="px-3 py-2 text-muted tabular-nums">{row.row}</td>
              <td className="px-3 py-2">
                {row.name} <span className="font-mono text-xs text-muted" dir="ltr">({row.code})</span>
                {(row.city || row.region_code) && <span className="block text-xs text-muted">{[row.city, regionName(row.region_code)].filter(Boolean).join(" · ")}</span>}
                <Lines items={row.warnings} tone="text-warning-ink" />
              </td>
              <td className="px-3 py-2"><BranchCell row={row} /></td>
              <td className="px-3 py-2">
                <RowLicenses licenses={row.licenses} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
