/**
 * What a person may type or pick, checked before anything is sent. The API stays the
 * authority: it checks every value again.
 *
 * One source for the limits: the schemas generated from ../openapi.json
 * (./generated/zod.gen.ts, `pnpm run gen:zod`). What the contract does not carry is written
 * here, each with the backend code it mirrors. Messages are i18n keys of i18n/ar.json.
 */
import * as z from "zod";

import {
  zAssetStatusChange,
  zDraftConfirm,
  zGetAssetsAssetsGetQuery,
  zGetCasesCasesGetQuery,
  zGrantCreate,
  zRobotDefinitionCreate,
  zRobotDefinitionPatch,
  zTaskComplete,
  zTaskDecide,
  zTaskLinkResolve,
  zUserCreate,
} from "./generated/zod.gen";

// --- Tasks (api/schemas_tasks.py: TaskComplete, TaskDecide) --------------------------------

/** `note` of TaskComplete and TaskDecide: `Field(max_length=2000)`. */
export const MAX_NOTE_LENGTH = 2000;

const note = zTaskComplete.shape.note.unwrap().unwrap();
/** A mandatory reason; the length limit is the contract's. */
const reason = (message: string) => z.string().min(1, message).pipe(note);

/** "تم التنفيذ": the note is optional. */
export const taskCompleteForm = zTaskComplete;
/** Closing a handed-off task: TaskComplete.note is "mandatory (the reason)". */
export const taskHandoffForm = zTaskComplete.extend({ note: reason("tasks.handoffReasonRequired") });
/** TaskComplete.new_expiry_date: the renewed license's expiry, a calendar day ("YYYY-MM-DD"). */
export const taskNewExpiry = zTaskComplete.shape.new_expiry_date.unwrap().unwrap();
/** Approve: the note is optional. */
export const taskApproveForm = zTaskDecide;
/** Reject: TaskDecide.note is "Required to reject (the reason)". */
export const taskRejectForm = zTaskDecide.extend({ note: reason("tasks.rejectReasonRequired") });

/** The `token` of an email link (TaskLinkResolve: 1 to 200 characters). */
export const taskLinkForm = zTaskLinkResolve;

// --- Evidence (app/services/documents.py) --------------------------------------------------

/** `MAX_BYTES = 10 * 1024 * 1024`. */
export const MAX_EVIDENCE_BYTES = 10 * 1024 * 1024;
/** `sniff()`: PDF, JPEG, PNG and WEBP, decided by the file's first bytes on the server. */
export const EVIDENCE_TYPES = ["application/pdf", "image/jpeg", "image/png", "image/webp"] as const;
/** `PERSON_KINDS`: the kinds a person may upload. */
export const DOCUMENT_KINDS = ["evidence", "lease_contract", "payment_receipt", "other"] as const;

export const evidenceFile = z.object({
  type: z.enum(EVIDENCE_TYPES, "tasks.evidenceType"),
  size: z.number().max(MAX_EVIDENCE_BYTES, "tasks.evidenceSize"),
});

/** The fields sent with the file to POST /documents. */
export const evidenceUpload = z.object({
  case_id: z.int().min(1).max(2147483647),
  kind: z.enum(DOCUMENT_KINDS),
});

// --- Robot definitions (api/schemas_registry.py, app/services/robot_registry.py) ------------

/** `KEY = re.compile(r"^[a-z][a-z0-9_]{1,62}$")`. */
export const ROBOT_KEY = /^[a-z][a-z0-9_]{1,62}$/;

const chosen = (field: z.ZodString) => z.string().trim().min(1, "validation.required").pipe(field);

export const robotCreateForm = zRobotDefinitionCreate.extend({
  key: z.string().min(1, "validation.required").regex(ROBOT_KEY, "validation.robotKey").pipe(zRobotDefinitionCreate.shape.key),
  step_key: chosen(zRobotDefinitionCreate.shape.step_key),
  account_key: chosen(zRobotDefinitionCreate.shape.account_key),
});

export const robotPatchForm = zRobotDefinitionPatch;

// --- Users and roles (api/schemas.py, app/services/users.py); no form yet (P4) -------------

/** `EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s.]+")`, matched against the whole value. */
export const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s.]+$/;

export const userCreateForm = zUserCreate.extend({
  email: z.string().regex(EMAIL, "validation.email").pipe(zUserCreate.shape.email),
});

