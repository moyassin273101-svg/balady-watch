"use client";

import { useTranslate } from "@refinedev/core";

interface NewExpiryFieldProps {
  value: string;
  /** The first day that may be chosen ("YYYY-MM-DD"). */
  min: string | null;
  /** What is wrong with the value (an i18n key), or null. */
  issue: string | null;
  onChange: (value: string) => void;
}

/**
 * The renewed license's expiry date, asked when a handed-off license download is closed by
 * hand (lib/task-new-expiry.ts). The API checks the date again.
 */
export function NewExpiryField({ value, min, issue, onChange }: NewExpiryFieldProps) {
  const t = useTranslate();
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{t("tasks.newExpiry")}</span>
      <input
        type="date"
        value={value}
        min={min ?? undefined}
        required
        aria-invalid={value !== "" && issue !== null}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-line bg-surface px-3 py-2 text-sm"
      />
      <span className="mt-1 block text-xs text-muted">{t(value === "" || issue === null ? "tasks.newExpiryHint" : issue)}</span>
    </label>
  );
}
