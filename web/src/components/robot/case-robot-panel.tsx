"use client";

import { useCustom, useTranslate } from "@refinedev/core";
import { Bot } from "lucide-react";
import { useEffect } from "react";

import { PanelError } from "@/components/ui/screen-state";
import { useRobotSession } from "@/hooks/use-robot-session";
import { panelErrorMessage, panelState } from "@/lib/panel-state";
import { isActiveRun, openRobotTask } from "@/lib/robot";
import { endSessionOfFinishedRun } from "@/lib/robot-session";
import type { CaseDetail, RobotRunDetail } from "@/types";

import { RobotRunButton } from "./robot-run-button";
import { RobotRunCard } from "./robot-run-card";

/**
 * End the tab's session once the run it launched has finished; a cancelled run's robot is
 * stopped first (lib/robot-session.ts `endSessionOfFinishedRun`, which decides everything).
 */
function useStopFinishedSession(runId: number | undefined, runs: RobotRunDetail[]): void {
  const sessionRun = runId === undefined ? undefined : runs.find((run) => run.id === runId);
  useEffect(() => {
    if (sessionRun) endSessionOfFinishedRun([sessionRun]);
  }, [sessionRun]);
}

/** Poll the case's runs this often while one is queued/ready/running. */
const POLL_MS = 5000;

/**
 * Robot runs of a case (GET /cases/{id}/robot-runs) and the run button of its robot step.
 * `version` changes on robot stream events, which refetches the runs.
 */
export function CaseRobotPanel({ c, version }: { c: CaseDetail; version: number }) {
  const t = useTranslate();
  const task = openRobotTask(c);
  const session = useRobotSession();
  const { result, query } = useCustom<RobotRunDetail[]>({
    url: `/cases/${c.id}/robot-runs`,
    method: "get",
    queryOptions: {
      refetchInterval: (q) => (q.state.data?.data.some((run) => isActiveRun(run.status)) ? POLL_MS : false),
    },
  });
  const runs = query.isSuccess ? result.data : [];
  const refresh = (): void => void query.refetch();
  const { refetch } = query;

  useEffect(() => {
    if (version > 0) void refetch();
  }, [version, refetch]);

  useStopFinishedSession(session?.runId, runs);

  if (!task && runs.length === 0 && !query.isError) return null;
  const state = panelState({ isLoading: query.isLoading, isError: query.isError, count: runs.length });
  const taskBusy = runs.some((run) => run.task_id === task?.id && isActiveRun(run.status));

  return (
    <section className="rounded-xl border border-line bg-surface">
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Bot className="size-5 text-muted" aria-hidden />
          {t("robot.title")}
        </h2>
        {task && <RobotRunButton task={task} busy={taskBusy} onDone={refresh} />}
      </header>
      {query.isError && (
        <PanelError
          message={panelErrorMessage(query.error, t("robot.loadError"))}
          onRetry={refresh}
          busy={query.isRefetching}
        />
      )}
      {state !== "error" && (
        <div className="space-y-3 p-4">
          {state === "loading" && <p className="text-sm text-muted">{t("app.loading")}</p>}
          {state === "empty" && <p className="text-sm text-muted">{t("robot.noRuns")}</p>}
          {runs.map((run) => (
            <RobotRunCard
              key={run.id}
              run={run}
              canRun={Boolean(task?.can_run_robot) && run.task_id === task?.id}
              launchedHere={session?.runId === run.id}
              onChange={refresh}
            />
          ))}
        </div>
      )}
    </section>
  );
}
