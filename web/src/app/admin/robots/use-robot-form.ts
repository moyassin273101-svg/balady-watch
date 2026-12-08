import { useCallback, useState } from "react";

import { apiFetch, ApiError } from "@/lib/api";
import type { RobotDefinitionOut, RobotDefinitionPatch } from "@/types";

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

const REQUIRED_FIELDS: { field: keyof RobotFormState; label: string }[] = [
  { field: "key", label: "المفتاح" },
  { field: "display_name_ar", label: "الاسم العربي" },
  { field: "process_name", label: "اسم العملية" },
  { field: "step_key", label: "الخطوة" },
  { field: "account_key", label: "مفتاح الحساب" },
];

export function useRobotForm(
  definition: RobotDefinitionOut | undefined,
  onSave: (definition: RobotDefinitionOut) => void,
  t: (key: string, options?: object) => string,
) {
  const [form, setForm] = useState<RobotFormState>({
    key: definition?.key ?? "",
    display_name_ar: definition?.display_name_ar ?? "",
    process_name: definition?.process_name ?? "",
    step_key: definition?.step_key ?? "",
    action: definition?.action ?? "",
    account_key: definition?.account_key ?? "",
    is_active: definition?.is_active ?? true,
  });
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const isEdit = !!definition;

  const validate = (): boolean => {
    const next: Record<string, string | undefined> = {};
    let ok = true;
    for (const { field, label } of REQUIRED_FIELDS) {
      if (!form[field]) {
        next[field] = `الحقل "${label}" مطلوب.`;
        ok = false;
      }
    }
    setErrors(next as FormErrors);
    return ok;
  };

  const handleChange = useCallback(
    (field: string, value: string): void => {
      setForm((prev) => ({ ...prev, [field]: value }));
      setErrors((prev) => ({ ...prev, [field]: undefined }));
    },
    [],
  );

  const handleSubmit = useCallback(
    async (e: React.FormEvent): Promise<void> => {
      e.preventDefault();
      if (!validate()) {
        setSubmitting(false);
        return;
      }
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
          const body: Record<string, unknown> = {
            key: form.key,
            display_name_ar: form.display_name_ar,
            process_name: form.process_name,
            step_key: form.step_key,
            account_key: form.account_key,
          };
          if (form.action) body.action = form.action;
          const { data } = await apiFetch<RobotDefinitionOut>(
            "/admin/robot-definitions",
            { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } },
          );
          onSave(data);
        }
      } catch (cause) {
        setSubmitting(false);
        if (cause instanceof ApiError) {
          if (cause.status === 409) {
            setErrors({ key: t("robot.manage.error.duplicate"), _form: cause.message });
          } else {
            setErrors({ _form: cause.message });
          }
        } else if (cause instanceof Error) {
          setErrors({ _form: cause.message });
        } else {
          setErrors({ _form: t("robot.manage.error.generic") });
        }
        return;
      }
      setSubmitting(false);
    },
    [definition, isEdit, form, onSave, t],
  );

  return {
    form,
    errors,
    submitting,
    isEdit,
    handleChange,
    handleSubmit,
    setForm,
    setErrors,
  };
}
