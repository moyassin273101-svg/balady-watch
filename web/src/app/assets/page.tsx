"use client";

import { useList, useTranslate } from "@refinedev/core";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";

import { StatusBadge } from "@/components/ui/status-badge";
import { formatDate } from "@/lib/format";
import { toneFromDaysLeft, type StatusTone } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import type { BranchOut, LicenseOut } from "@/types";

type ToneFilter = "all" | StatusTone;

const TONE_FILTERS: ToneFilter[] = ["all", "ok", "warning", "escalated", "danger"];

export default function AssetsPage() {
  const t = useTranslate();
  const { result, query } = useList<LicenseOut>({ resource: "assets", pagination: { mode: "off" } });
  const branches = useList<BranchOut>({ resource: "branches", pagination: { mode: "off" } });
  const [tone, setTone] = useState<ToneFilter>("all");
  const [branch, setBranch] = useState("all");
  const [search, setSearch] = useState("");

  const branchNames = useMemo(
    () => new Map(branches.result.data.map((b) => [b.code, b.name])),
    [branches.result.data],
  );

  const branchCodes = useMemo(
    () => [...new Set(result.data.map((a) => a.branch_code))].sort(),
    [result.data],
  );

  const rows = useMemo(() => {
    const term = search.trim().toLowerCase();
    return result.data
      .filter((a) => (tone === "all" ? true : toneFromDaysLeft(a.days_left) === tone))
      .filter((a) => branch === "all" || a.branch_code === branch)
      .filter((a) => (term === "" ? true : (a.number ?? "").toLowerCase().includes(term)))
      .sort((a, b) => a.days_left - b.days_left);
  }, [result.data, tone, branch, search]);

  return (
    <section>
      <header className="mb-6">
        <h1 className="text-2xl font-bold">{t("assets.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("assets.subtitle")}</p>
      </header>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div role="tablist" className="inline-flex rounded-lg border border-line bg-surface p-1">
          {TONE_FILTERS.map((key) => (
            <button
              key={key}
              role="tab"
              type="button"
              aria-selected={tone === key}
              onClick={() => setTone(key)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                tone === key ? "bg-brand text-white" : "text-muted hover:text-ink"
              }`}
            >
              {key === "all" ? t("assets.allTones") : t(`status.${key}`)}
            </button>
          ))}
        </div>

        <label className="relative">
          <span className="sr-only">{t("assets.searchPlaceholder")}</span>
          <Search className="pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t("assets.searchPlaceholder")}
            className="w-56 rounded-lg border border-line bg-surface py-2 pe-3 ps-9 text-sm outline-none focus:border-brand"
          />
        </label>

        <label className="flex items-center gap-2 text-sm text-muted">
          <span className="sr-only">{t("assets.branch")}</span>
          <select
            value={branch}
            onChange={(e) => setBranch(e.target.value)}
            className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
          >
            <option value="all">{t("assets.allBranches")}</option>
            {branchCodes.map((code) => (
              <option key={code} value={code}>
                {branchNames.get(code) ?? code} ({code})
              </option>
            ))}
          </select>
        </label>
      </div>

      {query.isLoading && <p className="text-muted">{t("app.loading")}</p>}
      {query.isError && <p className="text-danger-ink">{t("app.error")}</p>}

      {query.isSuccess && rows.length === 0 && (
        <p className="rounded-xl border border-dashed border-line bg-surface p-8 text-center text-muted">{t("assets.none")}</p>
      )}

      {query.isSuccess && rows.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="w-full text-sm">
            <thead className="bg-canvas text-start text-xs text-muted">
              <tr>
                {["number", "kind", "branch", "issue", "expiry", "daysLeft", "status"].map((col) => (
                  <th key={col} scope="col" className="whitespace-nowrap px-4 py-3 text-start font-medium">
                    {t(`assets.${col}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((a) => {
                const assetTone = toneFromDaysLeft(a.days_left);
                return (
                  <tr key={a.id} className="hover:bg-canvas/60">
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs" dir="ltr">
                      {a.number ?? "—"}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">{t(`assetKinds.${a.type}`, a.type)}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      {branchNames.get(a.branch_code) ?? a.branch_code}{" "}
                      <span className="text-xs text-muted">({a.branch_code})</span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">{a.issue_date ? formatDate(a.issue_date) : "—"}</td>
                    <td className="whitespace-nowrap px-4 py-3">{formatDate(a.expiry_date)}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <StatusBadge tone={assetTone}>{daysLeftText(a.days_left, t)}</StatusBadge>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-muted">
                      {t(`assets.assetStatus.${a.status}`, a.status)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
