"use client";

import { useTranslate } from "@refinedev/core";
import { AlertTriangle, X } from "lucide-react";

import type { ConsoleError } from "@/lib/robot-console-state";

import { consoleErrorText } from "./console-text";

/** The last problem of this device, until the operator hides it or a newer one replaces it. */
export function ConsoleErrorArea({ error, onDismiss }: { error: ConsoleError | null; onDismiss: () => void }) {
  const t = useTranslate();
  return (
    <div role="alert">
      {error && (
        <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-danger-soft bg-danger-soft/40 p-4">
          <div className="flex items-start gap-2 text-danger-ink">
            <AlertTriangle className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden />
            <div>
              <h2 className="text-sm font-semibold">{t("robotConsole.error.title")}</h2>
              <p className="mt-1 text-sm">{consoleErrorText(error, t)}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onDismiss}
            className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm font-semibold text-ink hover:bg-canvas"
          >
            <X className="size-4" aria-hidden />
            {t("robotConsole.error.dismiss")}
          </button>
        </div>
      )}
    </div>
  );
}
