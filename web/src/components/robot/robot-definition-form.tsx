"use client";

import { X } from "lucide-react";
import { useTranslate } from "@refinedev/core";

import { useRobotForm } from "@/app/admin/robots/use-robot-form";

import { RobotDefinitionFormFields } from "@/components/robot/robot-definition-form-fields";
import { RobotDefinitionFormActions } from "@/components/robot/robot-definition-form-actions";
import { Notice } from "@/components/ui/form-bits";
import { stepAccountMismatch } from "@/lib/robot-form";
import type { RobotDefinitionOut, RobotStepOut } from "@/types";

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
  const { form, errors, submitting, handleChange, handleSubmit, toggleIsActive } =
    useRobotForm(definition, onSave, t);
  const mismatch = stepAccountMismatch(form, steps);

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
          errors={errors}
          onChange={handleChange}
          onToggleIsActive={toggleIsActive}
        />
        {!isEdit && mismatch && (
          <Notice tone="warning">{t("robot.manage.form.accountMismatch", { accounts: mismatch.join("، ") })}</Notice>
        )}
        {errors._form && (
          <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
            {errors._form}
          </p>
        )}
        <RobotDefinitionFormActions submitting={submitting} onCancel={onCancel} />
      </form>
    </div>
  );
}
