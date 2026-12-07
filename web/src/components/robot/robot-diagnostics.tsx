"use client";

import { useCustom, useTranslate } from "@refinedev/core";
import { CheckCircle2, XCircle } from "lucide-react";
import { useSyncExternalStore } from "react";

import { useRobotJsCheck } from "@/hooks/use-robot-js-check";
import type { DiagnosticsConfig, RobotDiagnostics } from "@/types";

import { Card } from "./diagnostics-card";
import { AccountsTable, FailuresList, RobotsTable } from "./diagnostics-tables";

const noSubscribe = (): (() => void) => () => undefined;

function useSecureContext(): boolean {
  return useSyncExternalStore(noSubscribe, () => window.isSecureContext, () => false);
}

export function RobotDiagnosticsView() {
  const t = useTranslate();
  const { result, query } = useCustom<RobotDiagnostics>({ url: "/robots/diagnostics", method: "get" });
  const secure = useSecureContext();
  const robotJs = useRobotJsCheck();

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-2">
        <Card title={t("robot.diagnostics.browser")}>
          <Check ok={secure} label={t("robot.diagnostics.secureContext")} />
          {robotJs ? (
            <Check ok={robotJs.status === "ok"} label={t(`robot.diagnostics.robotJs.${robotJs.status}`)} />
          ) : (
            <p className="text-sm text-muted">{t("robot.diagnostics.robotJs.checking")}</p>
          )}
        </Card>
        {query.isSuccess && <ConfigCard config={result.data.config} />}
      </div>
      {query.isLoading && <p className="text-sm text-muted">{t("app.loading")}</p>}
      {query.isError && (
        <p role="alert" className="text-sm text-danger-ink">
          {query.error?.message ?? t("app.error")}
        </p>
      )}
      {query.isSuccess && (
        <>
          <AccountsTable accounts={result.data.accounts} />
          <RobotsTable robots={result.data.robots} localProcesses={robotJs?.status === "ok" ? robotJs.names : null} />
          <FailuresList runs={result.data.recent_failures} />
        </>
      )}
    </div>
  );
}

function ConfigCard({ config }: { config: DiagnosticsConfig }) {
  const t = useTranslate();
  return (
    <Card title={t("robot.diagnostics.config")}>
      <Check ok={config.https} label={t("robot.diagnostics.https")} />
      <p className="text-sm">
        {t("robot.diagnostics.heartbeat", {
          every: config.heartbeat_seconds,
          timeout: config.heartbeat_timeout_seconds,
        })}
      </p>
      <p className="text-sm">
        {t("robot.diagnostics.timeouts", { start: config.start_timeout_minutes, stale: config.stale_minutes })}
      </p>
      <p className="truncate text-xs text-muted" dir="ltr" title={config.callback_base_url}>
        {config.callback_base_url}
      </p>
    </Card>
  );
}

function Check({ ok, label }: { ok: boolean; label: string }) {
  const Icon = ok ? CheckCircle2 : XCircle;
  return (
    <p className="flex items-center gap-2 text-sm">
      <Icon className={`size-4 ${ok ? "text-ok" : "text-danger"}`} aria-hidden />
      {label}
    </p>
  );
}
