"use client";

import { useEffect, useState } from "react";
import { useTranslate } from "@refinedev/core";
import { Play, AlertCircle } from "lucide-react";

import { runRobot, canRunRobot } from "@/lib/robot";
import { getMe } from "@/lib/api";
import type { MeOut } from "@/types";

interface RobotRunButtonProps {
  taskId: number;
  disabled?: boolean;
}

export function RobotRunButton({ taskId, disabled = false }: RobotRunButtonProps) {
  const t = useTranslate();
  const [me, setMe] = useState<MeOut | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getMe()
      .then((m) => { if (!cancelled) setMe(m); })
      .catch(() => { if (!cancelled) setMe(null); });
    return () => { cancelled = true; };
  }, []);

  const operator = me ? canRunRobot(me) : false;

  const handleRun = async (): Promise<void> => {
    if (!operator || loading || disabled) return;
    setLoading(true);
    setError(null);
    try {
      await runRobot(taskId);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "تعذّر تشغيل الروبوت.";
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  if (!operator) {
    return (
      <button
        type="button"
        disabled
        title={t("robot.notOperator")}
        className="inline-flex items-center gap-2 rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-muted opacity-60"
        aria-disabled="true"
      >
        <Play className="size-4" aria-hidden />
        {t("robot.runButton")}
      </button>
    );
  }

  return (
    <>
      {error && (
        <span role="alert" className="text-sm text-danger-ink">
          <AlertCircle className="size-4" aria-hidden /> {error}
        </span>
      )}
      <button
        type="button"
        onClick={handleRun}
        disabled={loading || disabled}
        title={loading ? t("robot.runStatus.running") : t("robot.runButton")}
        className={`inline-flex items-center gap-2 rounded-lg bg-brand px-3 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60 ${
          loading ? "animate-pulse" : ""
        }`}
      >
        <Play className="size-4" aria-hidden />
        {loading ? t("robot.runStatus.running") : t("robot.runButton")}
      </button>
    </>
  );
}
