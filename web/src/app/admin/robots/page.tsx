"use client";

import { useEffect, useState } from "react";
import { useTranslate } from "@refinedev/core";
import { Plus } from "lucide-react";

import { apiFetch } from "@/lib/api";
import { useAuth } from "@/providers/auth-provider";
import type { RobotDefinitionOut, RobotStepOut } from "@/types";

import { RobotDefinitionsTable } from "@/components/robot/robot-definitions-table";
import { RobotDefinitionForm } from "@/components/robot/robot-definition-form";

export default function RobotsManagePage() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const [definitions, setDefinitions] = useState<RobotDefinitionOut[]>([]);
  const [steps, setSteps] = useState<RobotStepOut[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [defsRes, stepsRes] = await Promise.all([
          apiFetch<RobotDefinitionOut[]>("/admin/robot-definitions"),
          apiFetch<RobotStepOut[]>("/admin/robot-steps"),
        ]);
        if (!cancelled) {
          setDefinitions(defsRes.data);
          setSteps(stepsRes.data);
        }
      } catch (cause) {
        if (!cancelled) {
          setError(cause instanceof Error ? cause.message : t("app.error"));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [t]);

  const canManage = user?.permissions.includes("robots:manage") ?? false;

  if (status === "loading") {
    return (
      <div className="flex min-h-dvh items-center justify-center p-8">
        <p className="text-muted">{t("app.loading")}</p>
      </div>
    );
  }

  if (!canManage) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-canvas p-6">
        <div className="w-full max-w-md rounded-2xl border border-line bg-surface p-8 text-center shadow-sm">
          <h2 className="mt-1 text-2xl font-bold text-brand">{t("app.name")}</h2>
          <p className="mt-4 text-sm text-ink">{t("robot.manage.notAuthorized")}</p>
        </div>
      </div>
    );
  }

  const editing = definitions.find((d) => d.key === editingKey);

  return (
    <section className="space-y-6">
      <header className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold">
            <Plus className="size-5" aria-hidden />
            {t("robot.manage.title")}
          </h1>
          <p className="mt-1 text-sm text-muted">{t("robot.manage.subtitle")}</p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditingKey(null);
            setShowForm(true);
          }}
          className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:opacity-90"
        >
          <Plus className="size-4 mr-2" aria-hidden />
          {t("robot.manage.addRobot")}
        </button>
      </header>

      {loading && <p className="text-muted">{t("app.loading")}</p>}
      {error && (
        <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
          {error}
        </p>
      )}

      {!loading && (
        <>
          <RobotDefinitionsTable
            definitions={definitions}
          />
        </>
      )}

      {showForm && (
        <RobotDefinitionForm
          definition={editing}
          steps={steps}
          onSave={(saved) => {
            setDefinitions((current) => {
              const idx = current.findIndex((d) => d.key === saved.key);
              if (idx >= 0) {
                const next = [...current];
                next[idx] = saved;
                return next;
              }
              return [...current, saved];
            });
            setShowForm(false);
            setEditingKey(null);
          }}
          onCancel={() => {
            setShowForm(false);
            setEditingKey(null);
          }}
        />
      )}
    </section>
  );
}
