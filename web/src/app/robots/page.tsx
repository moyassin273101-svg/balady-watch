"use client";

import { useTranslate } from "@refinedev/core";
import { Monitor } from "lucide-react";

import { RobotDiagnosticsView } from "@/components/robot/robot-diagnostics";

export default function RobotsPage() {
  const t = useTranslate();
  return (
    <section>
      <header className="mb-6">
        <h1 className="flex items-center gap-2 text-2xl font-bold">
          <Monitor className="size-5" aria-hidden />
          {t("robot.diagnostics.title")}
        </h1>
        <p className="mt-1 text-sm text-muted">{t("robot.diagnostics.subtitle")}</p>
      </header>
      <RobotDiagnosticsView />
    </section>
  );
}
