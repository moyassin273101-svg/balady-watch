"use client";

import { useTranslate } from "@refinedev/core";
import { AlertTriangle, Inbox, Loader2, RotateCw } from "lucide-react";

import { NoPermissionState } from "./no-permission-state";

/** The states every screen shows the same way: loading, empty and error (page or panel). */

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

/**
 * A failed request inside a panel of a page that otherwise works: the message and a retry
 * button. Shown instead of the panel's empty text, never together with it.
 */
export function PanelError({ message, onRetry, busy }: { message: string; onRetry: () => void; busy?: boolean }) {
  const t = useTranslate();
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 bg-danger-soft/40 px-4 py-3">
      <p className="flex items-center gap-2 text-sm text-danger-ink">
        <AlertTriangle className="size-4 shrink-0 text-danger" aria-hidden />
        {message}
      </p>
      {/* aria-disabled, not disabled: a retry pressed from the keyboard keeps its focus while it runs. */}
      <button
        type="button"
        onClick={busy ? undefined : onRetry}
        aria-disabled={busy || undefined}
        className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm font-semibold text-ink hover:bg-canvas aria-disabled:opacity-60"
      >
        <RotateCw className={`size-4 ${busy ? "animate-spin" : ""}`} aria-hidden />
        {t("app.retry")}
      </button>
    </div>
  );
}

/**
 * The API's Arabic message (or a generic one) with a retry button when `onRetry` is given.
 * A 403 is not an error to retry: it shows the shared "no permission" page instead.
 */
export function ErrorState({
  error,
  onRetry,
}: {
  error?: { message?: string; status?: number } | null;
  onRetry?: () => void;
}) {
  const t = useTranslate();
  if (error?.status === 403) return <NoPermissionState />;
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
