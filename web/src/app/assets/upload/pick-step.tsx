"use client";

import { useList, useTranslate } from "@refinedev/core";
import { FileUp, Loader2, ScanText } from "lucide-react";
import { useState } from "react";

import { BTN_PRIMARY, Field, INPUT } from "@/components/ui/form-bits";
import { useLoad } from "@/hooks/use-load";
import { takePickedFile } from "@/lib/evidence";
import { CERTIFICATE_ACCEPT, certificateIssue, listAssetKinds } from "@/lib/license-intake";
import { MAX_CERTIFICATE_BYTES } from "@/schemas/forms";
import type { BranchOut } from "@/types";

const MB = 1024 * 1024;

interface PickStepProps {
  pending: boolean;
  onExtract: (branch: string, kind: string | null, file: File) => Promise<void>;
}

/** Step 1: the branch (only branches in the user's scope are listed), the kind and the file. */
export function PickStep({ pending, onExtract }: PickStepProps) {
  const t = useTranslate();
  const branches = useList<BranchOut>({ resource: "branches", pagination: { mode: "off" } });
  const kinds = useLoad(listAssetKinds, "asset-kinds");
  const [branch, setBranch] = useState("");
  const [kind, setKind] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);

  const pick = (picked: File | null): void => {
    const issue = picked ? certificateIssue(picked) : null;
    setFileError(issue ? t(issue.key, { mb: MAX_CERTIFICATE_BYTES / MB }) : null);
    setFile(issue ? null : picked);
  };
  const submit = (): void => {
    setTouched(true);
    if (branch !== "" && file) void onExtract(branch, kind === "" ? null : kind, file);
  };

  return (
    <div className="space-y-4 rounded-xl border border-line bg-surface p-5">
      <Field label={t("intake.branch")} error={touched && branch === "" ? t("intake.branchRequired") : null} hint={t("intake.branchHint")}>
        <select value={branch} onChange={(e) => setBranch(e.target.value)} className={INPUT} disabled={pending}>
          <option value="">{t("intake.chooseBranch")}</option>
          {branches.result.data.map((b) => (
            <option key={b.code} value={b.code}>
              {b.name} ({b.code})
            </option>
          ))}
        </select>
      </Field>
      <Field label={t("intake.kind")} hint={t("intake.kindHint")}>
        <select value={kind} onChange={(e) => setKind(e.target.value)} className={INPUT} disabled={pending}>
          <option value="">{t("intake.kindAuto")}</option>
          {(kinds.data ?? []).map((k) => (
            <option key={k.key} value={k.key}>
              {k.label_ar}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t("intake.file")} error={fileError ?? (touched && !file ? t("intake.fileRequired") : null)} hint={t("intake.fileHint", { mb: MAX_CERTIFICATE_BYTES / MB })}>
        <span className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-line px-3 py-3 text-sm text-muted hover:bg-canvas">
          <FileUp className="size-4 shrink-0" aria-hidden />
          <span className="truncate">{file?.name ?? t("intake.chooseFile")}</span>
          <input type="file" accept={CERTIFICATE_ACCEPT} className="sr-only" disabled={pending} onChange={(e) => pick(takePickedFile(e.target))} />
        </span>
      </Field>
      <div className="flex flex-wrap items-center justify-end gap-3">
        {pending && <p role="status" className="text-sm text-muted">{t("intake.reading")}</p>}
        <button type="button" onClick={submit} disabled={pending} className={BTN_PRIMARY}>
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <ScanText className="size-4" aria-hidden />}
          {t("intake.read")}
        </button>
      </div>
    </div>
  );
}
