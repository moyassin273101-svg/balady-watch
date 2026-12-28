"use client";

import { useTranslate } from "@refinedev/core";
import { Check, Loader2, Paperclip, X } from "lucide-react";
import { useState } from "react";

import { useTaskSubmit } from "@/hooks/use-task-submit";
import { isClosureDecision } from "@/lib/closure-decision";
import { riyadhToday } from "@/lib/datetime";
import { EVIDENCE_ACCEPT, MAX_EVIDENCE_BYTES, takePickedFile, validateEvidence, type EvidenceError } from "@/lib/evidence";
import { blockReason, evidenceMode, MAX_NOTE_LENGTH, noteIssue, taskActionKind, type TaskActionKind } from "@/lib/human-tasks";
import { firstNewExpiryDay, needsNewExpiry, newExpiryIssue } from "@/lib/task-new-expiry";
import { useAuth } from "@/providers/auth-provider";
import type { TaskOut } from "@/types";

import { NewExpiryField } from "./new-expiry-field";

type FormTask = Pick<TaskOut, "state" | "step_type" | "check_result" | "requires_evidence" | "outcomes" | "stage_no"> & {
  id: number;
};

const NOTE_LABEL: Record<TaskActionKind, string> = {
  complete: "tasks.noteOptional",
  handoff: "tasks.handoffReason",
  decide: "tasks.decideNote",
};

/**
 * A person's action on a task: "تم التنفيذ" (with evidence when the step requires it),
 * closing an agent hand-off (reason mandatory; a handed-off license download also asks
 * for the license's new expiry date), or approve / reject (reason to reject).
 * Renders nothing when the task waits for nobody. The evidence picker is offered only to a
 * user who may upload (`documents:create`); otherwise a note says who must attach it.
 * The API re-checks every rule.
 */
