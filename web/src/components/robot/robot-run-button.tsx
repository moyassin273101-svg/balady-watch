"use client";

import { useState } from "react";
import { useTranslate } from "@refinedev/core";
import { Play, AlertCircle, Info } from "lucide-react";

interface RobotRunButtonProps {
  canRunRobot: boolean;
  disabled?: boolean;
}

/** زر "تشغيل الروبوت". يُعرض فقط عندما تملك المهمة صلاحية التشغيل (`task.can_run_robot`).
 * يعمل الآن في وضع تجريبي لأن نهاية `POST /tasks/{id}/robot-run` تُنشر في P2.2
 * وليست موجودة بعد في `openapi.json`؛ عند النقر يُرسَل رسالة توضيحية فقط دون استدعاء API.
 */
export function RobotRunButton({ canRunRobot, disabled = false }: RobotRunButtonProps) {
  const t = useTranslate();
  const [demo, setDemo] = useState<string | null>(null);

  const handleRun = (): void => {
    if (!canRunRobot || disabled) return;
    setDemo(t("robot.demoNotice"));
  };

  return (
    <>
      <button
        type="button"
        onClick={handleRun}
        disabled={!canRunRobot || disabled}
        title={!canRunRobot ? t("robot.notOperator") : t("robot.demoNotice")}
        className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold ${
          canRunRobot && !disabled
            ? "bg-brand text-white hover:opacity-90"
            : "bg-canvas border border-line text-muted opacity-60"
        }`}
      >
        <Play className="size-4" aria-hidden />
        {!canRunRobot ? t("robot.notOperator") : t("robot.runButton")}
        {!canRunRobot && <AlertCircle className="size-4 ms-1" aria-hidden />}
      </button>
      {demo && (
        <p className="mt-2 rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning-ink">
          <Info className="size-4 mr-1" aria-hidden />
          {demo}
        </p>
      )}
    </>
  );
}
