"use client";

import { Plus, Settings } from "lucide-react";

import { RobotDefinitionsTable } from "@/components/robot/robot-definitions-table";
import { RobotDefinitionForm } from "@/components/robot/robot-definition-form";
import { useRobotsManagePage } from "./use-robots-manage-page";

type Translate = (key: string) => string;

function NotAuthorized({ t }: { t: Translate }) {
  return (
    <div className="flex items-center justify-center p-6">
      <div className="w-full max-w-md rounded-2xl border border-line bg-surface p-8 text-center shadow-sm">
        <h2 className="mt-1 text-2xl font-bold text-brand">{t("app.name")}</h2>
        <p className="mt-4 text-sm text-ink">{t("robot.manage.notAuthorized")}</p>
      </div>
    </div>
  );
}

function ManageHeader({ t, onAdd }: { t: Translate; onAdd: () => void }) {
  return (
    <header className="mb-6 flex items-center justify-between gap-4">
      <div>
        <div className="inline-flex items-center gap-2">
          <Settings className="size-5" aria-hidden />
          <h1 className="text-2xl font-bold">{t("robot.manage.title")}</h1>
        </div>
        <p className="mt-1 text-sm text-muted">{t("robot.manage.subtitle")}</p>
      </div>
      <button
        type="button"
        onClick={onAdd}
        className="inline-flex items-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:opacity-90"
      >
        <Plus className="size-4" aria-hidden />
        {t("robot.manage.addRobot")}
      </button>
    </header>
  );
}

export default function RobotsManagePage() {
  const page = useRobotsManagePage();
  const { t } = page;

  if (page.status === "loading") {
    return <p className="p-8 text-center text-muted">{t("app.loading")}</p>;
  }
  if (!page.canManage) return <NotAuthorized t={t} />;

  const firstLoad = page.loading && page.definitions.length === 0;
  return (
    <section className="space-y-6">
      <ManageHeader t={t} onAdd={page.startCreate} />
      {page.showForm && (
        <RobotDefinitionForm
          key={page.editingKey ?? "new"}
          definition={page.editing}
          steps={page.steps}
          processNames={page.processNames}
          robotJsAvailable={page.robotJsAvailable}
          onSave={page.onSave}
          onCancel={page.onCancel}
        />
      )}
      {firstLoad && <p className="text-muted">{t("app.loading")}</p>}
      {page.error && (
        <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
          {page.error}
        </p>
      )}
      {!firstLoad && (
        <RobotDefinitionsTable definitions={page.definitions} onEdit={page.startEdit} onRefresh={page.reload} />
      )}
    </section>
  );
}
