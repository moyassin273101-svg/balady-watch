"use client";

import { ApiError, apiFetch, buildQuery, INVALID_INPUT_MESSAGE } from "./api";
import { jsonBody } from "./human-tasks";
import { assetFilters, assetStatusForm, certificateFile, draftConfirmForm, EVIDENCE_TYPES, extractForm } from "@/schemas/forms";
import type {
  AssetDocument, AssetItem, AssetKindOut, AssetStatusOut, ConfirmResult, LicenseDraftOut, SupersedePreview,
} from "@/types";

import type { ManualStatus } from "./asset-status";
import { fieldIssues, firstIssue, type FieldIssue } from "./validation";

/**
 * License intake (docs/features/license-intake.md): a certificate is uploaded and read
 * (POST /licenses/extract creates a draft, no license), a person reviews the fields, and
 * POST /licenses/drafts/{id}/confirm creates the license. The API checks everything again.
 */

export const CERTIFICATE_ACCEPT = EVIDENCE_TYPES.join(",");

/** The message key of a file that cannot be a certificate, or null. */
export function certificateIssue(file: Pick<File, "type" | "size">): FieldIssue | null {
  return firstIssue(certificateFile.safeParse({ type: file.type, size: file.size }));
}

export async function listAssetKinds(): Promise<AssetKindOut[]> {
  return (await apiFetch<AssetKindOut[]>("/asset-kinds")).data;
}

/** POST /licenses/extract. `kind` null lets the model decide. */
export async function extractLicense(branchCode: string, kind: string | null, file: File): Promise<LicenseDraftOut> {
  const fields = extractForm.safeParse({ branch_code: branchCode, kind });
  if (!fields.success || certificateIssue(file)) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const form = new FormData();
  form.append("branch_code", fields.data.branch_code);
  if (fields.data.kind) form.append("kind", fields.data.kind);
  form.append("file", file);
  return (await apiFetch<LicenseDraftOut>("/licenses/extract", { method: "POST", body: form })).data;
}

/** GET /licenses/drafts/{id}: the caller's own draft (a reload during review). */
export async function getDraft(draftId: number): Promise<LicenseDraftOut> {
  return (await apiFetch<LicenseDraftOut>(`/licenses/drafts/${draftId}`)).data;
}

/** The review form as the person edits it (empty text = not given). */
export interface ReviewFields {
  kind: string;
  number: string;
  issue_date: string;
  expiry_date: string;
}
export type CaseAction = "transfer" | "cancel";

export function reviewFieldsOf(draft: LicenseDraftOut): ReviewFields {
  const { kind, number, issue_date, expiry_date } = draft.extracted;
  return { kind, number: number ?? "", issue_date: issue_date ?? "", expiry_date: expiry_date ?? "" };
}

function confirmBody(fields: ReviewFields, caseAction: CaseAction | null) {
  return draftConfirmForm.safeParse({
    kind: fields.kind,
    number: fields.number.trim() === "" ? null : fields.number.trim(),
    issue_date: fields.issue_date === "" ? null : fields.issue_date,
    expiry_date: fields.expiry_date,
    case_action: caseAction,
  });
}

/** The message key of each review field that cannot be sent (empty when all are fine). */
export function reviewIssues(fields: ReviewFields): Record<string, FieldIssue> {
  const parsed = confirmBody(fields, null);
  return parsed.success ? {} : fieldIssues(parsed.error);
}

/** The refusal code of a failed call, or null (docs/features/license-intake.md "Codes"). */
function codeOf(cause: unknown): string | null {
  return cause instanceof ApiError ? cause.code : null;
}

/** `case_decision_required` (409): the confirm must name `case_action` (transfer / cancel). */
export function isCaseDecisionRequired(cause: unknown): boolean {
  return codeOf(cause) === "case_decision_required";
}

/** `draft_expired` (410): the draft is gone; the person uploads the certificate again. */
export function isDraftExpired(cause: unknown): boolean {
  return codeOf(cause) === "draft_expired";
}

/** The saved result of a draft that was already confirmed (a reload, a lost answer), else null. */
export function savedResultOf(draft: LicenseDraftOut | null | undefined): ConfirmResult | null {
  return draft?.confirmed_at ? (draft.result ?? null) : null;
}

/**
 * Must the person decide what happens to the running case before confirming? The API's rule
 * (app/services/supersede.py): the replaced license has an open case and the new expiry
 * date is not later than the old one. ISO dates compare as text.
 */