/** `_scope_id()`: a global grant carries no code; a region or branch grant needs one. */
export const grantCreateForm = zGrantCreate.superRefine((grant, ctx) => {
  const code = grant.scope_code ?? "";
  if (grant.scope_type === "global" && code !== "") {
    ctx.addIssue({ code: "custom", path: ["scope_code"], message: "validation.scopeCodeNotAllowed" });
  }
  if (grant.scope_type !== "global" && code === "") {
    ctx.addIssue({ code: "custom", path: ["scope_code"], message: "validation.scopeCodeRequired" });
  }
});

// --- List filters (api/routers: GET /assets, GET /cases) -----------------------------------

/** `q` of GET /assets: `Query(max_length=100)`. */
export const MAX_SEARCH_LENGTH = 100;
export const assetSearch = zGetAssetsAssetsGetQuery.shape.q;
export const assetFilters = zGetAssetsAssetsGetQuery;
export const caseFilters = zGetCasesCasesGetQuery;

// --- License intake (app/services/intake.py, app/services/licenses.py, api/intake.py) -------

/** intake.py `MAX_BYTES = 20 * 1024 * 1024`; the same four types as evidence (`sniff()`). */
export const MAX_CERTIFICATE_BYTES = 20 * 1024 * 1024;
export const certificateFile = z.object({
  type: z.enum(EVIDENCE_TYPES, "intake.fileType"),
  size: z.number().min(1, "intake.fileEmpty").max(MAX_CERTIFICATE_BYTES, "intake.fileSize"),
});

/** The form fields of POST /licenses/extract: `branch_code` and optional `kind`, 64 characters each. */
export const extractForm = z.object({
  branch_code: z.string().trim().min(1, "intake.branchRequired").max(64),
  kind: z.string().max(64).nullable(),
});

/** licenses.py `YEARS = (2000, 2100)`: outside it the date is a typo or an unconverted Hijri date. */
export const LICENSE_YEARS = [2000, 2100] as const;
const inYears = (value: string): boolean => {
  const year = Number(value.slice(0, 4));
  return year >= LICENSE_YEARS[0] && year <= LICENSE_YEARS[1];
};
const licenseDate = z.iso.date("intake.dateInvalid").refine(inYears, "intake.dateRange");

/**
 * DraftConfirm with the rules of licenses.py `field_problems`: expiry required, both dates
 * inside LICENSE_YEARS, issue not after expiry, number at most `MAX_NUMBER = 64`.
 */
export const draftConfirmForm = zDraftConfirm
  .extend({
    kind: z.string().min(1, "intake.kindRequired").pipe(zDraftConfirm.shape.kind),
    number: z.string().max(64, "intake.numberTooLong").nullable(),
    expiry_date: z.string().min(1, "intake.expiryRequired").pipe(licenseDate),
    issue_date: licenseDate.nullable(),
  })
  .superRefine((value, ctx) => {
    // ISO dates compare as text.
    if (value.issue_date !== null && value.expiry_date !== "" && value.issue_date > value.expiry_date) {
      ctx.addIssue({ code: "custom", path: ["issue_date"], message: "intake.issueAfterExpiry" });
    }
  });

/** asset_status.py `set_status`: a reason is required to suspend or cancel (AssetStatusChange: 500). */
export const MAX_STATUS_REASON = 500;
export const assetStatusForm = zAssetStatusChange
  .extend({ reason: z.string().trim().max(MAX_STATUS_REASON, "assetStatus.reasonTooLong").nullable() })
  .superRefine((value, ctx) => {
    if (value.status !== "active" && (value.reason === null || value.reason === "")) {
      ctx.addIssue({ code: "custom", path: ["reason"], message: "assetStatus.reasonRequired" });
    }
  });

// --- Excel import (app/services/import_file.py) ----------------------------------------------

/** `MAX_BYTES = 5 * 1024 * 1024`; only .xlsx (the API decides by the content, not the name). */
export const MAX_IMPORT_BYTES = 5 * 1024 * 1024;
export const importFile = z.object({
  name: z.string().regex(/\.xlsx$/i, "licenseImport.fileType"),
  size: z.number().min(1, "licenseImport.fileEmpty").max(MAX_IMPORT_BYTES, "licenseImport.fileSize"),
});
