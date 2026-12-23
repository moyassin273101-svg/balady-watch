"use client";

import { useTranslate } from "@refinedev/core";
import { ArrowLeftRight, Ban, Loader2 } from "lucide-react";

import { BTN_DANGER, BTN_PRIMARY, BTN_SECONDARY, Field, INPUT, Notice } from "@/components/ui/form-bits";
import { Modal } from "@/components/ui/modal";
import { awaitsClosureDecision, MAX_CANCEL_REASON } from "@/lib/closure-decision";
import type { TaskOut } from "@/types";

import { useClosureDecision, type Decision } from "./use-closure-decision";
import { useTaskDialog } from "./use-task-dialog";

type DecisionTask = Pick<TaskOut, "step_type" | "outcomes" | "state"> & { id: number };

/**
 * The closure decision (renewal v4): «نقل الترخيص» to another branch, or «إلغاء الترخيص» with
 * a reason. Renders nothing for any other task. The case closes on success.
 */
export function ClosureDecisionAction({ task, branchCode, onDone }: { task: DecisionTask; branchCode: string; onDone: () => void }) {
  const t = useTranslate();
  const dialog = useTaskDialog<Decision>(task.id);
  const open = dialog.value;
  if (!awaitsClosureDecision(task)) return null;
  return (
    <div className="mt-3 rounded-lg bg-escalated-soft px-3 py-2">
      <p className="text-sm text-escalated-ink">{t("closureDecision.waiting")}</p>
      <div className="mt-2 flex flex-wrap gap-3">
        <button type="button" onClick={() => dialog.open("transfer")} className={BTN_PRIMARY}>
          <ArrowLeftRight className="size-4" aria-hidden />
          {t("closureDecision.transfer")}
        </button>
        <button type="button" onClick={() => dialog.open("cancel")} className={BTN_DANGER}>
          <Ban className="size-4" aria-hidden />
          {t("closureDecision.cancel")}
        </button>
      </div>
      {open && (
        <DecisionDialog
          key={`${task.id}:${open}`}
          taskId={task.id}
          decision={open}
          branchCode={branchCode}
          onClose={dialog.close}
          onDone={() => (dialog.close(), onDone())}
        />
      )}
    </div>
  );
}

function DecisionDialog({ taskId, decision, branchCode, onClose, onDone }: {
  taskId: number;
  decision: Decision;
  branchCode: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const t = useTranslate();
  const state = useClosureDecision(taskId, decision, branchCode, onDone);
  const cancel = decision === "cancel";
  return (
    <Modal labelledBy="closure-title" pending={state.pending} onClose={onClose}>
      <form onSubmit={(event) => void state.submit(event)} noValidate className="space-y-4">
        <h2 id="closure-title" className="text-lg font-bold">{t(`closureDecision.${decision}Title`)}</h2>
        {cancel ? <CancelFields state={state} /> : <TransferFields state={state} />}
        {state.error && <Notice tone="danger">{state.error}</Notice>}
        <div className="flex flex-wrap items-center justify-end gap-3">
          <button type="button" onClick={onClose} disabled={state.pending} className={BTN_SECONDARY}>{t("closureDecision.back")}</button>
          <button type="submit" disabled={state.pending} className={cancel ? BTN_DANGER : BTN_PRIMARY}>
            {state.pending && <Loader2 className="size-4 animate-spin" aria-hidden />}
            {t(cancel ? "closureDecision.confirmCancel" : state.confirming ? "closureDecision.confirmTransfer" : "closureDecision.next")}
          </button>
        </div>
      </form>
    </Modal>
  );
}

type DecisionState = ReturnType<typeof useClosureDecision>;

function TransferFields({ state }: { state: DecisionState }) {
  const t = useTranslate();
  if (state.loading) return <p className="text-sm text-muted">{t("closureDecision.loadingBranches")}</p>;
  if (state.loadFailed) return <Notice tone="danger">{t("closureDecision.branchesFailed")}</Notice>;
  if (state.targets.length === 0) return <Notice tone="warning">{t("closureDecision.noTargets")}</Notice>;
  return (
    <>
      <p className="text-sm text-muted">{t("closureDecision.transferBody")}</p>
      <Field label={t("closureDecision.target")} error={state.issue ? t(state.issue) : null}>
        <select
          value={state.target?.id ?? ""}
          onChange={(e) => state.edit({ targetId: e.target.value === "" ? null : Number(e.target.value) })}
          disabled={state.pending}
          aria-required
          aria-invalid={Boolean(state.issue)}
          className={INPUT}
        >
          <option value="">{t("closureDecision.pickTarget")}</option>
          {state.targets.map((b) => <option key={b.id} value={b.id}>{b.name} ({b.code})</option>)}
        </select>
      </Field>
      {state.confirming && state.target && (
        <Notice tone="warning">{t("closureDecision.transferConfirm", { branch: `${state.target.name} (${state.target.code})` })}</Notice>
      )}
    </>
  );
}

function CancelFields({ state }: { state: DecisionState }) {
  const t = useTranslate();
  return (
    <>
      <Notice tone="danger">{t("closureDecision.cancelWarning")}</Notice>
      <Field label={t("closureDecision.reason")} hint={t("closureDecision.reasonHint", { max: MAX_CANCEL_REASON })} error={state.issue ? t(state.issue, { max: MAX_CANCEL_REASON }) : null}>
        <textarea
          value={state.reason}
          onChange={(e) => state.edit({ reason: e.target.value })}
          rows={3}
          maxLength={MAX_CANCEL_REASON * 2}
          disabled={state.pending}
          aria-required
          aria-invalid={Boolean(state.issue)}
          className={INPUT}
        />
      </Field>
    </>
  );
}
