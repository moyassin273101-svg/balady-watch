"use client";

import { useTranslate } from "@refinedev/core";
import { ArrowLeftRight, Ban, Loader2 } from "lucide-react";
import { useEffect, useRef } from "react";

import { BTN_DANGER, BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui/form-bits";
import type { CaseAction } from "@/lib/license-intake";

interface CaseDecisionDialogProps {
  /** The API's own sentence when it answered 409; empty when the screen asked first. */
  detail: string;
  pending: boolean;
  onChoose: (action: CaseAction) => void;
  onClose: () => void;
}

/**
 * «نقل الحالة أو إلغاؤها»: the license being replaced has a running renewal case and the new
 * expiry date is not later, so the API needs `case_action`. Nothing is saved until a choice.
 */
export function CaseDecisionDialog({ detail, pending, onChoose, onClose }: CaseDecisionDialogProps) {
  const t = useTranslate();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), pending || onClose())}
      aria-labelledby="case-decision-title"
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      <h2 id="case-decision-title" className="text-lg font-bold">
        {t("intake.caseDecision.title")}
      </h2>
      <p className="mt-2 text-sm">{detail || t("intake.caseDecision.body")}</p>
      <ul className="mt-3 space-y-1 text-sm text-muted">
        <li>{t("intake.caseDecision.transferHint")}</li>
        <li>{t("intake.caseDecision.cancelHint")}</li>
      </ul>
      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onClose} disabled={pending} className={BTN_SECONDARY}>
          {t("intake.caseDecision.back")}
        </button>
        <button type="button" onClick={() => onChoose("cancel")} disabled={pending} className={BTN_DANGER}>
          <Ban className="size-4" aria-hidden />
          {t("intake.caseDecision.cancel")}
        </button>
        <button type="button" onClick={() => onChoose("transfer")} disabled={pending} className={BTN_PRIMARY}>
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <ArrowLeftRight className="size-4" aria-hidden />}
          {t("intake.caseDecision.transfer")}
        </button>
      </div>
    </dialog>
  );
}
