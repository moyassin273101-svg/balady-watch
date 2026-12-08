"use client";

import { Plus, Settings } from "lucide-react";

import { RobotDefinitionsTable } from "@/components/robot/robot-definitions-table";
import { RobotDefinitionForm } from "@/components/robot/robot-definition-form";
import { useRobotsManagePage } from "./use-robots-manage-page";

export default function RobotsManagePage() {
  const {
    t,
    status,
    canManage,
    definitions,
    steps,
    loading,
    error,
    processNames,
    robotJsAvailable,
    showForm,
    editingKey,
    setShowForm,
    setEditingKey,
    onSave,
    onCancel,
    editing,
    reload,
  } = useRobotsManagePage();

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

  return (
    <section className="space-y-6">
      <header className="mb-6 flex items-center justify-between">
        <div className="inline-flex items-center gap-2">
          <Settings className="size-5" aria-hidden />
          <h1 className="text-2xl font-bold">{t("robot.manage.title")}</h1>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditingKey(null);
            setShowForm(true);
          }}
          className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:opacity-90"
        >
          <Plus className="size-4" aria-hidden />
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
        <RobotDefinitionsTable
          definitions={definitions}
          onEdit={setEditingKey}
          onRefresh={reload}
        />
      )}

      {showForm && (
        <RobotDefinitionForm
          key={editingKey ?? "new"}
          definition={editing}
          steps={steps}
          processNames={processNames}
          robotJsAvailable={robotJsAvailable}
          onSave={onSave}
          onCancel={onCancel}
        />
      )}
    </section>
  );
}
