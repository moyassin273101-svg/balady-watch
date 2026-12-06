"use client";

import { useOne, useTranslate } from "@refinedev/core";
import { ArrowRight } from "lucide-react";
import Link from "next/link";

import type { CaseOut } from "@/types";
import { CaseDetail } from "./case-detail";

export function CaseDetailClient({ id }: { id: number }) {
  const t = useTranslate();
  const { result, query } = useOne<CaseOut>({ resource: "cases", id });

  return (
    <section>
      <Link href="/cases" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowRight className="size-4" aria-hidden />
        {t("caseDetail.back")}
      </Link>

      {query.isLoading && <p className="mt-4 text-muted">{t("app.loading")}</p>}
      {!query.isLoading && (query.isError || !result) && (
        <p className="mt-4 rounded-xl border border-dashed border-line bg-surface p-8 text-center text-muted">
          {t("caseDetail.notFound")}
        </p>
      )}
      {!query.isLoading && !query.isError && result && <CaseDetail key={result.id} c={result} />}
    </section>
  );
}
