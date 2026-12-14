"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import {
  confirmDraft, extractLicense, getDraft, needsCaseDecision, reviewFieldsOf, reviewIssues,
  type CaseAction, type ReviewFields,
} from "@/lib/license-intake";
import type { ConfirmResult, LicenseDraftOut } from "@/types";

export const UPLOAD_PAGE = "/assets/upload";

export interface UploadFailure {
  message: string;
  /** 410: the draft expired, the person starts again. */
  expired: boolean;
}

function failureOf(cause: unknown): UploadFailure {
  const message = cause instanceof Error ? cause.message : "";
  return { message, expired: cause instanceof ApiError && cause.status === 410 };
}

/** The 409 of a confirm that needs `case_action`: the replaced license has a running case. */
function isCaseDecision409(cause: unknown, draft: LicenseDraftOut, sent: CaseAction | null): boolean {
  return cause instanceof ApiError && cause.status === 409 && sent === null && (draft.supersedes?.open_case_id ?? null) !== null;
}

type ConfirmOutcome =
  | { kind: "saved"; result: ConfirmResult }
  | { kind: "ask"; detail: string }
  | { kind: "failed"; failure: UploadFailure };

/**
 * Confirm a draft. The case question («نقل الحالة أو إلغاؤها») is asked before sending when
 * the dates already call for it, and again if the API answers 409 without a choice.
 */
async function runConfirm(draft: LicenseDraftOut, fields: ReviewFields, caseAction: CaseAction | null): Promise<ConfirmOutcome> {
  if (caseAction === null && needsCaseDecision(draft.supersedes, fields.expiry_date)) return { kind: "ask", detail: "" };
  try {
    return { kind: "saved", result: await confirmDraft(draft.draft_id, fields, caseAction) };
  } catch (cause) {
    const failure = failureOf(cause);
    return isCaseDecision409(cause, draft, caseAction) ? { kind: "ask", detail: failure.message } : { kind: "failed", failure };
  }
}

/**
 * The draft under review and what went wrong last. `?draft=` in the address reopens a draft
 * after a reload (404 someone else's, 410 expired).
 */
function useDraftOnScreen(draftId: number | null) {
  const router = useRouter();
  const [draft, setDraft] = useState<LicenseDraftOut | null>(null);
  const [fields, setFields] = useState<ReviewFields | null>(null);
  const [pending, setPending] = useState(draftId !== null);
  const [failure, setFailure] = useState<UploadFailure | null>(null);
  // The draft on screen: the address gets its id after an upload, which must not read it again.
  const shownId = useRef<number | null>(null);

  const show = useCallback((next: LicenseDraftOut | null): void => {
    shownId.current = next?.draft_id ?? null;
    setDraft(next);
    setFields(next ? reviewFieldsOf(next) : null);
  }, []);
  // A draft that is gone (404, 410) leaves the address; any other failure keeps it, so a
  // reload tries again and a draft that still exists is not lost.
  const failedToOpen = useCallback((cause: unknown): void => {
    setFailure(failureOf(cause));
    const status = cause instanceof ApiError ? cause.status : 0;
    if (status === 404 || status === 410) router.replace(UPLOAD_PAGE);
  }, [router]);

  useEffect(() => {
    if (draftId === null || shownId.current === draftId) return;
    let current = true;
    getDraft(draftId)
      .then((found) => current && show(found), (cause: unknown) => current && failedToOpen(cause))
      .finally(() => current && setPending(false));
    return () => {
      current = false;
    };
  }, [draftId, show, failedToOpen]);

  return { draft, fields, setFields, pending, setPending, failure, setFailure, show };
}

/**
 * The certificate upload in three steps: pick (branch, kind, file) → review the draft →
 * done. Nothing is saved before the confirm.
 */
export function useLicenseUpload(draftId: number | null) {
  const router = useRouter();
  const { draft, fields, setFields, pending, setPending, failure, setFailure, show } = useDraftOnScreen(draftId);
  const [result, setResult] = useState<ConfirmResult | null>(null);
  const [askCase, setAskCase] = useState<string | null>(null);

  const restart = (): void => {
    show(null);
    setResult(null);
    setAskCase(null);
    setFailure(null);
    router.replace(UPLOAD_PAGE);
  };

  const extract = async (branch: string, kind: string | null, file: File): Promise<void> => {
    setPending(true);
    setFailure(null);
    try {
      const next = await extractLicense(branch, kind, file);
      show(next);
      router.replace(`${UPLOAD_PAGE}?draft=${next.draft_id}`);
    } catch (cause) {
      setFailure(failureOf(cause));
    } finally {
      setPending(false);
    }
  };

  const confirm = async (caseAction: CaseAction | null): Promise<void> => {
    if (!draft || !fields || Object.keys(reviewIssues(fields)).length > 0) return;
    setPending(true);
    setFailure(null);
    const outcome = await runConfirm(draft, fields, caseAction);
    setPending(false);
    setAskCase(outcome.kind === "ask" ? outcome.detail : null);
    if (outcome.kind === "saved") {
      setResult(outcome.result);
      // The draft is used up: its id leaves the address, so a reload starts a new upload.
      router.replace(UPLOAD_PAGE);
    }
    if (outcome.kind === "failed") {
      // 410: the draft is gone, the person starts again (the message stays on screen).
      if (outcome.failure.expired) restart();
      setFailure(outcome.failure);
    }
  };

  return { draft, fields, setFields, result, pending, failure, askCase, closeCaseQuestion: () => setAskCase(null), extract, confirm, restart };
}

export type LicenseUploadState = ReturnType<typeof useLicenseUpload>;
