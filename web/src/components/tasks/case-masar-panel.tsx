"use client";

import { useTranslate } from "@refinedev/core";

import { StepTypeIcon } from "@/components/ui/step-type-icon";
import { awaitsMasarReply, canRecordReply, waitingTone } from "@/lib/masar-reply";
import { useAuth } from "@/providers/auth-provider";
import type { CaseDetail } from "@/types";

import { MasarReplyAction } from "./masar-reply-action";
import { WaitingNote } from "./waiting-note";

/**
 * The Masar reply step while it waits (renewal v4), on the case page: the API's waiting text
 * (or, once escalated, a note that no reply is recorded yet) and, for a user with
 * `masar_replies:record`, «تسجيل الإفادة يدويًا». The step is a robot's, so it is nobody's
 * task and is not in the «مهمتك» panel.
 */
export function CaseMasarPanel({ c, onDone }: { c: CaseDetail; onDone: () => void }) {
  const t = useTranslate();
  const { user } = useAuth();
  const task = c.timeline.find(awaitsMasarReply);
  if (!task || task.id === null) return null;
  const escalated = task.state === "escalated";
  return (
    <section className="rounded-xl border border-line bg-surface p-4">
      <h2 className="text-base font-semibold">{t("masarReply.panelTitle")}</h2>
      <p className="mt-1 flex items-center gap-2 text-sm">
        <StepTypeIcon type={task.step_type} className="size-4 text-muted" />
        {task.step_name}
      </p>
      <WaitingNote
        text={task.waiting_ar ?? t("masarReply.escalatedNoReply")}
        tone={escalated ? "escalated" : waitingTone(c.state)}
      />
      {canRecordReply(task, user?.permissions) && <MasarReplyAction taskId={task.id} onDone={onDone} />}
    </section>
  );
}
