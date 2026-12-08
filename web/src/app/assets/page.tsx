"use client";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useList, useTranslate } from "@refinedev/core";
import { PAGE_SIZE, buildFilters } from "./filters";
import { AssetFilters } from "./filter-controls";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDate } from "@/lib/format";
import { toneFromDaysLeft } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import type { AssetItem, BranchOut } from "@/types";

export default function AssetsPage() {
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

  const filters = useMemo(() => buildFilters(branch, kind, search, expiry), [branch, kind, search, expiry]);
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
      <AssetHeader total={total} showTotal={query.isSuccess} />
      <AssetFilters
        filters={{
          branch,
          kind,
          expiry,
          searchInput,
        }}
        actions={{
          setBranch,
          setKind,
          setExpiry,
          setSearchInput,
          setPage,
        }}
        branches={branches.result.data}
      />
      {query.isLoading && <AssetLoading />}
      {query.isError && <AssetError error={query.error} />}
      {query.isSuccess && rows.length === 0 && <AssetEmpty />}
      {query.isSuccess && rows.length > 0 && (
        <>
          <AssetTable rows={rows} />
          <AssetPagination page={page} pages={pages} setPage={setPage} />
        </>
      )}
    </section>
  );
}
function AssetHeader({ total, showTotal }: { total: number; showTotal: boolean }) {
  const t = useTranslate();
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">{t("assets.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("assets.subtitle")}</p>
      </div>
      {showTotal && <span className="text-sm font-medium text-muted">{t("assets.total", { count: total })}</span>}
    </header>
  );
}
function AssetTable({ rows }: { rows: AssetItem[] }) {
  const t = useTranslate();
  return (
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
                <td className="whitespace-nowrap px-4 py-3">
                  {a.issue_date ? formatDate(a.issue_date) : "—"}
                </td>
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
  );
}
function AssetPagination({ page, pages, setPage }: { page: number; pages: number; setPage: (p: number) => void }) {
  const t = useTranslate();
  return (
    <nav className="mt-4 flex items-center justify-between gap-3 text-sm">
      <span className="text-muted">{t("assets.pageOf", { page, pages })}</span>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => setPage(Math.max(1, page - 1))}
          disabled={page <= 1}
          className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 font-medium text-ink hover:bg-canvas disabled:opacity-50"
        >
          <ChevronRight className="size-4" aria-hidden />
          {t("assets.prev")}
        </button>
        <button
          type="button"
          onClick={() => setPage(Math.min(pages, page + 1))}
          disabled={page >= pages}
          className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 font-medium text-ink hover:bg-canvas disabled:opacity-50"
        >
          {t("assets.next")}
          <ChevronLeft className="size-4" aria-hidden />
        </button>
      </div>
    </nav>
  );
}
function AssetLoading() {
  const t = useTranslate();
  return <p className="text-muted">{t("app.loading")}</p>;
}
function AssetError({ error }: { error: { message?: string } | null | undefined }) {
  const t = useTranslate();
  return (
    <p role="alert" className="text-danger-ink">
      {error?.message ?? t("app.error")}
    </p>
  );
}
function AssetEmpty() {
  const t = useTranslate();
  return (
    <p className="rounded-xl border border-dashed border-line bg-surface p-8 text-center text-muted">
      {t("assets.none")}
    </p>
  );
}
