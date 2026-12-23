"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2, MessageSquareReply } from "lucide-react";

import { BTN_PRIMARY, BTN_SECONDARY, Field, INPUT, Notice } from "@/components/ui/form-bits";
import { Modal } from "@/components/ui/modal";
import { MAX_REPLY_TEXT, type ReplyForm, type ReplyIssue } from "@/lib/masar-reply";

import { useMasarReply } from "./use-masar-reply";
import { useTaskDialog } from "./use-task-dialog";

/**
 * «تسجيل الإفادة يدويًا»: the button and its dialog. The caller decides when it is offered
 * (canRecordReply). The dialog belongs to the task it was opened for: if a refresh brings
 * another task, it closes rather than send the fields typed for the first one to the second.
 */
export function MasarReplyAction({ taskId, onDone }: { taskId: number; onDone: () => void }) {
  const t = useTranslate();
  const dialog = useTaskDialog<true>(taskId);
  return (
    <>
      <button type="button" onClick={() => dialog.open(true)} className={`mt-3 ${BTN_PRIMARY}`}>
        <MessageSquareReply className="size-4" aria-hidden />
        {t("masarReply.action")}
      </button>
      {dialog.value && (
        <MasarReplyDialog key={taskId} taskId={taskId} onClose={dialog.close} onDone={() => (dialog.close(), onDone())} />
      )}
    </>
  );
}

function MasarReplyDialog({ taskId, onClose, onDone }: { taskId: number; onClose: () => void; onDone: () => void }) {
  const t = useTranslate();
  const { form, edit, issues, pending, error, repeated, submit } = useMasarReply(taskId, onDone);
  return (
    // After already_recorded every way out refreshes the case, Escape included.
    <Modal labelledBy="masar-reply-title" pending={pending} onClose={repeated ? onDone : onClose}>
      <form onSubmit={(event) => void submit(event)} noValidate className="space-y-4">
        <div>
          <h2 id="masar-reply-title" className="text-lg font-bold">{t("masarReply.title")}</h2>
          <p className="mt-1 text-sm text-muted">{t("masarReply.body")}</p>
        </div>
        <ReplyFields form={form} edit={edit} issues={issues} pending={pending || repeated} />
        {error && <Notice tone="danger">{error}</Notice>}
        {repeated && <Notice tone="info">{t("masarReply.alreadyRecorded")}</Notice>}
        <div className="flex flex-wrap items-center justify-end gap-3">
          <button type="button" onClick={repeated ? onDone : onClose} disabled={pending} className={BTN_SECONDARY}>
            {t(repeated ? "masarReply.close" : "masarReply.cancel")}
          </button>
          {!repeated && (
            <button type="submit" disabled={pending} className={BTN_PRIMARY}>
              {pending && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {t("masarReply.save")}
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}

const WHEN_ERROR = "masar-reply-when-error";

function ReplyFields({ form, edit, issues, pending }: {
  form: ReplyForm;
  edit: (change: Partial<ReplyForm>) => void;
  issues: ReplyIssue;
  pending: boolean;
}) {
  const t = useTranslate();
  // One message for the date and the time: both controls are invalid and point at it.
  const whenState = { "aria-invalid": Boolean(issues.when), "aria-describedby": issues.when ? WHEN_ERROR : undefined };
  return (
    <fieldset disabled={pending} className="space-y-4">
      <fieldset aria-required aria-describedby={issues.closure ? "masar-reply-closure-error" : undefined}>
        <legend className="text-sm font-medium">{t("masarReply.closure")}</legend>
        <div className="mt-2 flex flex-wrap gap-4 text-sm">
          {(["yes", "no"] as const).map((value) => (
            <label key={value} className="flex items-center gap-2">
              <input type="radio" name="masar-closure" required checked={form.closure === value} onChange={() => edit({ closure: value })} />
              {t(`masarReply.closureOptions.${value}`)}
            </label>
          ))}
        </div>
        {issues.closure && <p id="masar-reply-closure-error" role="alert" className="mt-1 text-xs text-danger-ink">{t(issues.closure)}</p>}
      </fieldset>
      <Field label={t("masarReply.text")} hint={t("masarReply.textHint", { max: MAX_REPLY_TEXT })} error={issues.text ? t(issues.text, { max: MAX_REPLY_TEXT }) : null}>
        <textarea value={form.text} onChange={(e) => edit({ text: e.target.value })} rows={3} maxLength={MAX_REPLY_TEXT * 2} aria-invalid={Boolean(issues.text)} className={INPUT} />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t("masarReply.day")} error={issues.when ? t(issues.when) : null} errorId={WHEN_ERROR}>
          <input type="date" required value={form.day} onChange={(e) => edit({ day: e.target.value })} {...whenState} dir="ltr" className={INPUT} />
        </Field>
        <Field label={t("masarReply.time")} hint={t("masarReply.timeHint")}>
          <input type="time" required value={form.time} onChange={(e) => edit({ time: e.target.value })} {...whenState} dir="ltr" className={INPUT} />
        </Field>
      </div>
    </fieldset>
  );
}
