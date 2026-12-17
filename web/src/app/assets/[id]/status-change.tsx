"use client";

import { useTranslate } from "@refinedev/core";
import { Loader2, Save } from "lucide-react";
import { useState } from "react";

import { BTN_PRIMARY, Field, INPUT, Notice } from "@/components/ui/form-bits";
import { MANUAL_STATUSES, type ManualStatus } from "@/lib/asset-status";
import { setAssetStatus, statusIssue } from "@/lib/license-intake";
import { MAX_STATUS_REASON } from "@/schemas/forms";
import type { AssetItem, AssetStatusOut } from "@/types";

import { StatusPreviewPanel } from "./status-preview";

/**
 * Record that the authority suspended or cancelled the license, or that it is active again
 * (`assets:update`; the API refuses anyone else). A reason is required to suspend or cancel.
 * Under the form, what saving would do (GET /assets/{id}/status-preview); the server's refusal
 * on save (e.g. a 422) is shown as it wrote it.
 */
export function StatusChange({ asset, onChanged }: { asset: AssetItem; onChanged: (result: AssetStatusOut) => void }) {
  const t = useTranslate();
  const options = MANUAL_STATUSES.filter((status) => status !== asset.status);
  const [status, setStatus] = useState<ManualStatus>(options[0]);
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const issue = statusIssue(status, reason);
  const needsReason = status !== "active";

  const save = async (): Promise<void> => {
    setPending(true);
    setError(null);
    try {
      onChanged(await setAssetStatus(asset.id, status, reason));
    } catch (cause) {
      setError(cause instanceof Error && cause.message ? cause.message : t("app.error"));
    } finally {
      setPending(false);
    }
  };

  return (
    <section className="space-y-3 rounded-xl border border-line bg-surface p-4">
      <h2 className="text-base font-semibold">{t("assetStatus.title")}</h2>
      <Field label={t("assetStatus.newStatus")}>
        <select value={status} onChange={(e) => setStatus(e.target.value as ManualStatus)} className={INPUT} disabled={pending}>
          {options.map((value) => (
            <option key={value} value={value}>
              {t(`assetStatus.set.${value}`)}
            </option>
          ))}
        </select>
      </Field>
      {needsReason && (
        <Field label={t("assetStatus.reason")} error={issue && reason !== "" ? t(issue.key, { max: MAX_STATUS_REASON }) : null} hint={reason === "" ? t("assetStatus.reasonRequired") : undefined}>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} required className={INPUT} disabled={pending} />
        </Field>
      )}
      {needsReason && <Notice tone="warning">{t("assetStatus.alertNote")}</Notice>}
      <StatusPreviewPanel assetId={asset.id} current={asset.status} chosen={status} />
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="flex justify-end">
        <button type="button" onClick={() => void save()} disabled={pending || issue !== null} className={BTN_PRIMARY}>
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Save className="size-4" aria-hidden />}
          {t("assetStatus.save")}
        </button>
      </div>
    </section>
  );
}
