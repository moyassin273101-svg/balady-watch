"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2 } from "lucide-react";
import { useEffect, useRef } from "react";

import { BTN_DANGER, BTN_PRIMARY, BTN_SECONDARY, Notice } from "@/components/ui/form-bits";
import type { RobotClientOut } from "@/types";

import { DaysField } from "./client-fields";

interface ConfirmClientDialogProps {
  kind: "rotate" | "revoke";
  client: RobotClientOut;
  /** Rotate only: the new token's validity. */
  days: string;
  daysError: string | null;
  onDays: (value: string) => void;
  pending: boolean;
  error: string | null;
  onConfirm: () => void;
  onClose: () => void;
}

/** Rotate or revoke: the old token stops at once; a revoke cannot be undone. */
export function ConfirmClientDialog(props: ConfirmClientDialogProps) {
  const { kind, client, pending } = props;
  const t = useTranslate();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), pending || props.onClose())}
      aria-labelledby="robot-client-confirm-title"
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      <h2 id="robot-client-confirm-title" className="text-lg font-bold">
        {t(`robotClients.confirm.${kind}Title`, { name: client.display_name_ar })}
      </h2>
      <p className="mt-1 font-mono text-xs text-muted" dir="ltr">
        {client.key}
      </p>
      <div className="mt-3">
        <Notice tone={kind === "revoke" ? "danger" : "warning"}>{t(`robotClients.confirm.${kind}Body`)}</Notice>
      </div>
      {kind === "rotate" && (
        <div className="mt-4">
          <DaysField value={props.days} error={props.daysError} disabled={pending} onChange={props.onDays} />
        </div>
      )}
      {props.error && (
        <div className="mt-3">
          <Notice tone="danger">{props.error}</Notice>
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={props.onClose} disabled={pending} className={BTN_SECONDARY}>
          {t("robotClients.confirm.back")}
        </button>
        <button
          type="button"
          onClick={props.onConfirm}
          disabled={pending || (kind === "rotate" && props.daysError !== null)}
          className={kind === "revoke" ? BTN_DANGER : BTN_PRIMARY}
        >
          {pending && <Loader2 className="size-4 animate-spin" aria-hidden />}
          {t(`robotClients.confirm.${kind}Confirm`)}
        </button>
      </div>
    </dialog>
  );
}
