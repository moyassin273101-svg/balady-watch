"use client";

import { ArrowLeft, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslate } from "@refinedev/core";

import { apiFetch, ApiError } from "@/lib/api";
import { checkRobotJs } from "@/lib/robot-js";
import type { RobotDefinitionOut, RobotDefinitionPatch, RobotStepOut } from "@/types";

import { RobotDefinitionFormFields } from "./robot-definition-form-fields";
import { RobotDefinitionFormActions } from "./robot-definition-form-actions";

interface RobotDefinitionFormProps {
  definition?: RobotDefinitionOut;
  steps: RobotStepOut[];
  onSave: (definition: RobotDefinitionOut) => void;
  onCancel: () => void;
}

export interface FormErrors {
  key?: string;
  display_name_ar?: string;
  process_name?: string;
  step_key?: string;
  account_key?: string;
  action?: string;
  _form?: string;
}

type RobotFormState = {
  key: string;
  display_name_ar: string;
  process_name: string;
  step_key: string;
  action: string;
  account_key: string;
  is_active: boolean;
};

export function RobotDefinitionForm({
  definition,
  steps,
  onSave,
  onCancel,
}: RobotDefinitionFormProps) {
  const t = useTranslate();
  const isEdit = !!definition;
  const [processNames, setProcessNames] = useState<string[]>([]);
  const [robotJsAvailable, setRobotJsAvailable] = useState<boolean | null>(null);
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState<RobotFormState>({
    key: definition?.key ?? "",
    display_name_ar: definition?.display_name_ar ?? "",
    process_name: definition?.process_name ?? "",
    step_key: definition?.step_key ?? steps[0]?.step_key ?? "",
    action: definition?.action ?? "",
    account_key: definition?.account_key ?? "",
    is_active: definition?.is_active ?? true,
  });

  useEffect(() => {
    let cancelled = false;
    checkRobotJs()
      .then((check) => {
        if (!cancelled) {
          setRobotJsAvailable(true);
          setProcessNames(check.names);
        }
      })
      .catch(() => {
        if (!cancelled) setRobotJsAvailable(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleChange = (field: string, value: string): void => {
    setForm((prev) => ({ ...prev, [field]: value }));
    setErrors((prev) => ({ ...prev, [field]: undefined }));
  };

  const handleSubmit = async (e: React.FormEvent): Promise<void> => {
    e.preventDefault();
    setErrors({});
    setSubmitting(true);
    try {
      if (isEdit) {
        const patch: RobotDefinitionPatch = {};
        if (form.display_name_ar !== definition?.display_name_ar) patch.display_name_ar = form.display_name_ar;
        if (form.process_name !== definition?.process_name) patch.process_name = form.process_name;
        if (form.is_active !== definition?.is_active) patch.is_active = form.is_active;
        if (Object.keys(patch).length === 0) {
          onSave(definition);
          return;
        }
        const { data } = await apiFetch<RobotDefinitionOut>(
          `/admin/robot-definitions/${form.key}`,
          { method: "PATCH", body: JSON.stringify(patch), headers: { "Content-Type": "application/json" } },
        );
        onSave(data);
      } else {
        const { data } = await apiFetch<RobotDefinitionOut>(
          "/admin/robot-definitions",
          { method: "POST", body: JSON.stringify(form), headers: { "Content-Type": "application/json" } },
        );
        onSave(data);
      }
    } catch (cause) {
      setSubmitting(false);
      if (cause instanceof ApiError) {
        const message = cause.status === 409 ? t("robot.manage.error.duplicate") : cause.message;
        setErrors({ _form: message });
      } else if (cause instanceof Error) {
        setErrors({ _form: cause.message });
      } else {
        setErrors({ _form: t("robot.manage.error.generic") });
      }
      return;
    }
    setSubmitting(false);
  };

  return (
    <div className="rounded-xl border border-line bg-surface p-6">
      <div className="flex items-center justify-between mb-4">
        <Link
          href="/admin/robots"
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink hover:bg-canvas"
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
          aria-label={t("app.closeMenu")}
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
          onToggleIsActive={() => {
            setForm((prev) => ({ ...prev, is_active: !prev.is_active }));
            setErrors((prev) => ({ ...prev, is_active: undefined }));
          }}
        />
        {errors._form && (
          <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-ink">
            {errors._form}
          </p>
        )}
        <RobotDefinitionFormActions
          submitting={submitting}
          onCancel={onCancel}
        />
      </form>
    </div>
  );
}
