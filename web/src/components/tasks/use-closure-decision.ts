"use client";

import { useList, useTranslate } from "@refinedev/core";
import { useState } from "react";

import { checkDecision, chosenTarget, takeClosureDecision, transferTargets, type DecisionForm } from "@/lib/closure-decision";
import { confirmErrorMessage } from "@/lib/masar-branch";
import type { BranchOut } from "@/types";

export type Decision = DecisionForm["decision"];

/**
 * The closure decision dialog's state. Transfer: pick a branch, then confirm it in a second
 * step. Cancel: a required reason. A refusal shows the API's Arabic detail (404 branch out of
 * scope, 403, 409 target taken or inactive or the task no longer waiting, 422).
 */
export function useClosureDecision(taskId: number, decision: Decision, currentCode: string, onDone: () => void) {
  const t = useTranslate();
  const branches = useList<BranchOut>({ resource: "branches", pagination: { mode: "off" } });
  const targets = transferTargets(branches.result?.data ?? [], currentCode);
  const [targetId, setTargetId] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const [issue, setIssue] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Only a branch still in the list is sent (closure-decision.ts chosenTarget). One the loaded
  // list dropped is forgotten, so it never comes back selected beside a stale "choose" error:
  // the user picks again (React's "adjust state on a prop change" pattern).
  const target = chosenTarget(targets, targetId);
  if (targetId !== null && target === null && !branches.query.isLoading) setTargetId(null);
  const form: DecisionForm = decision === "transfer" ? { decision, targetId: target?.id ?? null } : { decision, reason };

  const edit = (change: { targetId?: number | null; reason?: string }): void => {
    if (change.targetId !== undefined) setTargetId(change.targetId);
    if (change.reason !== undefined) setReason(change.reason);
    setIssue(null);
    setError(null);
    setConfirming(false);
  };
  const submit = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    const checked = checkDecision(form);
    if ("issue" in checked) return setIssue(checked.issue);
    if (decision === "transfer" && !confirming) return setConfirming(true);
    setPending(true);
    setError(null);
    try {
      await takeClosureDecision(taskId, checked.body);
    } catch (cause) {
      setError(confirmErrorMessage(cause, t("closureDecision.errors.generic")));
      setPending(false);
      return;
    }
    onDone();
  };
  const loading = branches.query.isLoading;
  return { targets, loading, loadFailed: branches.query.isError, target, reason, issue, confirming, pending, error, edit, submit };
}
