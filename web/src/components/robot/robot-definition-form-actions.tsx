"use client";

import { useTranslate } from "@refinedev/core";

interface RobotDefinitionFormActionsProps {
  submitting: boolean;
  /** No portal account can be chosen yet (a new robot): saving would only fail. */
  blocked?: boolean;
  onCancel: () => void;
}

export function RobotDefinitionFormActions({
  submitting,
  blocked = false,
  onCancel,
}: RobotDefinitionFormActionsProps) {
  const t = useTranslate();
  return (
    <div className="flex items-center justify-end gap-3 pt-4">
      <button
        type="button"
        onClick={onCancel}
        disabled={submitting}
        className="rounded-lg border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-canvas disabled:opacity-60"
      >
        {t("robot.manage.form.cancel")}
      </button>
      <button
        type="submit"
        disabled={submitting || blocked}
        className="rounded-[10px] bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark disabled:opacity-60"
      >
        {submitting ? t("app.saving") : t("robot.manage.form.save")}
      </button>
    </div>
  );
}
