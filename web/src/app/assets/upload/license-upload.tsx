"use client";

import { useTranslate } from "@refinedev/core";
import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { Notice } from "@/components/ui/form-bits";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { LoadingState } from "@/components/ui/screen-state";
import { can } from "@/lib/permissions";
import { useAuth } from "@/providers/auth-provider";

import { CaseDecisionDialog } from "./case-decision-dialog";
import { ConfirmResultView } from "./confirm-result";
import { PickStep } from "./pick-step";
import { ReviewStep } from "./review-step";
import { useLicenseUpload } from "./use-license-upload";

/** Upload a certificate → review what was read → confirm. Needs `assets:create` (the API checks the branch). */
export function LicenseUpload({ draftId }: { draftId: number | null }) {
  const t = useTranslate();
  const { user } = useAuth();
  const upload = useLicenseUpload(draftId);
  if (!can(user?.permissions, "assets", "create")) return <NoPermissionState />;
  const { draft, fields, result, failure } = upload;
  const loadingDraft = upload.pending && draftId !== null && !draft;

  return (
    <section className="mx-auto max-w-3xl">
      <Link href="/assets" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowRight className="size-4" aria-hidden />
        {t("intake.back")}
      </Link>
      <header className="mb-6 mt-2">
        <h1 className="text-2xl font-bold">{t("intake.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("intake.subtitle")}</p>
      </header>
      {failure && !result && (
        <div className="mb-4">
          <Notice tone="danger">{failure.expired ? t("intake.expired") : failure.message || t("app.error")}</Notice>
        </div>
      )}
      {loadingDraft && <LoadingState />}
      {!loadingDraft && result && <ConfirmResultView result={result} onAnother={upload.restart} />}
      {!loadingDraft && !result && draft && fields && <ReviewStep upload={upload} draft={draft} fields={fields} />}
      {!loadingDraft && !result && !draft && <PickStep pending={upload.pending} onExtract={upload.extract} />}
      {upload.askCase !== null && draft && (
        <CaseDecisionDialog
          detail={upload.askCase}
          pending={upload.pending}
          onChoose={(action) => void upload.confirm(action)}
          onClose={upload.closeCaseQuestion}
        />
      )}
    </section>
  );
}
