"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2, MapPin } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, INPUT, Notice } from "@/components/ui/form-bits";
import {
  awaitsMasarBranch,
  branchCandidates,
  checkBranchName,
  confirmErrorMessage,
  confirmMasarBranch,
  MAX_MASAR_BRANCH_NAME,
  scorePercent,
} from "@/lib/masar-branch";
import type { MasarCandidate, TaskOut } from "@/types";

import { useTaskDialog } from "./use-task-dialog";

type BranchTask = Pick<TaskOut, "waiting_for" | "masar_request_open" | "masar_branch_candidates"> & { id: number };

/**
 * «تأكيد اسم الفرع في مسار» on a task the API marks as waiting for the Masar branch name
 * (`waiting_for`), while no Masar request is open (task card and case page). Renders nothing
 * for any other task. On success the task goes
 * back to the Masar robot and `onDone` refreshes the list or the case.
 */
export function MasarBranchAction({ task, onDone }: { task: BranchTask; onDone: () => void }) {
  const t = useTranslate();
  const dialog = useTaskDialog<true>(task.id);
  if (!awaitsMasarBranch(task)) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-escalated-soft px-3 py-2">
      <p className="text-sm text-escalated-ink">{t("masarBranch.waiting")}</p>
      <button type="button" onClick={() => dialog.open(true)} className={BTN_PRIMARY}>
        <MapPin className="size-4" aria-hidden />
        {t("masarBranch.action")}
      </button>
      {dialog.value && (
        <MasarBranchDialog
          key={task.id}
          taskId={task.id}
          candidates={branchCandidates(task)}
          onClose={dialog.close}
          onDone={() => (dialog.close(), onDone())}
        />
      )}
    </div>
  );
}

/** The dialog's state: the typed name, its check, and the request with its refusal. */
function useBranchConfirm(taskId: number, onDone: () => void) {
  const t = useTranslate();
  const [name, setName] = useState("");
  const [touched, setTouched] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const checked = checkBranchName(name);
  const fieldError = touched && "error" in checked ? t(checked.error, { max: MAX_MASAR_BRANCH_NAME }) : null;
  const edit = (value: string): void => (setName(value), setError(null));
  const submit = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    setTouched(true);
    if ("error" in checked) return;
    setPending(true);
    setError(null);
    try {
      await confirmMasarBranch(taskId, checked.name);
    } catch (cause) {
      setError(confirmErrorMessage(cause, t("masarBranch.errors.generic")));
      setPending(false);
      return;
    }
    onDone();
  };
  return { name, edit, touch: () => setTouched(true), pending, error, fieldError, submit };
}

const PICK_ERROR = "masar-branch-pick-error";

/** The robot's candidates as radio options, plus «اسم آخر» that opens the free-text field. */
function CandidateOptions({ candidates, name, other, onPick, disabled, errorId }: {
  candidates: MasarCandidate[];
  name: string;
  other: boolean;
  /** The pick error's id while it shows: the group points at it, and every option is required. */
  errorId?: string;
  onPick: (name: string | null) => void;
  disabled: boolean;
}) {
  const t = useTranslate();
  return (
    <fieldset className="mt-4" disabled={disabled} aria-describedby={errorId}>
      <legend className="text-sm font-medium">{t("masarBranch.candidates")}</legend>
      <div className="mt-2 space-y-2">
        {candidates.map((c) => (
          <label key={c.name} className="flex items-center gap-2 text-sm">
            <input type="radio" name="masar-candidate" required checked={!other && name === c.name} onChange={() => onPick(c.name)} />
            <span>{c.name}</span>
            <span className="text-xs text-muted">{t("masarBranch.score", { value: scorePercent(c.score) })}</span>
          </label>
        ))}
        <label className="flex items-center gap-2 text-sm">
          <input type="radio" name="masar-candidate" required checked={other} onChange={() => onPick(null)} />
          <span>{t("masarBranch.otherName")}</span>
        </label>
      </div>
    </fieldset>
  );
}

function MasarBranchDialog({ taskId, candidates, onClose, onDone }: {
  taskId: number;
  candidates: MasarCandidate[];
  onClose: () => void;
  onDone: () => void;
}) {
  const t = useTranslate();
  const ref = useRef<HTMLDialogElement>(null);
  const { name, edit, touch, pending, error, fieldError, submit } = useBranchConfirm(taskId, onDone);
  // With no candidate the free text is the only way; otherwise it opens with «اسم آخر».
  const [other, setOther] = useState(candidates.length === 0);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), pending || onClose())}
      aria-labelledby="masar-branch-title"
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      <form onSubmit={(event) => void submit(event)} noValidate>
        <h2 id="masar-branch-title" className="text-lg font-bold">{t("masarBranch.title")}</h2>
        <p className="mt-1 text-sm text-muted">{t("masarBranch.body")}</p>
        {candidates.length > 0 && (
          <CandidateOptions
            candidates={candidates}
            name={name}
            other={other}
            disabled={pending}
            errorId={!other && fieldError ? PICK_ERROR : undefined}
            onPick={(picked) => (setOther(picked === null), edit(picked ?? ""))}
          />
        )}
        {other && <BranchNameField name={name} edit={edit} touch={touch} pending={pending} fieldError={fieldError} />}
        {!other && fieldError && <p id={PICK_ERROR} role="alert" className="mt-1 text-xs text-danger-ink">{t("masarBranch.errors.pick")}</p>}
        {error && <div className="mt-3"><Notice tone="danger">{error}</Notice></div>}
        <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
          <button type="button" onClick={onClose} disabled={pending} className={BTN_SECONDARY}>{t("masarBranch.cancel")}</button>
          <button type="submit" disabled={pending || fieldError !== null} className={BTN_PRIMARY}>
            {pending && <Loader2 className="size-4 animate-spin" aria-hidden />}
            {t("masarBranch.confirm")}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function BranchNameField({ name, edit, touch, pending, fieldError }: {
  name: string;
  edit: (value: string) => void;
  touch: () => void;
  pending: boolean;
  fieldError: string | null;
}) {
  const t = useTranslate();
  return (
    <>
      <label htmlFor="masar-branch-name" className="mt-4 block text-sm font-medium">{t("masarBranch.nameLabel")}</label>
      <input
        id="masar-branch-name"
        type="text"
        value={name}
        onChange={(e) => edit(e.target.value)}
        onBlur={touch}
        // A loose cap (UTF-16 units, room for spaces trimmed later); checkBranchName is the rule.
        maxLength={MAX_MASAR_BRANCH_NAME * 2}
        autoComplete="off"
        disabled={pending}
        aria-invalid={fieldError ? true : undefined}
        aria-describedby="masar-branch-hint"
        className={`mt-1 ${INPUT}`}
      />
      <p id="masar-branch-hint" className={`mt-1 text-xs ${fieldError ? "text-danger-ink" : "text-muted"}`}>
        {fieldError ?? t("masarBranch.nameHint", { max: MAX_MASAR_BRANCH_NAME })}
      </p>
    </>
  );
}
