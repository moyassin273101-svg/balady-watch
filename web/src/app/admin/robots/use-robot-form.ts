import { useCallback, useState } from "react";

import { apiFetch } from "@/lib/api";
import {
  buildCreateBody,
  buildPatch,
  errorsFromSave,
  initialFormState,
  needsAction,
  validateForm,
  type FormErrors,
  type RobotFormState,
  type RobotTextField,
} from "@/lib/robot-form";
import type { RobotDefinitionOut, RobotStepOut } from "@/types";

export type { FormErrors } from "@/lib/robot-form";

const JSON_HEADERS = { "Content-Type": "application/json" };

/** Send the create or edit request; resolves to the saved definition (no request when unchanged). */
async function saveDefinition(
  form: RobotFormState,
  definition: RobotDefinitionOut | undefined,
): Promise<RobotDefinitionOut> {
  if (!definition) {
    const body = JSON.stringify(buildCreateBody(form));
    const { data } = await apiFetch<RobotDefinitionOut>("/admin/robot-definitions", {
      method: "POST",
      body,
      headers: JSON_HEADERS,
    });
    return data;
  }
  const patch = buildPatch(form, definition);
  if (Object.keys(patch).length === 0) return definition;
  const { data } = await apiFetch<RobotDefinitionOut>(
    `/admin/robot-definitions/${encodeURIComponent(definition.key)}`,
    { method: "PATCH", body: JSON.stringify(patch), headers: JSON_HEADERS },
  );
  return data;
}

export function useRobotForm(
  definition: RobotDefinitionOut | undefined,
  onSave: (definition: RobotDefinitionOut) => void,
  t: (key: string, options?: object) => string,
  steps: RobotStepOut[] = [],
) {
  const [form, setForm] = useState<RobotFormState>(() => initialFormState(definition));
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const isEdit = !!definition;

  const handleChange = useCallback((field: RobotTextField, value: string): void => {
    setForm((prev) => ({ ...prev, [field]: value }));
    setErrors((prev) => ({ ...prev, [field]: undefined }));
  }, []);

  const toggleIsActive = useCallback((): void => {
    setForm((prev) => ({ ...prev, is_active: !prev.is_active }));
  }, []);

  const handleSubmit = useCallback(
    async (e: React.FormEvent): Promise<void> => {
      e.preventDefault();
      const invalid = validateForm(form, t, definition);
      setErrors(invalid);
      if (Object.keys(invalid).length > 0) return;
      setSubmitting(true);
      let saved: RobotDefinitionOut;
      try {
        saved = await saveDefinition(form, definition);
      } catch (cause) {
        setErrors(errorsFromSave(cause, isEdit, t, needsAction(form, steps)));
        setSubmitting(false);
        return;
      }
      // onSave closes (unmounts) the form, so no state update after it.
      onSave(saved);
    },
    [definition, isEdit, form, onSave, t, steps],
  );

  return { form, errors, submitting, isEdit, handleChange, handleSubmit, toggleIsActive };
}
