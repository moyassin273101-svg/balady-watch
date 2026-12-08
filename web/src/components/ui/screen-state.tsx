"use client";

import { useTranslate } from "@refinedev/core";
import { AlertTriangle, Inbox, Loader2, RotateCw } from "lucide-react";

/** The three states every screen shows the same way: loading, empty and error. */

export function LoadingState({ label }: { label?: string }) {
  const t = useTranslate();
  return (
    <p role="status" className="flex items-center gap-2 py-6 text-muted">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label ?? t("app.loading")}
    </p>
  );
}

/** A helpful message instead of an empty table; `hint` says what to do next. */
export function EmptyState({ message, hint }: { message: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-dashed border-line bg-surface p-8 text-center">
      <Inbox className="mx-auto size-8 text-muted" aria-hidden />
      <p className="mt-3 font-medium text-ink">{message}</p>
      {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
    </div>
  );
}

/** The API's Arabic message (or a generic one) with a retry button when `onRetry` is given. */
export function ErrorState({ error, onRetry }: { error?: { message?: string } | null; onRetry?: () => void }) {
  const t = useTranslate();
  return (
    <div role="alert" className="rounded-xl border border-danger-soft bg-danger-soft/40 p-6 text-center">
      <AlertTriangle className="mx-auto size-8 text-danger" aria-hidden />
      <p className="mt-3 font-medium text-danger-ink">{t("app.errorTitle")}</p>
      <p className="mt-1 text-sm text-danger-ink">{error?.message || t("app.error")}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-canvas"
        >
          <RotateCw className="size-4" aria-hidden />
          {t("app.retry")}
        </button>
      )}
    </div>
  );
}
