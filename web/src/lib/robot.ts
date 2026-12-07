"use client";

import { API_URL, apiFetch } from "./api";
import type { MeOut } from "@/types";

/** Nachricht gesendet beim Verlassen der Seite, um den Lauf zu verlassen. */
export const ABANDON_PATH = "/abandon";

/** يبدأ تشغيل الروبوت على مهمة عبر POST /tasks/{id}/robot-run. */
export async function runRobot(taskId: number): Promise<unknown> {
  const { data } = await apiFetch<unknown>(`/tasks/${taskId}/robot-run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  return data;
}

/** تشخيص الروبوت عبر GET /robots/diagnostics. */
export async function fetchRobotDiagnostics(): Promise<unknown> {
  const { data } = await apiFetch<unknown>("/robots/diagnostics");
  return data;
}

/** عنوان الخادم لنقاط نهاية الروبوت. */
export function robotBaseUrl(): string {
  return API_URL;
}

/** هل يُظهر زر "تشغيل الروبوت" لهذا المستخدم؟
 * يُعرض فقط لمستخدم يملك دور "robot_operator" أو صلاحية "robots:run"
 * (يُطبّق عند توفر backend في P2.2؛ إلى ذلك الوقت يكون الزر معطّلًا مع تنبيه تجريبي).
 */
export function canRunRobot(me: MeOut): boolean {
  if (me.permissions.includes("robots:run")) return true;
  return me.roles.some((role) => role.role === "robot_operator");
}
