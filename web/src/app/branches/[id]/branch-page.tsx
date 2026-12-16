"use client";

import { useTranslate } from "@refinedev/core";
import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { BranchActions } from "@/components/branches/branch-actions";
import { BranchDetails } from "@/components/branches/branch-details";
import { BranchLicenses } from "@/components/branches/branch-licenses";
import { BranchStatusBadge } from "@/components/branches/branch-status-badge";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { NotFoundState } from "@/components/ui/not-found-state";
import { ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import { scopeKey, statusOf } from "@/lib/branch-profile";
import { loadBranch } from "@/lib/branches-api";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";

/** One branch: its master-sheet details and its current licenses; edit and deactivate with `branches:manage`. */
export function BranchPage({ id }: { id: number }) {
  const t = useTranslate();
  const { status, user } = useAuth();
  const allowed = can(user?.permissions, "branches", "read") && can(user?.permissions, "assets", "read");
  const detail = useLoad(() => (allowed ? loadBranch(id) : Promise.resolve(null)), `${scopeKey(user)}:${allowed}:${id}`);

  if (status === "loading") return <LoadingState />;
  if (!allowed) return <NoPermissionState />;
  if (detail.loading) return <LoadingState />;
  if (detail.error) return <ErrorState error={detail.error} onRetry={detail.reload} />;
  if (!detail.data) {
    return <NotFoundState title={t("branches.notFound")} body={t("branches.notFoundBody")} href="/branches" linkLabel={t("branches.back")} />;
  }
  const { branch, licenses, kinds, partial } = detail.data;
  return (
    <section className="space-y-4">
      <Link href="/branches" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowRight className="size-4" aria-hidden />
        {t("branches.back")}
      </Link>
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold">{branch.name}</h1>
        <span className="font-mono text-sm text-muted" dir="ltr">{branch.code}</span>
        <BranchStatusBadge status={statusOf(branch)} />
        <BranchActions branch={branch} onChanged={detail.reload} />
      </header>
      <BranchDetails branch={branch} />
      <BranchLicenses licenses={licenses} kinds={kinds} partial={partial} />
    </section>
  );
}
