"use client";

import { Plus, Settings } from "lucide-react";

import { RobotDefinitionsTable } from "@/components/robot/robot-definitions-table";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { ErrorState, LoadingState } from "@/components/ui/screen-state";
import { RobotDefinitionForm } from "@/components/robot/robot-definition-form";
import { useRobotsManagePage } from "./use-robots-manage-page";

type Translate = (key: string) => string;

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
        className="inline-flex items-center gap-2 rounded-[10px] bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark"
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

  if (page.status === "loading") return <LoadingState />;
  // The app shell already guards this page (lib/page-permissions.ts); kept as a second check.
  if (!page.canManage) return <NoPermissionState />;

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
      {firstLoad && <LoadingState />}
      {page.error && <ErrorState error={{ message: page.error }} onRetry={page.reload} />}
      {!firstLoad && !(page.error && page.definitions.length === 0) && (
        <RobotDefinitionsTable definitions={page.definitions} onEdit={page.startEdit} onRefresh={page.reload} />
      )}
    </section>
  );
}
