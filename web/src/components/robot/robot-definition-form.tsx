"use client";

import { ArrowLeft, X } from "lucide-react";
import Link from "next/link";
import { useTranslate } from "@refinedev/core";

import { useRobotForm } from "@/app/admin/robots/use-robot-form";

import { RobotDefinitionFormFields } from "@/components/robot/robot-definition-form-fields";
import { RobotDefinitionFormActions } from "@/components/robot/robot-definition-form-actions";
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
  const { form, errors, submitting, handleChange, handleSubmit, setForm } =
    useRobotForm(definition, onSave);

  return (
    <div className="rounded-xl border border-line bg-surface p-6">
      <div className="flex items-center justify-between mb-4">
        <Link
          href="/admin/robots"
          className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink hover:bg-canvas"
        >
          <ArrowLeft className="size-4" aria-hidden />
          {t("robot.manage.back")}
        </Link>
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
          onToggleIsActive={() => setForm((prev) => ({ ...prev, is_active: !prev.is_active }))}
        />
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
