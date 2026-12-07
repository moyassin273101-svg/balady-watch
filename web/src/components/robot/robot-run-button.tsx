"use client";

import { useTranslate } from "@refinedev/core";
import { Play, AlertCircle } from "lucide-react";

interface RobotRunButtonProps {
  taskId: number;
  canRunRobot: boolean;
  disabled?: boolean;
}

/** زر "تشغيل الروبوت". يُعرض فقط عندما تملك المهمة صلاحية التشغيل (`task.can_run_robot`).
 * يُغلق الآن في وضع تجريبي لأن نهاية `POST /tasks/{id}/robot-run` تُنشر في P2.2
 * وليست موجودة بعد في `openapi.json`؛ عند النقر يُرسَل تنبيه توضيحي فقط دون استدعاء API.
 */
export function RobotRunButton({ canRunRobot, disabled = false }: RobotRunButtonProps) {
  const t = useTranslate();

  return (
    <button
      type="button"
      onClick={() => {
        if (!canRunRobot || disabled) return;
        alert(t("robot.demoNotice"));
      }}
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
      {!canRunRobot && <AlertCircle className="size-4 ml-1" aria-hidden />}
    </button>
  );
}
