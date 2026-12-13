"use client";

import { useTranslate } from "@refinedev/core";
import { ChevronDown, Loader2 } from "lucide-react";

interface LoadMoreProps {
  shown: number;
  total: number;
  hasMore: boolean;
  busy: boolean;
  onLoadMore: () => void;
}

/** "N of total" under a list, with the button that loads the next page while rows remain. */
export function LoadMore({ shown, total, hasMore, busy, onLoadMore }: LoadMoreProps) {
  const t = useTranslate();
  if (!hasMore && shown >= total) return null;
  return (
    <div className="mt-4 flex flex-wrap items-center justify-center gap-3 text-sm">
      <span className="text-muted" role="status">{t("app.showingOf", { shown, count: total })}</span>
      {hasMore && (
        <button
          type="button"
          onClick={onLoadMore}
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-4 py-2 font-semibold text-ink hover:bg-canvas disabled:opacity-60"
        >
          {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <ChevronDown className="size-4" aria-hidden />}
          {t("app.loadMore")}
        </button>
      )}
    </div>
  );
}
