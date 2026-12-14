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
  return firstIssue(assetStatusForm.safeParse({ status, reason }));
}

/** POST /assets/{id}/status (assets:update): suspended and cancelled need a reason. */
export async function setAssetStatus(assetId: number, status: ManualStatus, reason: string): Promise<AssetStatusOut> {
  const body = assetStatusForm.safeParse({ status, reason });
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

/** How many versions of one license are read (current and archived). */
const VERSIONS_LIMIT = 100;

/**
 * Every version of a branch's license of one kind, the current one first: GET /assets with
 * `include_archived`. There is no GET /assets/{id}: a license's page finds itself here.
 */
export async function listAssetVersions(branchCode: string, kind: string): Promise<AssetItem[]> {
  const query = assetFilters.safeParse({ branch_code: branchCode, kind, include_archived: true, limit: VERSIONS_LIMIT });
  if (!query.success) throw new ApiError(422, INVALID_INPUT_MESSAGE);
  const { data } = await apiFetch<AssetItem[]>(`/assets${buildQuery(query.data)}`);
  // Current first, then the most recently archived.
  return [...data].sort((a, b) => (a.superseded_at ?? "9").localeCompare(b.superseded_at ?? "9") * -1);
}
