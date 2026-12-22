"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2 } from "lucide-react";
import type { FormEvent } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, Field, INPUT, Notice } from "@/components/ui/form-bits";
import type { ClientForm, FormErrors } from "@/lib/robot-clients";

import { ActionsField, DaysField } from "./client-fields";

interface RobotClientFormProps {
  form: ClientForm;
  errors: FormErrors;
  pending: boolean;
  error: string | null;
  onChange: (form: ClientForm) => void;
  onSubmit: () => void;
  onCancel: () => void;
}

/** «إضافة توكن روبوت»: key, Arabic name, actions (the API's allowed values) and validity. */
export function RobotClientForm({ form, errors, pending, error, onChange, onSubmit, onCancel }: RobotClientFormProps) {
  const t = useTranslate();
  const message = (key: string | undefined) => (key ? t(key) : null);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4 rounded-xl border border-line bg-surface p-5">
      <h2 className="text-base font-semibold">{t("robotClients.form.title")}</h2>
      <div className="grid gap-4 md:grid-cols-2">
        <Field label={t("robotClients.form.key")} hint={t("robotClients.form.keyHint")} error={message(errors.key)}>
          <input
            dir="ltr"
            autoComplete="off"
            spellCheck={false}
            maxLength={64}
            className={`${INPUT} font-mono`}
            value={form.key}
            disabled={pending}
            onChange={(event) => onChange({ ...form, key: event.target.value })}
          />
        </Field>
        <Field label={t("robotClients.form.name")} error={message(errors.display_name_ar)}>
          <input
            autoComplete="off"
            maxLength={200}
            className={INPUT}
            value={form.display_name_ar}
            disabled={pending}
            onChange={(event) => onChange({ ...form, display_name_ar: event.target.value })}
          />
        </Field>
      </div>
      <ActionsField value={form.actions} error={errors.actions} disabled={pending} onChange={(actions) => onChange({ ...form, actions })} />
      <DaysField value={form.days} error={errors.days} disabled={pending} onChange={(days) => onChange({ ...form, days })} />
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onCancel} disabled={pending} className={BTN_SECONDARY}>
          {t("robotClients.form.cancel")}
        </button>
        <button type="submit" disabled={pending} className={BTN_PRIMARY}>
          {pending && <Loader2 className="size-4 animate-spin" aria-hidden />}
          {t("robotClients.form.save")}
        </button>
      </div>
    </form>
  );
}
