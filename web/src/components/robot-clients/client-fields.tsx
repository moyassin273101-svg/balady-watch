"use client";

import { useTranslate } from "@refinedev/core";

import { Field, INPUT } from "@/components/ui/form-bits";
import { CLIENT_ACTIONS, MAX_DAYS, toggleAction } from "@/lib/robot-clients";

/** «المدة بالأيام»: 1 to the API's maximum; `error` is an i18n key. Used by create and rotate. */
export function DaysField({ value, error, disabled, onChange }: { value: string; error: string | null | undefined; disabled: boolean; onChange: (value: string) => void }) {
  const t = useTranslate();
  return (
    <div className="max-w-48">
      <Field label={t("robotClients.form.days")} hint={t("robotClients.form.daysHint", { max: MAX_DAYS })} error={error ? t(error) : null}>
        <input
          type="number"
          inputMode="numeric"
          min={1}
          max={MAX_DAYS}
          dir="ltr"
          className={INPUT}
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
        />
      </Field>
    </div>
  );
}

/** «الأفعال»: one checkbox per action the API allows (generated contract). */
export function ActionsField({ value, error, disabled, onChange }: { value: string[]; error: string | undefined; disabled: boolean; onChange: (value: string[]) => void }) {
  const t = useTranslate();
  return (
    <fieldset className="text-sm">
      <legend className="mb-1 font-medium">{t("robotClients.form.actions")}</legend>
      <p className="mb-2 text-xs text-muted">{t("robotClients.form.actionsHint")}</p>
      <div className="flex flex-wrap gap-4">
        {CLIENT_ACTIONS.map((action) => (
          <label key={action} className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              className="size-4 accent-brand"
              checked={value.includes(action)}
              disabled={disabled}
              onChange={(event) => onChange(toggleAction(value, action, event.target.checked))}
            />
            {t(`robotClients.actions.${action}`)}
            <span className="font-mono text-xs text-muted" dir="ltr">
              {action}
            </span>
          </label>
        ))}
      </div>
      {error && (
        <p role="alert" className="mt-1 text-xs text-danger-ink">
          {t(error)}
        </p>
      )}
    </fieldset>
  );
}
