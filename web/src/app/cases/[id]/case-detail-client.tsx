"use client";

import { useOne, useTranslate } from "@refinedev/core";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useCallback } from "react";

import type { CaseDetail } from "@/types";
import { CaseDetail as CaseDetailView } from "./case-detail";

export function CaseDetailClient({ id }: { id: number }) {
  const t = useTranslate();
  const { result, query } = useOne<CaseDetail>({ resource: "cases", id });
  const refetch = useCallback((): void => void query.refetch(), [query]);

  return (
    <section>
      <Link href="/cases" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowRight className="size-4" aria-hidden />
        {t("caseDetail.back")}
      </Link>

      {query.isLoading && <p className="mt-4 text-muted">{t("app.loading")}</p>}
      {!query.isLoading && (query.isError || !result) && (
        <p role="alert" className="mt-4 rounded-xl border border-dashed border-line bg-surface p-8 text-center text-muted">
          {query.error?.message ?? t("caseDetail.notFound")}
        </p>
      )}
      {!query.isLoading && !query.isError && result && <CaseDetailView key={result.id} c={result} onChanged={refetch} />}
    </section>
  );
}
