"use client";

import { useTranslate } from "@refinedev/core";
import { Monitor } from "lucide-react";

import { RobotRunButton } from "@/components/robot/robot-run-button";

export default function RobotsPage() {
  const t = useTranslate();

  return (
    <section className="mb-6">
      <header className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold">
            <Monitor className="size-5" aria-hidden />
            {t("robot.title")}
          </h1>
          <p className="mt-1 text-sm text-muted">{t("robot.diagnosticsSubtitle")}</p>
        </div>
      </header>

      <div className="rounded-xl border border-dashed border-line bg-surface p-6">
        <p className="text-sm">{t("robot.demoNotice")}</p>
        <p className="text-xs text-muted mt-2">
          {t("robot.note")}
        </p>
      </div>

      <div className="mt-6 rounded-xl border border-line bg-surface p-4">
        <h2 className="text-sm font-semibold mb-3">{t("robot.steps")}</h2>
        <p className="text-sm text-muted">
          {t("robot.noScreenshots")}
        </p>
        <div className="mt-4 inline-flex items-center gap-3">
          <RobotRunButton taskId={0} canRunRobot={false} />
          <span className="text-xs text-muted">
            {t("robot.notOperator")}
          </span>
        </div>
      </div>
    </section>
  );
}
