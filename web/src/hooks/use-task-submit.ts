"use client";

import { useTranslate } from "@refinedev/core";
import { useState } from "react";

import { completeTask, decideTask, uploadEvidence, type TaskActionKind } from "@/lib/human-tasks";

export interface TaskSubmitArgs {
  kind: TaskActionKind;
  taskId: number;
  caseId: number;
  note: string;
  evidence: File | null;
  decision?: "approve" | "reject";
  /** The renewed license's expiry date, with a handed-off license download only. */
  newExpiry?: string | null;
}

interface TaskSubmit {
  pending: boolean;
  error: string | null;
  submit: (args: TaskSubmitArgs) => Promise<void>;
}

/**
 * Sends a person's action on a task: uploads the evidence first (POST /documents), then
 * POST /tasks/{id}/complete or /decide. An uploaded file is kept for a retry, so a failed
 * completion does not upload the same file twice. `onDone` refreshes the screen.
 */
export function useTaskSubmit(onDone: () => void): TaskSubmit {
  const t = useTranslate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [uploaded, setUploaded] = useState<{ file: File; id: number } | null>(null);

  const evidenceId = async (caseId: number, file: File | null): Promise<number | null> => {
    if (!file) return null;
    if (uploaded?.file === file) return uploaded.id;
    const document = await uploadEvidence(caseId, file);
    setUploaded({ file, id: document.id });
    return document.id;
  };

  const submit = async (args: TaskSubmitArgs): Promise<void> => {
    setPending(true);
    setError(null);
    try {
      if (args.kind === "decide") {
        await decideTask(args.taskId, args.decision ?? "approve", args.note);
      } else {
        const fileId = await evidenceId(args.caseId, args.evidence);
        await completeTask(args.taskId, args.note, fileId, args.newExpiry ?? null);
      }
      onDone();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t("app.error"));
    } finally {
      setPending(false);
    }
  };

  return { pending, error, submit };
}
