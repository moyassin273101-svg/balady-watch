"use client";

import { useEffect, useRef } from "react";

import { fetchRobotDiagnostics, robotBaseUrl } from "@/lib/robot";

/** نبضة قلب كل 15 ثانية تُحدّث حالة الروبوت، وإشارة إهمال (/abandon) عند مغادرة الصفحة. */
export function RobotHeartbeat({ enabled = true }: { enabled?: boolean } = {}) {
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let beating = true;
    const beat = async () => {
      if (!beating) return;
      try {
        await fetchRobotDiagnostics();
      } catch {
        // النهاية غير جاهزة بعد (P2.2); لا نُسقط الواجهة بسبب نبضة مفقودة.
      }
    };
    beat();
    timer.current = setInterval(beat, 15 * 1000);

    const onPageHide = (): void => {
      try {
        navigator.sendBeacon(`${robotBaseUrl()}/abandon`, JSON.stringify({ at: Date.now() }));
      } catch {
        // sendBeacon غير مدعوم في هذا المتصفح؛ يُتجاهل.
      }
    };
    window.addEventListener("pagehide", onPageHide);

    return () => {
      beating = false;
      if (timer.current) clearInterval(timer.current);
      window.removeEventListener("pagehide", onPageHide);
    };
  }, [enabled]);

  return null;
}
