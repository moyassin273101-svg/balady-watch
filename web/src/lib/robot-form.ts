import { ApiError } from "@/lib/api";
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

export type RobotFormState = {
  key: string;
  display_name_ar: string;
  process_name: string;
  step_key: string;
  action: string;
  account_key: string;
  is_active: boolean;
};

/** Text fields of the form (everything except the is_active toggle). */
export type RobotTextField = Exclude<keyof RobotFormState, "is_active">;

type Translate = (key: string, options?: object) => string;

const REQUIRED_FIELDS: { field: RobotTextField; labelKey: string }[] = [
  { field: "key", labelKey: "robot.manage.form.key" },
  { field: "display_name_ar", labelKey: "robot.manage.form.displayNameAr" },
  { field: "process_name", labelKey: "robot.manage.form.processLabel" },
  { field: "step_key", labelKey: "robot.manage.form.stepKey" },
  { field: "account_key", labelKey: "robot.manage.form.accountKey" },
];

/** Form state for a new robot, or prefilled from the definition being edited. */
export function initialFormState(definition?: RobotDefinitionOut): RobotFormState {
  return {
    key: definition?.key ?? "",
    display_name_ar: definition?.display_name_ar ?? "",
    process_name: definition?.process_name ?? "",
    step_key: definition?.step_key ?? "",
    action: definition?.action ?? "",
    account_key: definition?.account_key ?? "",
    is_active: definition?.is_active ?? true,
  };
}

/** Required-field errors (empty object when the form is valid). */
export function validateForm(form: RobotFormState, t: Translate): FormErrors {
  const errors: FormErrors = {};
  for (const { field, labelKey } of REQUIRED_FIELDS) {
    if (form[field].trim() === "") {
      errors[field] = t("robot.manage.error.required", { field: t(labelKey) });
    }
  }
  return errors;
}

/** POST /admin/robot-definitions body; `action` is sent only when chosen. */
export function buildCreateBody(form: RobotFormState): Record<string, string> {
  const body: Record<string, string> = {
    key: form.key.trim(),
    display_name_ar: form.display_name_ar.trim(),
    process_name: form.process_name.trim(),
    step_key: form.step_key,
    account_key: form.account_key.trim(),
  };
  if (form.action) body.action = form.action;
  return body;
}

/** PATCH body with only the editable fields that changed (empty when nothing changed). */
export function buildPatch(form: RobotFormState, definition: RobotDefinitionOut): RobotDefinitionPatch {
  const patch: RobotDefinitionPatch = {};
  const name = form.display_name_ar.trim();
  const process = form.process_name.trim();
  if (name !== definition.display_name_ar) patch.display_name_ar = name;
  if (process !== definition.process_name) patch.process_name = process;
  if (form.is_active !== definition.is_active) patch.is_active = form.is_active;
  return patch;
}

/**
 * Map a failed save to form errors. A 409 on create is most likely a taken key, so the hint
 * goes under the key field; on edit the key is read-only, so the server detail stays form-level.
 */
export function errorsFromSave(cause: unknown, isEdit: boolean, t: Translate): FormErrors {
  if (cause instanceof ApiError) {
    if (cause.status === 409 && !isEdit) {
      return { key: t("robot.manage.error.duplicate"), _form: cause.message };
    }
    return { _form: cause.message };
  }
  return { _form: t("robot.manage.error.generic") };
}
