"use client";

import { useOne, useTranslate } from "@refinedev/core";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useCallback } from "react";

import { ErrorState, LoadingState } from "@/components/ui/screen-state";
import { isNotFoundError } from "@/lib/query-retry";
import type { CaseDetail } from "@/types";
import { CaseDetail as CaseDetailView } from "./case-detail";

export function CaseDetailClient({ id }: { id: number }) {
  const t = useTranslate();
  const { result, query } = useOne<CaseDetail>({ resource: "cases", id });
  const refetch = useCallback((): void => void query.refetch(), [query]);
  // 403/404 is final («هذه الحالة غير موجودة», no retry button); other errors keep the API's message.
  const notFound = query.isError ? isNotFoundError(query.error) : !result;

  return (
    <section>
      <Link href="/cases" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowRight className="size-4" aria-hidden />
        {t("caseDetail.back")}
      </Link>

      {query.isLoading && <LoadingState />}
      {!query.isLoading && (query.isError || !result) && (
        <div className="mt-4">
          {notFound ? (
            <ErrorState error={{ message: t("caseDetail.notFound") }} />
          ) : (
            <ErrorState error={query.error ?? { message: t("caseDetail.notFound") }} onRetry={refetch} />
          )}
        </div>
      )}
      {!query.isLoading && !query.isError && result && <CaseDetailView key={result.id} c={result} onChanged={refetch} />}
    </section>
  );
}
