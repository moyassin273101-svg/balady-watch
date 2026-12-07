"use client";

import { useEffect, useState } from "react";
import { useTranslate } from "@refinedev/core";
import { Monitor, RefreshCw } from "lucide-react";

import { fetchRobotDiagnostics } from "@/lib/robot";
import { RobotHeartbeat } from "@/components/robot/robot-heartbeat";

export default function RobotsPage() {
  const t = useTranslate();
  const [diagnostics, setDiagnostics] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await fetchRobotDiagnostics();
        if (!cancelled) {
          setDiagnostics(data);
          setError(null);
        }
      } catch (err: unknown) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "تعذّر تحميل تشخيص الروبوت.",
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section className="mb-6">
      <RobotHeartbeat enabled={true} />
      <header className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold">
            <Monitor className="size-5" aria-hidden />
            {t("robot.title")}
          </h1>
          <p className="mt-1 text-sm text-muted">{t("robot.diagnosticsSubtitle")}</p>
        </div>
        <button
          type="button"
          onClick={() => {
            setLoading(true);
            setError(null);
            fetchRobotDiagnostics()
              .then((data) => {
                setDiagnostics(data);
                setError(null);
              })
              .catch((err: unknown) => {
                setError(err instanceof Error ? err.message : "تعذّر التحديث.");
              })
              .finally(() => setLoading(false));
          }}
          disabled={loading}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-canvas disabled:opacity-60"
        >
          {loading ? (
            <span className="flex items-center gap-1 text-muted">
              <RefreshCw className="size-4 animate-spin" aria-hidden /> {t("app.loading")}
            </span>
          ) : (
            <>{t("robot.refresh")}</>
          )}
        </button>
      </header>

      {error && (
        <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
          {error}
        </p>
      )}

      <div className="rounded-xl border border-line bg-surface p-4">
        <p className="text-sm text-muted">
          {loading
            ? t("app.loading")
            : diagnostics === null
              ? t("robot.noDiagnostics")
              : t("robot.diagnosticsLoaded")}
        </p>
        <p className="text-xs text-muted mt-1">
          {t("robot.note")}
        </p>
      </div>
    </section>
  );
}
