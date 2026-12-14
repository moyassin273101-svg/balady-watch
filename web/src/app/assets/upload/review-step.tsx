"use client";

import { useTranslate } from "@refinedev/core";
import { Check, FileText, Loader2 } from "lucide-react";

import { BTN_PRIMARY, BTN_SECONDARY, Field, INPUT, Notice } from "@/components/ui/form-bits";
import { useLoad } from "@/hooks/use-load";
import { formatDate } from "@/lib/datetime";
import { listAssetKinds, needsCaseDecision, reviewIssues, type ReviewFields } from "@/lib/license-intake";
import { LICENSE_YEARS } from "@/schemas/forms";
import type { LicenseDraftOut, SupersedePreview } from "@/types";

import type { LicenseUploadState } from "./use-license-upload";

type FieldName = keyof ReviewFields;
/** A field the model was not sure of gets an orange frame and a note until the person checks it. */
const UNCERTAIN = "border-escalated bg-escalated-soft/40";

interface ReviewStepProps {
  upload: LicenseUploadState;
  draft: LicenseDraftOut;
  fields: ReviewFields;
}

/** Step 2: the four fields as read, editable; uncertain ones highlighted; the replace notice. */
export function ReviewStep({ upload, draft, fields }: ReviewStepProps) {
  const t = useTranslate();
  const issues = reviewIssues(fields);
  const uncertain = new Set<string>(draft.extracted.uncertain_fields);
  const set = (name: FieldName, value: string): void => upload.setFields({ ...fields, [name]: value });
  const fieldProps = (name: FieldName) => ({
    label: t(`intake.fields.${name}`),
    error: issues[name] ? t(issues[name].key, { min: LICENSE_YEARS[0], max: LICENSE_YEARS[1] }) : null,
    hint: uncertain.has(name) ? <span className="font-medium text-escalated-ink">{t("intake.uncertain")}</span> : undefined,
  });
  const inputClass = (name: FieldName): string => `${INPUT} ${uncertain.has(name) ? UNCERTAIN : ""}`;

  return (
    <div className="space-y-4 rounded-xl border border-line bg-surface p-5">
      <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
        <FileText className="size-4" aria-hidden />
        <span className="truncate font-medium text-ink">{draft.filename}</span>
        <span>• {t("intake.forBranch", { code: draft.branch_code })}</span>
      </p>
      {uncertain.size > 0 && <Notice tone="warning">{t("intake.uncertainNotice")}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field {...fieldProps("kind")}>
          <KindSelect value={fields.kind} onChange={(v) => set("kind", v)} className={inputClass("kind")} />
        </Field>
        <Field {...fieldProps("number")}>
          <input dir="ltr" value={fields.number} onChange={(e) => set("number", e.target.value)} className={inputClass("number")} />
        </Field>
        <Field {...fieldProps("issue_date")}>
          <input type="date" value={fields.issue_date} onChange={(e) => set("issue_date", e.target.value)} className={inputClass("issue_date")} />
        </Field>
        <Field {...fieldProps("expiry_date")}>
          <input type="date" required value={fields.expiry_date} onChange={(e) => set("expiry_date", e.target.value)} className={inputClass("expiry_date")} />
        </Field>
      </div>
      {draft.supersedes && <SupersedeNotice old={draft.supersedes} fields={fields} />}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={upload.restart} disabled={upload.pending} className={BTN_SECONDARY}>
          {t("intake.startOver")}
        </button>
        <button type="button" onClick={() => void upload.confirm(null)} disabled={upload.pending || Object.keys(issues).length > 0} className={BTN_PRIMARY}>
          {upload.pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Check className="size-4" aria-hidden />}
          {t("intake.confirm")}
        </button>
      </div>
    </div>
  );
}

function KindSelect({ value, onChange, className }: { value: string; onChange: (v: string) => void; className: string }) {
  const t = useTranslate();
  const kinds = useLoad(listAssetKinds, "asset-kinds");
  const options = kinds.data ?? [];
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={className}>
      {!options.some((k) => k.key === value) && <option value={value}>{value === "" ? t("intake.chooseKind") : t(`assetKinds.${value}`, value)}</option>}
      {options.map((k) => (
        <option key={k.key} value={k.key}>
          {k.label_ar}
        </option>
      ))}
    </select>
  );
}

/** Old against new (number, expiry) before the person confirms; says what happens to a running case. */
function SupersedeNotice({ old, fields }: { old: SupersedePreview; fields: ReviewFields }) {
  const t = useTranslate();
  const hasCase = old.open_case_id !== null;
  const ask = needsCaseDecision(old, fields.expiry_date);
  return (
    <Notice tone="warning">
      <p className="font-semibold">{t("intake.supersede.title")}</p>
      <p className="mt-1">{t("intake.supersede.body")}</p>
      <dl className="mt-2 grid grid-cols-[auto_1fr_1fr] gap-x-4 gap-y-1 text-ink">
        <dt />
        <dd className="text-xs font-medium text-muted">{t("intake.supersede.current")}</dd>
        <dd className="text-xs font-medium text-muted">{t("intake.supersede.new")}</dd>
        <dt className="text-xs text-muted">{t("intake.fields.number")}</dt>
        <dd dir="ltr" className="text-start font-mono text-xs">{old.number ?? "—"}</dd>
        <dd dir="ltr" className="text-start font-mono text-xs">{fields.number.trim() || "—"}</dd>
        <dt className="text-xs text-muted">{t("intake.fields.expiry_date")}</dt>
        <dd>{formatDate(old.expiry_date)}</dd>
        <dd>{fields.expiry_date ? formatDate(fields.expiry_date) : "—"}</dd>
      </dl>
      {hasCase && <p className="mt-2">{t(ask ? "intake.supersede.caseAsk" : "intake.supersede.caseClose")}</p>}
    </Notice>
  );
}
