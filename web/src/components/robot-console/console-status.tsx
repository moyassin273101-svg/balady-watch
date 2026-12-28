"use client";

import { useTranslate } from "@refinedev/core";
import { CheckCircle2, Loader2, RotateCw, XCircle } from "lucide-react";
import type { ReactNode } from "react";

import { Card } from "@/components/robot/diagnostics-card";
import { riyadhTime } from "@/lib/datetime";
import type { ConsoleSnapshot } from "@/lib/robot-console-state";

import { connectionText } from "./console-text";

type Tone = "ok" | "bad" | "busy";

function Line({ tone, children }: { tone: Tone; children: ReactNode }) {
  const Icon = tone === "ok" ? CheckCircle2 : tone === "bad" ? XCircle : Loader2;
  const color = tone === "ok" ? "text-ok" : tone === "bad" ? "text-danger" : "animate-spin text-muted";
  return (
    <p className="flex items-start gap-2 text-sm">
      <Icon className={`mt-0.5 size-4 shrink-0 ${color}`} aria-hidden />
      <span>{children}</span>
    </p>
  );
}

const CONNECTION_TONE = { listening: "ok", offline: "bad", connecting: "busy" } as const;
const ROBOT_TONE = { ok: "ok", missing: "bad", failed: "bad", noAnswer: "bad", checking: "busy" } as const;

/** The four things the operator checks at a glance: connection, robot, process, heartbeat. */
export function ConsoleStatus({ state, onReconnect }: { state: ConsoleSnapshot; onReconnect: () => void }) {
  const t = useTranslate();
  const stopped = state.streamError !== null;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title={t("robotConsole.connection.title")}>
        <Line tone={stopped ? "bad" : CONNECTION_TONE[state.connection]}>{connectionText(state, t)}</Line>
        {stopped && (
          <>
            {state.streamError && <p className="text-sm text-danger-ink">{state.streamError}</p>}
            <button
              type="button"
              onClick={onReconnect}
              className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm font-semibold text-ink hover:bg-canvas"
            >
              <RotateCw className="size-4" aria-hidden />
              {t("robotConsole.connection.reconnect")}
            </button>
          </>
        )}
      </Card>
      <Card title={t("robotConsole.robot.title")}>
        <Line tone={ROBOT_TONE[state.robot]}>{t(`robotConsole.robot.${state.robot}`)}</Line>
      </Card>
      <Card title={t("robotConsole.process.title")}>
        <ProcessNow state={state} />
      </Card>
      <Card title={t("robotConsole.heartbeat.title")}>
        <Heartbeat state={state} />
      </Card>
    </div>
  );
}

function ProcessNow({ state }: { state: ConsoleSnapshot }) {
  const t = useTranslate();
  const { current, waiting, robot, unanswered } = state;
  const idle = robot === "ok" ? "idle" : robot === "checking" ? "checking" : "paused";
  return (
    <>
      {current ? (
        <>
          <p className="text-sm font-semibold">
            {t("robotConsole.process.running", { process: current.processName, run: current.runId })}
          </p>
          <p className="text-sm text-muted">{t("robotConsole.process.since", { time: riyadhTime(current.startedAt) })}</p>
        </>
      ) : unanswered !== null ? (
        <Line tone="bad">{t("robotConsole.process.unanswered", { run: unanswered })}</Line>
      ) : (
        <p className="text-sm">{t(`robotConsole.process.${idle}`)}</p>
      )}
      {waiting > 0 && <p className="text-sm text-muted">{t("robotConsole.process.waiting", { count: waiting })}</p>}
    </>
  );
}

function Heartbeat({ state }: { state: ConsoleSnapshot }) {
  const t = useTranslate();
  const { lastHeartbeatAt, heartbeatFailed, robot, config } = state;
  if (robot !== "ok" && robot !== "checking") return <p className="text-sm">{t("robotConsole.heartbeat.paused")}</p>;
  return (
    <>
      <p className="text-sm">
        {lastHeartbeatAt
          ? t("robotConsole.heartbeat.at", { time: riyadhTime(lastHeartbeatAt), seconds: config?.heartbeat_seconds ?? 0 })
          : t("robotConsole.heartbeat.none")}
      </p>
      {heartbeatFailed && <Line tone="bad">{t("robotConsole.heartbeat.failed")}</Line>}
    </>
  );
}

/**
 * The server's allow-list, and which of its processes this PC does not have. «إعادة الفحص»
 * is here whenever Robot JS answers: a process published since then is found, and a run this
 * device skipped may be taken again.
 */
export function AllowedProcesses({ state, onRecheck }: { state: ConsoleSnapshot; onRecheck: () => void }) {
  const t = useTranslate();
  const processes = state.config?.processes ?? [];
  return (
    <Card title={t("robotConsole.allowed.title")}>
      {processes.length === 0 ? (
        <p className="text-sm">{t("robotConsole.allowed.none")}</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {processes.map((name) => (
            <li key={name} className="flex flex-wrap items-center gap-2">
              <span dir="ltr" className="font-mono">
                {name}
              </span>
              {state.notInstalled.includes(name) && (
                <span className="rounded-full bg-danger-soft px-2 py-0.5 text-xs text-danger-ink">
                  {t("robotConsole.allowed.notInstalled")}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {state.robot === "ok" && (
        <>
          <p className="text-sm text-muted">{t("robotConsole.allowed.recheckHint")}</p>
          <button
            type="button"
            onClick={onRecheck}
            className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm font-semibold text-ink hover:bg-canvas"
          >
            <RotateCw className="size-4" aria-hidden />
            {t("robotConsole.robot.recheck")}
          </button>
        </>
      )}
    </Card>
  );
}
