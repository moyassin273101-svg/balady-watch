"use client";

import { useTranslate } from "@refinedev/core";
import { useMemo, useState } from "react";

import { BranchFilterBar } from "@/components/branches/branch-filters";
import { BranchTable } from "@/components/branches/branch-table";
import { Notice } from "@/components/ui/form-bits";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import { branchChoices, matchesBranch, NO_BRANCH_FILTERS, type BranchFilters } from "@/lib/branch-profile";
import { loadBranches } from "@/lib/branches-source";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";

/** «الفروع»: the branches in the user's scope, with search and filters. */
export function BranchesPage() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const allowed = can(user?.permissions, "branches", "read") && can(user?.permissions, "assets", "read");
  const list = useLoad(() => (allowed ? loadBranches() : Promise.resolve(null)), String(allowed));
  const [filters, setFilters] = useState<BranchFilters>(NO_BRANCH_FILTERS);
  const rows = useMemo(() => list.data?.rows ?? [], [list.data]);
  const shown = useMemo(() => rows.filter((row) => matchesBranch(row, filters)), [rows, filters]);
  const choices = useMemo(() => branchChoices(rows), [rows]);

  if (status === "loading") return <LoadingState />;
  if (!allowed) return <NoPermissionState />;
  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-bold">{t("branches.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("branches.intro")}</p>
      </header>
      {list.loading && <LoadingState />}
      {list.error && <ErrorState error={list.error} onRetry={list.reload} />}
      {list.data && rows.length === 0 && <EmptyState message={t("branches.empty")} />}
      {list.data && rows.length > 0 && (
        <>
          {list.data.partial && <Notice tone="warning">{t("branches.partial")}</Notice>}
          <BranchFilterBar filters={filters} onChange={setFilters} cities={choices.cities} regions={choices.regions} />
          <p className="text-sm text-muted" role="status">{t("branches.count", { shown: shown.length, total: rows.length })}</p>
          {shown.length > 0 ? <BranchTable rows={shown} /> : <EmptyState message={t("branches.noMatch")} />}
        </>
      )}
    </section>
  );
}
