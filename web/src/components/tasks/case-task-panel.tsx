"use client";

import { useTranslate } from "@refinedev/core";
import { ClipboardCheck } from "lucide-react";
import { useEffect } from "react";

import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { pillClass } from "@/components/ui/status-pill";
import { myOpenTask } from "@/lib/human-tasks";
import { useAuth } from "@/providers/auth-provider";
import type { CaseDetail } from "@/types";

import { ClosureDecisionAction } from "./closure-decision-action";
import { MasarBranchAction } from "./masar-branch-action";
import { TaskActionForm } from "./task-action-form";

/**
 * The case's task waiting for the signed-in user (done, hand-off, approval), on the case
 * page. An email link lands here as `/cases/{id}#task-{taskId}` and is scrolled into view.
 */
export function CaseTaskPanel({ c, onDone }: { c: CaseDetail; onDone: () => void }) {
  const t = useTranslate();
  const { user } = useAuth();
  const task = user ? myOpenTask(c.timeline, user) : null;
  const anchor = task ? `task-${task.id}` : null;

  useEffect(() => {
    if (anchor && window.location.hash === `#${anchor}`) {
      document.getElementById(anchor)?.scrollIntoView({ block: "center" });
    }
  }, [anchor]);

  if (!task || task.id === null || !anchor) return null;
  return (
    <section id={anchor} className="scroll-mt-4 rounded-xl border-2 border-brand bg-surface p-4">
      <h2 className="flex items-center gap-2 text-base font-semibold">
        <ClipboardCheck className="size-5 text-brand" aria-hidden />
        {t("tasks.yourTask")}
      </h2>
      <p className="mt-1 flex items-center gap-2 text-sm">
        <StepTypeIcon type={task.step_type} className="size-4 text-muted" />
        {task.step_name}
        <span className={pillClass("neutral")}>{t(`taskStates.${task.state}`, task.state)}</span>
      </p>
      {task.return_reason && task.state === "rejected" && (
        <p className="mt-2 rounded-lg bg-escalated-soft px-3 py-2 text-sm text-escalated-ink">
          <span className="font-semibold">{t("tasks.returnReason")}: </span>
          {task.return_reason}
        </p>
      )}
      <MasarBranchAction task={{ ...task, id: task.id }} onDone={onDone} />
      <ClosureDecisionAction task={{ ...task, id: task.id }} branchCode={c.branch_code} onDone={onDone} />
      <TaskActionForm task={{ ...task, id: task.id }} caseId={c.id} onDone={onDone} />
    </section>
  );
}
