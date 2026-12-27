"use client";

import { useTranslate } from "@refinedev/core";
import { MonitorPlay } from "lucide-react";

import { ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useRobotConsole } from "@/hooks/use-robot-console";

import { ConsoleErrorArea } from "./console-error";
import { ConsoleHistory } from "./console-history";
import { AllowedProcesses, ConsoleStatus } from "./console-status";
import { consoleAnnouncement } from "./console-text";
import { SetupSteps } from "./setup-steps";

/** The robot PC's console page: status, errors, setup steps and what ran here. */
export function RobotConsoleView() {
  const t = useTranslate();
  const { state, console: robotConsole } = useRobotConsole();

  return (
    <section aria-labelledby="robot-console-title">
      <header className="mb-6">
        <h1 id="robot-console-title" className="flex items-center gap-2 text-2xl font-bold">
          <MonitorPlay className="size-5" aria-hidden />
          {t("robotConsole.title")}
        </h1>
        <p className="mt-1 text-sm text-muted">{t("robotConsole.subtitle")}</p>
      </header>
      {state.phase === "loading" && <LoadingState label={t("robotConsole.loading")} />}
      {state.phase === "configError" && (
        <ErrorState error={state.configError} onRetry={() => robotConsole.restart()} />
      )}
      {state.phase === "ready" && state.config && (
        <div className="space-y-6">
          {/* One sentence, read out when the connection or the running process changes. */}
          <p role="status" aria-live="polite" className="sr-only">
            {consoleAnnouncement(state, t)}
          </p>
          <ConsoleErrorArea error={state.error} onDismiss={() => robotConsole.dismissError()} />
          <ConsoleStatus state={state} onReconnect={() => robotConsole.restart()} />
          {(state.robot === "missing" || state.robot === "failed") && (
            <SetupSteps status={state.robot} onRecheck={() => robotConsole.recheck()} />
          )}
          <AllowedProcesses state={state} onRecheck={() => robotConsole.recheck()} />
          <ConsoleHistory current={state.current} history={state.history} />
        </div>
      )}
    </section>
  );
}
