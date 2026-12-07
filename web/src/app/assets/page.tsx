"use client";

import { useList, useTranslate } from "@refinedev/core";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { StatusBadge } from "@/components/ui/status-badge";
import { formatDate } from "@/lib/format";
import { toneFromDaysLeft } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import type { AssetItem, BranchOut } from "@/types";

const PAGE_SIZE = 20;

const KINDS = ["balady", "civil_defense", "commercial_register", "signboard", "other"] as const;

/** Server-side expiry filters. `all` and the windows map to `expires_within`/`expired`. */
const EXPIRY_OPTIONS = [
  { value: "all", key: "assets.anyExpiry" },
  { value: "expired", key: "assets.expiredOnly" },
  { value: "90", key: "assets.withinDays", days: 90 },
  { value: "30", key: "assets.withinDays", days: 30 },
  { value: "7", key: "assets.withinDays", days: 7 },
] as const;

export default function AssetsPage() {
  const t = useTranslate();
  const [page, setPage] = useState(1);
  const [branch, setBranch] = useState("all");
  const [kind, setKind] = useState("all");
  const [expiry, setExpiry] = useState<string>("all");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    const handle = window.setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 350);
    return () => window.clearTimeout(handle);
  }, [searchInput]);

  const filters = useMemo(() => {
    const items: { field: string; operator: "eq"; value: unknown }[] = [];
    if (branch !== "all") items.push({ field: "branch_code", operator: "eq", value: branch });
    if (kind !== "all") items.push({ field: "kind", operator: "eq", value: kind });
    if (search !== "") items.push({ field: "q", operator: "eq", value: search });
    if (expiry === "expired") items.push({ field: "expired", operator: "eq", value: true });
    if (expiry !== "all" && expiry !== "expired") {
      items.push({ field: "expires_within", operator: "eq", value: Number(expiry) });
    }
    return items;
  }, [branch, kind, search, expiry]);

  const { result, query } = useList<AssetItem>({
    resource: "assets",
    filters,
    pagination: { currentPage: page, pageSize: PAGE_SIZE },
  });
  const branches = useList<BranchOut>({ resource: "branches", pagination: { mode: "off" } });

  const total = result.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const rows = result.data;

  return (
    <section>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{t("assets.title")}</h1>
          <p className="mt-1 text-sm text-muted">{t("assets.subtitle")}</p>
        </div>
        {query.isSuccess && (
          <span className="text-sm font-medium text-muted">{t("assets.total", { count: total })}</span>
        )}
      </header>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="relative">
          <span className="sr-only">{t("assets.searchPlaceholder")}</span>
          <Search className="pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
          <input
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder={t("assets.searchPlaceholder")}
            className="w-56 rounded-lg border border-line bg-surface py-2 pe-3 ps-9 text-sm outline-none focus:border-brand"
          />
        </label>

        <label className="flex items-center gap-2 text-sm text-muted">
          <span className="sr-only">{t("assets.branch")}</span>
          <select
            value={branch}
            onChange={(e) => {
              setBranch(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
          >
            <option value="all">{t("assets.allBranches")}</option>
            {branches.result.data.map((b) => (
              <option key={b.code} value={b.code}>
                {b.name} ({b.code})
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2 text-sm text-muted">
          <span className="sr-only">{t("assets.kind")}</span>
          <select
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
          >
            <option value="all">{t("assets.allKinds")}</option>
            {KINDS.map((value) => (
              <option key={value} value={value}>
                {t(`assetKinds.${value}`, value)}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2 text-sm text-muted">
          <span className="sr-only">{t("assets.expiryFilter")}</span>
          <select
            value={expiry}
            onChange={(e) => {
              setExpiry(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
          >
            {EXPIRY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {t(option.key, "days" in option ? { days: option.days } : undefined)}
              </option>
            ))}
          </select>
        </label>
      </div>

      {query.isLoading && <p className="text-muted">{t("app.loading")}</p>}
      {query.isError && (
        <p role="alert" className="text-danger-ink">
          {query.error?.message ?? t("app.error")}
        </p>
      )}

      {query.isSuccess && rows.length === 0 && (
        <p className="rounded-xl border border-dashed border-line bg-surface p-8 text-center text-muted">{t("assets.none")}</p>
      )}

      {query.isSuccess && rows.length > 0 && (
        <>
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
                      <td className="whitespace-nowrap px-4 py-3">{t(`assetKinds.${a.kind}`, a.kind)}</td>
                      <td className="whitespace-nowrap px-4 py-3">
                        {a.branch_name} <span className="text-xs text-muted">({a.branch_code})</span>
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

          <nav className="mt-4 flex items-center justify-between gap-3 text-sm">
            <span className="text-muted">{t("assets.pageOf", { page, pages })}</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPage((current) => Math.max(1, current - 1))}
                disabled={page <= 1}
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 font-medium text-ink hover:bg-canvas disabled:opacity-50"
              >
                <ChevronRight className="size-4" aria-hidden />
                {t("assets.prev")}
              </button>
              <button
                type="button"
                onClick={() => setPage((current) => Math.min(pages, current + 1))}
                disabled={page >= pages}
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 font-medium text-ink hover:bg-canvas disabled:opacity-50"
              >
                {t("assets.next")}
                <ChevronLeft className="size-4" aria-hidden />
              </button>
            </div>
          </nav>
        </>
      )}
    </section>
  );
}