export function needsCaseDecision(supersedes: SupersedePreview | null | undefined, expiryDate: string): boolean {
  if (!supersedes || supersedes.open_case_id === null || expiryDate === "") return false;
  return expiryDate <= supersedes.expiry_date;
}

/** POST /licenses/drafts/{id}/confirm. */
export async function confirmDraft(draftId: number, fields: ReviewFields, caseAction: CaseAction | null): Promise<ConfirmResult> {
  const body = confirmBody(fields, caseAction);
  if (!body.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  return (await apiFetch<ConfirmResult>(`/licenses/drafts/${draftId}/confirm`, jsonBody(body.data))).data;
}

/** The message key of a status change that cannot be sent, or null. */
export function statusIssue(status: ManualStatus, reason: string): FieldIssue | null {
  // The reason field is hidden for "active" and not sent: what was typed before does not count.
  return firstIssue(assetStatusForm.safeParse({ status, reason: status === "active" ? "" : reason }));
}

/** POST /assets/{id}/status (assets:update): suspended and cancelled need a reason. */
export async function setAssetStatus(assetId: number, status: ManualStatus, reason: string): Promise<AssetStatusOut> {
  const body = assetStatusForm.safeParse({ status, reason: status === "active" ? "" : reason });
  if (!body.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const sent = { status: body.data.status, reason: body.data.status === "active" ? null : body.data.reason };
  return (await apiFetch<AssetStatusOut>(`/assets/${assetId}/status`, jsonBody(sent))).data;
}

/** A document row without its link: links live five minutes and are fetched on click. */
export type DocumentRow = Omit<AssetDocument, "download_url" | "expires_in">;

/** GET /assets/{id}/documents for display: the links are dropped, never kept in state. */
export async function listAssetDocuments(assetId: number): Promise<DocumentRow[]> {
  const { data } = await apiFetch<AssetDocument[]>(`/assets/${assetId}/documents`);
  return data.map((doc) => ({
    id: doc.id, asset_id: doc.asset_id, case_id: doc.case_id, kind: doc.kind, filename: doc.filename,
    content_type: doc.content_type, size: doc.size, uploaded_at: doc.uploaded_at, uploaded_by: doc.uploaded_by,
  }));
}

/** Only http(s) links are opened (a presigned S3 URL); anything else is refused. */
export function isDownloadUrl(url: string): boolean {
  try {
    const { protocol } = new URL(url);
    return protocol === "https:" || protocol === "http:";
  } catch {
    return false;
  }
}

/** A fresh link for one document, asked for at the moment of the click. Null when it is gone. */
export async function freshDownloadUrl(assetId: number, documentId: number): Promise<string | null> {
  const { data } = await apiFetch<AssetDocument[]>(`/assets/${assetId}/documents`);
  const url = data.find((doc) => doc.id === documentId)?.download_url;
  return url !== undefined && isDownloadUrl(url) ? url : null;
}

/** One page of GET /assets (its `limit` allows up to 200) and how many pages are read at most. */
const VERSIONS_PAGE = 200;
const VERSIONS_MAX_PAGES = 5;

/** app/models `VERSIONED_EXCEPT`: licenses of these kinds never replace each other. */
const UNVERSIONED_KINDS: readonly string[] = ["other"];
export function hasVersions(kind: string): boolean {
  return !UNVERSIONED_KINDS.includes(kind);
}

/**
 * Every license of a branch and kind, current and archived, the current one first:
 * GET /assets with `include_archived`. There is no GET /assets/{id}: a license's page finds
 * itself here. For a kind with versions these are the versions of one license. The API
 * orders by expiry date, so the pages are read to the end (at most 1000 rows).
 */
export async function listAssetVersions(branchCode: string, kind: string): Promise<AssetItem[]> {
  const all: AssetItem[] = [];
  for (let page = 0; page < VERSIONS_MAX_PAGES; page += 1) {
    const query = assetFilters.safeParse({
      branch_code: branchCode, kind, include_archived: true, limit: VERSIONS_PAGE, offset: page * VERSIONS_PAGE,
    });
    if (!query.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
    const { data } = await apiFetch<AssetItem[]>(`/assets${buildQuery(query.data)}`);
    all.push(...data);
    if (data.length < VERSIONS_PAGE) break;
  }
  // Current first, then the most recently archived.
  return all.sort((a, b) => (b.superseded_at ?? "9").localeCompare(a.superseded_at ?? "9"));
}
