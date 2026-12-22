"use client";

import { X } from "lucide-react";
import { useTranslate } from "@refinedev/core";

import { useRobotForm } from "@/app/admin/robots/use-robot-form";

import { RobotDefinitionFormFields } from "@/components/robot/robot-definition-form-fields";
import { RobotDefinitionFormActions } from "@/components/robot/robot-definition-form-actions";
import { Notice } from "@/components/ui/form-bits";
import { usePortalAccounts } from "@/components/robot/robot-account-field";
import { canSaveWithAccounts } from "@/lib/portal-accounts";
import { stepAccountMismatch } from "@/lib/robot-form";
import type { PortalAccountItem, RobotDefinitionOut, RobotStepOut } from "@/types";

/** The mismatch warning names the step's accounts by their Arabic names when the list has them. */
function accountNames(keys: string[], items: PortalAccountItem[]): string {
  return keys.map((key) => items.find((a) => a.key === key)?.display_name_ar ?? key).join("، ");
}

interface RobotDefinitionFormProps {
  definition?: RobotDefinitionOut;
  steps: RobotStepOut[];
  processNames: string[];
  robotJsAvailable: boolean | null;
  onSave: (definition: RobotDefinitionOut) => void;
  onCancel: () => void;
}

export function RobotDefinitionForm({
  definition,
  steps,
  processNames,
  robotJsAvailable,
  onSave,
  onCancel,
}: RobotDefinitionFormProps) {
  const t = useTranslate();
  const isEdit = !!definition;
  const accounts = usePortalAccounts();
  const items = accounts.items;
  const { form, errors, submitting, handleChange, handleSubmit, toggleIsActive } =
    useRobotForm(definition, onSave, t, steps, items);
  const mismatch = stepAccountMismatch(form, steps, items);

  return (
    <div className="rounded-xl border border-line bg-surface p-6">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-base font-semibold">
          {isEdit ? t("robot.manage.form.editTitle") : t("robot.manage.form.title")}
        </h2>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-md p-1.5 text-muted hover:bg-canvas"
          aria-label={t("robot.manage.close")}
        >
          <X className="size-5" aria-hidden />
        </button>
      </div>
      <form onSubmit={handleSubmit} className="space-y-4">
        <RobotDefinitionFormFields
          form={form}
          isEdit={isEdit}
          processNames={processNames}
          robotJsAvailable={robotJsAvailable}
          steps={steps}
          accounts={accounts}
          errors={errors}
          onChange={handleChange}
          onToggleIsActive={toggleIsActive}
        />
        {!isEdit && mismatch && (
          <Notice tone="warning">{t("robot.manage.form.accountMismatch", { accounts: accountNames(mismatch, items) })}</Notice>
        )}
        {errors._form && (
          <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
            {errors._form}
          </p>
        )}
        <RobotDefinitionFormActions
          submitting={submitting}
          blocked={!canSaveWithAccounts(accounts.view, isEdit)}
          onCancel={onCancel}
        />
      </form>
    </div>
  );
}
