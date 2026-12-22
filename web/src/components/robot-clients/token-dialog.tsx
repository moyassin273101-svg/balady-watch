"use client";

import { useTranslate } from "@refinedev/core";
import { Copy, KeyRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, Notice } from "@/components/ui/form-bits";
import type { IssuedToken } from "@/lib/robot-clients";

/**
 * The token of a create or rotate, shown this once. It comes from the page's in-memory state
 * and is forgotten when the dialog closes (Escape included); it is never logged, stored or
 * put in the URL. A copy failure says so without repeating the token.
 */
export function TokenDialog({ issued, onClose }: { issued: IssuedToken; onClose: () => void }) {
  const t = useTranslate();
  const ref = useRef<HTMLDialogElement>(null);
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  const copyToken = (): void => {
    const clipboard = typeof navigator === "undefined" ? undefined : navigator.clipboard;
    if (!clipboard) return setCopy("failed");
    clipboard.writeText(issued.token).then(
      () => setCopy("copied"),
      () => setCopy("failed"),
    );
  };

  const title = issued.kind === "created" ? "robotClients.token.createdTitle" : "robotClients.token.rotatedTitle";
  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), onClose())}
      aria-labelledby="robot-token-title"
      className="m-auto w-full max-w-xl rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      <h2 id="robot-token-title" className="inline-flex items-center gap-2 text-lg font-bold">
        <KeyRound className="size-5" aria-hidden />
        {t(title, { key: issued.key })}
      </h2>
      <div className="mt-3">
        <Notice tone="warning">{t("robotClients.token.once")}</Notice>
      </div>
      <p className="mt-4 text-xs font-medium text-muted">{t("robotClients.token.label")}</p>
      <output
        dir="ltr"
        translate="no"
        aria-label={t("robotClients.token.label")}
        className="mt-1 block select-all break-all rounded-lg border border-line bg-canvas px-3 py-2 font-mono text-sm"
      >
        {issued.token}
      </output>
      <p aria-live="polite" className="mt-2 min-h-5 text-xs">
        {copy === "copied" && <span className="text-ok-ink">{t("robotClients.token.copied")}</span>}
        {copy === "failed" && <span className="text-danger-ink">{t("robotClients.token.copyFailed")}</span>}
      </p>
      <div className="mt-4 flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={copyToken} className={BTN_SECONDARY}>
          <Copy className="size-4" aria-hidden />
          {t("robotClients.token.copy")}
        </button>
        <button type="button" onClick={onClose} className={BTN_PRIMARY}>
          {t("robotClients.token.close")}
        </button>
      </div>
    </dialog>
  );
}
