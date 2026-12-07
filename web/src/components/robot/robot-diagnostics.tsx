"use client";

import { useCustom, useTranslate } from "@refinedev/core";
import { CheckCircle2, XCircle } from "lucide-react";
import { useSyncExternalStore } from "react";

import { getRobotJs } from "@/lib/robot-js";
import type { DiagnosticsConfig, RobotDiagnostics } from "@/types";

import { Card } from "./diagnostics-card";
import { AccountsTable, FailuresList, RobotsTable } from "./diagnostics-tables";

const noSubscribe = (): (() => void) => () => undefined;

/** Browser-side checks next to the server data (API contract: GET /robots/diagnostics). */
function useBrowserChecks(): { secure: boolean; robotJs: boolean } {
  const secure = useSyncExternalStore(noSubscribe, () => window.isSecureContext, () => false);
  const robotJs = useSyncExternalStore(noSubscribe, () => getRobotJs() !== null, () => false);
  return { secure, robotJs };
}

export function RobotDiagnosticsView() {
  const t = useTranslate();
  const { result, query } = useCustom<RobotDiagnostics>({ url: "/robots/diagnostics", method: "get" });
  const browser = useBrowserChecks();

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-2">
        <Card title={t("robot.diagnostics.browser")}>
          <Check ok={browser.secure} label={t("robot.diagnostics.secureContext")} />
          <Check ok={browser.robotJs} label={t("robot.diagnostics.robotJs")} />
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
          <RobotsTable robots={result.data.robots} />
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
