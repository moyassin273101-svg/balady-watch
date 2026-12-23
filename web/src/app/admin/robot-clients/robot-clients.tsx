"use client";

import { useTranslate } from "@refinedev/core";
import { KeyRound, Plus } from "lucide-react";

import { ConfirmClientDialog } from "@/components/robot-clients/confirm-client-dialog";
import { RobotClientForm } from "@/components/robot-clients/robot-client-form";
import { RobotClientsTable } from "@/components/robot-clients/robot-clients-table";
import { TokenDialog } from "@/components/robot-clients/token-dialog";
import { BTN_PRIMARY } from "@/components/ui/form-bits";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { ErrorState, LoadingState, PanelError } from "@/components/ui/screen-state";

import { useRobotClients } from "./use-robot-clients";

function ClientsHeader({ onAdd }: { onAdd: (() => void) | null }) {
  const t = useTranslate();
  return (
    <header className="flex flex-wrap items-center justify-between gap-4">
      <div>
        <div className="inline-flex items-center gap-2">
          <KeyRound className="size-5" aria-hidden />
          <h1 className="text-2xl font-bold">{t("robotClients.title")}</h1>
        </div>
        <p className="mt-1 max-w-3xl text-sm text-muted">{t("robotClients.subtitle")}</p>
      </div>
      {onAdd && (
        <button type="button" onClick={onAdd} className={BTN_PRIMARY}>
          <Plus className="size-4" aria-hidden />
          {t("robotClients.add")}
        </button>
      )}
    </header>
  );
}

/** A failed read above rows that stay: the last list's rows, or only the rows saved here. */
function RefreshBanner({ onlySaved, busy, onRetry }: { onlySaved: boolean; busy: boolean; onRetry: () => void }) {
  const t = useTranslate();
  return (
    <div className="overflow-hidden rounded-xl border border-danger-soft">
      <PanelError message={t(onlySaved ? "robotClients.loadFailedSavedOnly" : "robotClients.refreshFailed")} onRetry={onRetry} busy={busy} />
    </div>
  );
}

/** «توكنات الروبوتات»: tenant admins only (`robots:manage`), docs/features/robot-clients.md. */
export function RobotClients() {
  const t = useTranslate();
  const page = useRobotClients(t("robotClients.loadFailed"));
  const { form, action, view } = page;

  if (page.status === "loading") return <LoadingState />;
  // The app shell already guards this page (lib/page-permissions.ts); kept as a second check.
  if (!page.allowed) return <NoPermissionState />;
  return (
    <section className="space-y-6">
      <ClientsHeader onAdd={form.open ? null : form.start} />
      {form.open && (
        <RobotClientForm
          form={form.form}
          errors={form.errors}
          pending={form.pending}
          error={form.error}
          onChange={form.setForm}
          onSubmit={() => void form.submit()}
          onCancel={form.cancel}
        />
      )}
      {view.kind === "loading" && <LoadingState />}
      {view.kind === "error" && <ErrorState error={view.error} onRetry={page.reload} />}
      {/* A refresh never clears the table: a failed one keeps the rows under a banner. */}
      {view.kind === "rows" && (
        <div className="space-y-3">
          {view.refreshError && <RefreshBanner onlySaved={view.onlySaved} busy={view.refreshing} onRetry={page.reload} />}
          <RobotClientsTable
            rows={view.rows}
            onRefresh={page.reload}
            onRotate={(client) => action.ask({ kind: "rotate", client })}
            onRevoke={(client) => action.ask({ kind: "revoke", client })}
          />
        </div>
      )}
      {action.action && (
        <ConfirmClientDialog
          kind={action.action.kind}
          client={action.action.client}
          days={action.days}
          daysError={action.daysError}
          onDays={action.setDays}
          pending={action.pending}
          error={action.error}
          onConfirm={() => void action.confirm()}
          onClose={action.close}
        />
      )}
      {page.token && <TokenDialog key={`${page.token.key}:${page.token.kind}`} issued={page.token} onClose={page.closeToken} />}
    </section>
  );
}
