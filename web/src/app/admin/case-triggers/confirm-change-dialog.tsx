"use client";

import { useTranslate } from "@refinedev/core";
import { Check, Loader2 } from "lucide-react";
import { useEffect, useRef } from "react";

import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui/form-bits";
import type { ChangeLine } from "@/lib/case-triggers";

interface ConfirmChangeDialogProps {
  /** Which link is changing: license kind and situation. */
  subject: string;
  lines: ChangeLine[];
  pending: boolean;
  onConfirm: () => void;
  onClose: () => void;
}

/** «تأكيد التغيير»: every changed field with its value before and after. Nothing is saved until confirmed. */
export function ConfirmChangeDialog({ subject, lines, pending, onConfirm, onClose }: ConfirmChangeDialogProps) {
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
      aria-labelledby="trigger-confirm-title"
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      <h2 id="trigger-confirm-title" className="text-lg font-bold">
        {t("caseTriggers.confirm.title")}
      </h2>
      <p className="mt-1 text-sm font-medium">{subject}</p>
      <p className="mt-2 text-sm text-muted">{t("caseTriggers.confirm.body")}</p>
      <table className="mt-4 w-full text-sm">
        <thead className="text-xs text-muted">
          <tr>
            {(["field", "before", "after"] as const).map((head) => (
              <th key={head} scope="col" className="px-2 py-1 text-start font-medium">
                {t(`caseTriggers.confirm.${head}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => (
            <tr key={line.field} className="border-t border-line">
              <th scope="row" className="px-2 py-2 text-start font-medium">
                {t(`caseTriggers.fields.${line.field}`)}
              </th>
              <td className="px-2 py-2 text-muted">{line.before}</td>
              <td className="px-2 py-2 font-semibold">{line.after}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onClose} disabled={pending} className={BTN_SECONDARY}>
          {t("caseTriggers.confirm.back")}
        </button>
        <button type="button" onClick={onConfirm} disabled={pending} className={BTN_PRIMARY}>
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Check className="size-4" aria-hidden />}
          {t("caseTriggers.confirm.confirm")}
        </button>
      </div>
    </dialog>
  );
}
