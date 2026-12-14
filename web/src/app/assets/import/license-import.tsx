"use client";

import { useTranslate } from "@refinedev/core";
import { ArrowRight, CircleCheck, Download, FileSpreadsheet, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, Field, Notice } from "@/components/ui/form-bits";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { takePickedFile } from "@/lib/evidence";
import { IMPORT_ACCEPT, importFileIssue } from "@/lib/license-import";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";
import { MAX_IMPORT_BYTES } from "@/schemas/forms";
import type { ImportResult } from "@/types";

import { CountTiles, ImportPreviewView } from "./import-preview";
import { useLicenseImport, type ImportProblem, type LicenseImportState } from "./use-license-import";

const MB = 1024 * 1024;

/** Excel import: template → upload → preview → commit. Needs `imports:create`. */
export function LicenseImport() {
  const t = useTranslate();
  const { user } = useAuth();
  const state = useLicenseImport();
  if (!can(user?.permissions, "imports", "create")) return <NoPermissionState />;

  return (
    <section>
      <Link href="/assets" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowRight className="size-4" aria-hidden />
        {t("intake.back")}
      </Link>
      <header className="mb-6 mt-2">
        <h1 className="text-2xl font-bold">{t("licenseImport.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("licenseImport.subtitle")}</p>
      </header>
      {state.problem && (
        <div className="mb-4">
          <Notice tone="danger">{problemText(state.problem, t)}</Notice>
        </div>
      )}
      {state.result && <ResultView result={state.result} onAnother={state.restart} />}
      {!state.result && state.preview && <ImportPreviewView preview={state.preview} pending={state.pending} onCommit={() => void state.commit()} onRestart={state.restart} />}
      {!state.result && !state.preview && <PickFile state={state} />}
    </section>
  );
}

/** 409 and 410 get their own sentence (upload again); other failures keep the API's message. */
function problemText(problem: ImportProblem, t: (key: string) => string): string {
  if (problem.kind === "changed") return t("licenseImport.changed");
  if (problem.kind === "expired") return t("licenseImport.expired");
  return problem.message || t("app.error");
}

function PickFile({ state }: { state: LicenseImportState }) {
  const t = useTranslate();
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const pick = (picked: File | null): void => {
    const issue = picked ? importFileIssue(picked) : null;
    setFileError(issue ? t(issue.key, { mb: MAX_IMPORT_BYTES / MB }) : null);
    setFile(issue ? null : picked);
  };
  return (
    <div className="max-w-3xl space-y-4 rounded-xl border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">{t("licenseImport.templateHint")}</p>
        <button type="button" onClick={() => void state.template()} disabled={state.pending} className={BTN_SECONDARY}>
          <Download className="size-4" aria-hidden />
          {t("licenseImport.template")}
        </button>
      </div>
      <Field label={t("licenseImport.file")} error={fileError} hint={t("licenseImport.fileHint", { mb: MAX_IMPORT_BYTES / MB })}>
        <span className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-line px-3 py-3 text-sm text-muted hover:bg-canvas">
          <FileSpreadsheet className="size-4 shrink-0" aria-hidden />
          <span className="truncate">{file?.name ?? t("licenseImport.chooseFile")}</span>
          <input type="file" accept={IMPORT_ACCEPT} className="sr-only" disabled={state.pending} onChange={(e) => pick(takePickedFile(e.target))} />
        </span>
      </Field>
      <div className="flex justify-end">
        <button type="button" onClick={() => file && void state.upload(file)} disabled={state.pending || !file} className={BTN_PRIMARY}>
          {state.pending && <Loader2 className="size-4 animate-spin" aria-hidden />}
          {t("licenseImport.preview")}
        </button>
      </div>
    </div>
  );
}

function ResultView({ result, onAnother }: { result: ImportResult; onAnother: () => void }) {
  const t = useTranslate();
  return (
    <div className="space-y-4 rounded-xl border border-line bg-surface p-5">
      <p className="flex items-center gap-2 text-lg font-semibold text-ok-ink">
        <CircleCheck className="size-5" aria-hidden />
        {t("licenseImport.done")}
      </p>
      <CountTiles counts={result.counts} />
      {result.counts.invalid > 0 && <Notice tone="warning">{t("licenseImport.doneInvalid", { count: result.counts.invalid })}</Notice>}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onAnother} className={BTN_SECONDARY}>
          {t("licenseImport.another")}
        </button>
        <Link href="/assets" className={BTN_PRIMARY}>
          {t("licenseImport.toAssets")}
        </Link>
      </div>
    </div>
  );
}