export function TaskActionForm({ task, caseId, onDone }: { task: FormTask; caseId: number; onDone: () => void }) {
  const t = useTranslate();
  const { user } = useAuth();
  const kind = taskActionKind(task);
  const [note, setNote] = useState("");
  const [evidence, setEvidence] = useState<File | null>(null);
  const [expiry, setExpiry] = useState("");
  const { pending, error, submit } = useTaskSubmit(onDone);
  // The closure decision has its own action (ClosureDecisionAction); «تم» is refused there (409).
  if (!kind || isClosureDecision(task)) return null;

  const mode = evidenceMode(kind, task.requires_evidence, user?.permissions);
  const input = { kind, requiresEvidence: mode !== "none", hasEvidence: evidence !== null, note, canUpload: mode !== "no_permission" };
  const today = riyadhToday(new Date());
  const expiryIssue = needsNewExpiry(task) ? newExpiryIssue(expiry, today) : null;
  const newExpiry = needsNewExpiry(task) ? expiry : null;
  const send = (decision?: "approve" | "reject"): void =>
    void submit({ kind, taskId: task.id, caseId, note, evidence, decision, newExpiry });
  const noteHint = noteIssue(input, kind === "decide" ? "reject" : undefined);
  const blocked = blockReason(input) ?? expiryIssue;

  return (
    <div className="mt-3 space-y-2 border-t border-line pt-3">
      {kind === "handoff" && <HandoffNotice reason={task.check_result?.reason} />}
      <label className="block text-sm">
        <span className="mb-1 block font-medium">{t(NOTE_LABEL[kind])}</span>
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={MAX_NOTE_LENGTH}
          rows={2}
          required={kind === "handoff"}
          className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm"
        />
        {noteHint && <span className="mt-1 block text-xs text-muted">{t(noteHint)}</span>}
      </label>
      {needsNewExpiry(task) && (
        <NewExpiryField value={expiry} min={firstNewExpiryDay(today)} issue={expiryIssue} onChange={setExpiry} />
      )}
      {mode === "no_permission" && (
        <p role="note" className="rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning-ink">
          {t("tasks.evidenceNeedsUploader")}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-end gap-3">
        {mode === "pick" && <EvidencePicker file={evidence} onPick={setEvidence} />}
        {kind === "decide" ? (
          <DecideButtons pending={pending} input={input} onDecide={send} />
        ) : (
          <SubmitButton pending={pending} blocked={blocked} hint={blocked !== null && blocked !== noteHint && blocked !== expiryIssue} label={t(kind === "handoff" ? "tasks.closeHandoff" : "tasks.markDone")} onClick={() => send()} />
        )}
      </div>
      {error && (
        <p role="alert" className="text-end text-sm text-danger-ink">
          {error}
        </p>
      )}
    </div>
  );
}

function HandoffNotice({ reason }: { reason: unknown }) {
  const t = useTranslate();
  return (
    <p className="rounded-lg bg-escalated-soft px-3 py-2 text-sm text-escalated-ink">
      <span className="font-semibold">{t("tasks.handoffTitle")}</span>
      {typeof reason === "string" && reason !== "" && <>: {reason}</>}
    </p>
  );
}

function EvidencePicker({ file, onPick }: { file: File | null; onPick: (file: File | null) => void }) {
  const t = useTranslate();
  const [error, setError] = useState<EvidenceError | null>(null);
  const pick = (picked: File | null): void => {
    const problem = picked ? validateEvidence(picked) : null;
    setError(problem);
    onPick(problem ? null : picked);
  };
  return (
    <>
      {error && (
        <span role="alert" className="text-sm text-danger-ink">
          {error === "type" ? t("tasks.evidenceType") : t("tasks.evidenceSize", { mb: MAX_EVIDENCE_BYTES / (1024 * 1024) })}
        </span>
      )}
      <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-line px-3 py-1.5 text-sm text-muted hover:bg-canvas">
        <Paperclip className="size-4" aria-hidden />
        <span className="max-w-48 truncate">{file?.name ?? t("tasks.attachEvidence")}</span>
        <input type="file" accept={EVIDENCE_ACCEPT} className="sr-only" onChange={(e) => pick(takePickedFile(e.target))} />
      </label>
    </>
  );
}

const BUTTON = "inline-flex items-center gap-2 rounded-[10px] px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-60";

interface SubmitButtonProps {
  pending: boolean;
  blocked: string | null;
  /** Show the reason beside the button (the note's own reason is under the note). */
  hint: boolean;
  label: string;
  onClick: () => void;
}

function SubmitButton({ pending, blocked, hint, label, onClick }: SubmitButtonProps) {
  const t = useTranslate();
  return (
    <>
      <button type="button" onClick={onClick} disabled={pending || blocked !== null} title={blocked ? t(blocked) : undefined} className={`${BUTTON} bg-brand text-white hover:bg-brand-dark`}>
        {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Check className="size-4" aria-hidden />}
        {label}
      </button>
      {blocked && hint && <p className="w-full text-end text-xs text-muted">{t(blocked)}</p>}
    </>
  );
}

interface DecideButtonsProps {
  pending: boolean;
  input: Parameters<typeof blockReason>[0];
  onDecide: (decision: "approve" | "reject") => void;
}

function DecideButtons({ pending, input, onDecide }: DecideButtonsProps) {
  const t = useTranslate();
  const approveBlocked = blockReason(input, "approve") !== null;
  const rejectBlocked = blockReason(input, "reject") !== null;
  return (
    <>
      <button type="button" onClick={() => onDecide("reject")} disabled={pending || rejectBlocked} className={`${BUTTON} border border-danger text-danger-ink hover:bg-danger-soft`}>
        <X className="size-4" aria-hidden />
        {t("tasks.reject")}
      </button>
      <button type="button" onClick={() => onDecide("approve")} disabled={pending || approveBlocked} className={`${BUTTON} bg-ok text-white hover:bg-ok-ink`}>
        {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Check className="size-4" aria-hidden />}
        {t("tasks.approve")}
      </button>
    </>
  );
}
