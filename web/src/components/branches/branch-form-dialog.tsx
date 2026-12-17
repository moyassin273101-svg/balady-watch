"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2, Save } from "lucide-react";
import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, Field, INPUT, Notice } from "@/components/ui/form-bits";
import { useLoad } from "@/hooks/use-load";
import { regionsById } from "@/lib/branches-api";
import { EMPTY_BRANCH_FORM, formOf, saveBranch, type BranchField, type BranchForm } from "@/lib/branch-forms";
import type { BranchDetail } from "@/types";

import { Modal } from "./modal";

interface BranchFormDialogProps {
  /** The branch to edit; none: a new branch. */
  branch?: BranchDetail;
  onSaved: (branch: BranchDetail) => void;
  onClose: () => void;
}

function useBranchForm(branch: BranchDetail | undefined, onSaved: (saved: BranchDetail) => void) {
  const [form, setForm] = useState<BranchForm>(branch ? formOf(branch) : EMPTY_BRANCH_FORM);
  const [invalid, setInvalid] = useState<BranchField[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const submit = async (): Promise<void> => {
    setPending(true);
    setError(null);
    setInvalid([]);
    try {
      const result = await saveBranch(branch, form);
      setInvalid(result.ok ? [] : result.fields);
      if (result.ok) onSaved(result.branch);
    } catch (cause) {
      // The server's own Arabic message: a taken code (409), no permission (403), a refused value (422).
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setPending(false);
    }
  };
  return { form, setForm, invalid, error, pending, submit };
}

/** «إضافة فرع» / «تعديل الفرع»: the code is typed only when creating and never changes afterwards. */
export function BranchFormDialog({ branch, onSaved, onClose }: BranchFormDialogProps) {
  const t = useTranslate();
  const { form, setForm, invalid, error, pending, submit } = useBranchForm(branch, onSaved);
  const regions = useLoad(regionsById, "regions");
  const set = (field: BranchField) => (event: { target: { value: string } }) => setForm({ ...form, [field]: event.target.value });
  const fieldError = (field: BranchField) => (invalid.includes(field) ? t(`branches.form.invalid.${field}`) : null);
  const choices = [...(regions.data ?? new Map()).entries()].sort((a, b) => a[1].name.localeCompare(b[1].name, "ar"));
  return (
    <Modal titleId="branch-form-title" pending={pending} onClose={onClose}>
      <form onSubmit={(event) => (event.preventDefault(), void submit())} className="space-y-3" noValidate>
        <h2 id="branch-form-title" className="text-lg font-bold">{t(branch ? "branches.form.editTitle" : "branches.form.createTitle")}</h2>
        {error && <Notice tone="danger">{error}</Notice>}
        {branch ? (
          <Field label={t("branches.form.code")} hint={t("branches.form.codeFixed")}>
            <input className={`${INPUT} bg-canvas font-mono`} value={form.code} dir="ltr" readOnly aria-readonly />
          </Field>
        ) : (
          <Field label={t("branches.form.code")} error={fieldError("code")} hint={t("branches.form.codeHint")}>
            <input className={`${INPUT} font-mono`} value={form.code} onChange={set("code")} maxLength={64} dir="ltr" required />
          </Field>
        )}
        <Field label={t("branches.form.name")} error={fieldError("name")}>
          <input className={INPUT} value={form.name} onChange={set("name")} maxLength={200} required />
        </Field>
        <Field label={t("branches.form.city")} error={fieldError("city")}>
          <input className={INPUT} value={form.city} onChange={set("city")} maxLength={200} />
        </Field>
        <Field label={t("branches.form.municipality")} error={fieldError("municipality")}>
          <input className={INPUT} value={form.municipality} onChange={set("municipality")} maxLength={200} />
        </Field>
        <Field label={t("branches.form.region")} error={fieldError("region") ?? (regions.error ? regions.error.message : null)} hint={t("branches.form.regionHint")}>
          <select className={INPUT} value={form.region} onChange={set("region")} disabled={regions.loading}>
            <option value="">{t("branches.form.noRegion")}</option>
            {choices.map(([id, region]) => <option key={id} value={String(id)}>{region.name}</option>)}
          </select>
        </Field>
        <div className="flex flex-wrap items-center justify-end gap-3 pt-2">
          <button type="button" onClick={onClose} disabled={pending} className={BTN_SECONDARY}>{t("branches.form.cancel")}</button>
          <button type="submit" disabled={pending} className={BTN_PRIMARY}>
            {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Save className="size-4" aria-hidden />}
            {t("branches.form.save")}
          </button>
        </div>
      </form>
    </Modal>
  );
}
