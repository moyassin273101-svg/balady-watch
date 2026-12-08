"use client";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useList, useTranslate } from "@refinedev/core";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDate } from "@/lib/format";
import { toneFromDaysLeft } from "@/lib/status";
import { daysLeftText } from "@/lib/time-text";
import { PAGE_SIZE, KINDS, EXPIRY_OPTIONS, buildFilters } from "./filters";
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

  const filters = buildFilters(branch, kind, search, expiry);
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
      <AssetHeader total={total} />
      <AssetFilters
        branch={branch}
        setBranch={setBranch}
        kind={kind}
        setKind={setKind}
        expiry={expiry}
        setExpiry={setExpiry}
        searchInput={searchInput}
        setSearchInput={setSearchInput}
        branches={branches.result.data}
        setPage={setPage}
      />
      {query.isLoading && <AssetLoading />}
      {query.isError && <AssetError query={query} />}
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
function AssetHeader({ total }: { total: number }) {
  const t = useTranslate();
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">{t("assets.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("assets.subtitle")}</p>
      </div>
      <span className="text-sm font-medium text-muted">{t("assets.total", { count: total })}</span>
    </header>
  );
}
function AssetFilters({
  branch,
  setBranch,
  kind,
  setKind,
  expiry,
  setExpiry,
  searchInput,
  setSearchInput,
  branches,
  setPage,
}: {
  branch: string;
  setBranch: (v: string) => void;
  kind: string;
  setKind: (v: string) => void;
  expiry: string;
  setExpiry: (v: string) => void;
  searchInput: string;
  setSearchInput: (v: string) => void;
  branches: BranchOut[];
  setPage: (p: number) => void;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3">
      <AssetSearch value={searchInput} onChange={setSearchInput} />
      <AssetBranchSelect
        value={branch}
        onChange={(v) => {
          setBranch(v);
          setPage(1);
        }}
        branches={branches}
      />
      <AssetKindSelect
        value={kind}
        onChange={(v) => {
          setKind(v);
          setPage(1);
        }}
      />
      <AssetExpirySelect
        value={expiry}
        onChange={(v) => {
          setExpiry(v);
          setPage(1);
        }}
      />
    </div>
  );
}
function AssetSearch({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useTranslate();
  return (
    <label className="relative">
      <span className="sr-only">{t("assets.searchPlaceholder")}</span>
      <Search className="pointer-events-none absolute top-1/2 start-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={t("assets.searchPlaceholder")}
        className="w-56 rounded-lg border border-line bg-surface py-2 pe-3 ps-9 text-sm outline-none focus:border-brand"
      />
    </label>
  );
}
function AssetBranchSelect({
  value,
  onChange,
  branches,
}: {
  value: string;
  onChange: (v: string) => void;
  branches: BranchOut[];
}) {
  const t = useTranslate();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="sr-only">{t("assets.branch")}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="all">{t("assets.allBranches")}</option>
        {branches.map((b) => (
          <option key={b.code} value={b.code}>
            {b.name} ({b.code})
          </option>
        ))}
      </select>
    </label>
  );
}
function AssetKindSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useTranslate();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="sr-only">{t("assets.kind")}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        <option value="all">{t("assets.allKinds")}</option>
        {KINDS.map((value) => (
          <option key={value} value={value}>{t(`assetKinds.${value}`, value)}</option>
        ))}
      </select>
    </label>
  );
}
function AssetExpirySelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useTranslate();
  return (
    <label className="flex items-center gap-2 text-sm text-muted">
      <span className="sr-only">{t("assets.expiryFilter")}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand"
      >
        {EXPIRY_OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {t(option.key, "days" in option ? { days: option.days } : undefined)}
          </option>
        ))}
      </select>
    </label>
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
function AssetError({ query }: { query: { error: unknown } }) {
  const t = useTranslate();
  return (
    <p role="alert" className="text-danger-ink">
      {((query.error as { message?: string })?.message) ?? t("app.error")}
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
