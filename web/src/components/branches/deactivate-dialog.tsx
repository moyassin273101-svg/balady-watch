"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2, PowerOff } from "lucide-react";
import { useState } from "react";

import { BTN_DANGER, BTN_SECONDARY, Notice } from "@/components/ui/form-bits";
import { deactivateBranch } from "@/lib/branch-forms";
import type { BranchDetail } from "@/types";

import { Modal } from "./modal";

/** «تعطيل الفرع»: asks first and says what it means; the branch is closed, never deleted. */
export function DeactivateDialog({ branch, onDone, onClose }: { branch: BranchDetail; onDone: (branch: BranchDetail) => void; onClose: () => void }) {
  const t = useTranslate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const confirm = async (): Promise<void> => {
    setPending(true);
    setError(null);
    try {
      onDone(await deactivateBranch(branch.id));
    } catch (cause) {
      // The server's message as it is, e.g. a running case (409) or no permission (403).
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setPending(false);
    }
  };
  return (
    <Modal titleId="deactivate-title" pending={pending} onClose={onClose}>
      <h2 id="deactivate-title" className="text-lg font-bold">{t("branches.deactivate.title")}</h2>
      <p className="mt-1 text-sm font-medium">{branch.name} <span className="font-mono text-xs text-muted" dir="ltr">({branch.code})</span></p>
      <ul className="mt-3 list-disc space-y-1 ps-5 text-sm text-muted">
        <li>{t("branches.deactivate.noNew")}</li>
        <li>{t("branches.deactivate.kept")}</li>
        <li>{t("branches.deactivate.runningCases")}</li>
      </ul>
      {error && <div className="mt-3"><Notice tone="danger">{error}</Notice></div>}
      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onClose} disabled={pending} className={BTN_SECONDARY}>{t("branches.form.cancel")}</button>
        <button type="button" onClick={() => void confirm()} disabled={pending} className={BTN_DANGER}>
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <PowerOff className="size-4" aria-hidden />}
          {t("branches.deactivate.confirm")}
        </button>
      </div>
    </Modal>
  );
}
