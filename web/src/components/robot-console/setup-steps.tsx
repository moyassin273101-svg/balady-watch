"use client";

import { useTranslate } from "@refinedev/core";
import { RotateCw } from "lucide-react";

const STEPS = ["assistant", "addon", "consent", "processes"] as const;

/** Shown when Robot JS does not reach the local robot: what to install, in order. */
export function SetupSteps({ status, onRecheck }: { status: "missing" | "failed" | "noAnswer"; onRecheck: () => void }) {
  const t = useTranslate();
  return (
    <section
      aria-labelledby="robot-console-setup"
      className="space-y-3 rounded-xl border border-warning-soft bg-warning-soft/40 p-4"
    >
      <h2 id="robot-console-setup" className="text-sm font-semibold">
        {t("robotConsole.setup.title")}
      </h2>
      <p className="text-sm">{t(`robotConsole.setup.intro.${status}`)}</p>
      <ol className="list-decimal space-y-1 ps-6 text-sm">
        {STEPS.map((step) => (
          <li key={step}>{t(`robotConsole.setup.steps.${step}`)}</li>
        ))}
      </ol>
      <button
        type="button"
        onClick={onRecheck}
        className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-canvas"
      >
        <RotateCw className="size-4" aria-hidden />
        {t("robotConsole.robot.recheck")}
      </button>
    </section>
  );
}
