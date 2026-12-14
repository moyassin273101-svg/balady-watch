import { describe, expect, it } from "vitest";

import {
  assetFilters,
  assetSearch,
  caseFilters,
  evidenceFile,
  evidenceUpload,
  grantCreateForm,
  MAX_EVIDENCE_BYTES,
  MAX_NOTE_LENGTH,
  MAX_SEARCH_LENGTH,
  robotCreateForm,
  robotPatchForm,
  taskApproveForm,
  taskCompleteForm,
  taskHandoffForm,
  taskLinkForm,
  taskRejectForm,
  userCreateForm,
} from "./forms";
import { zTaskComplete, zTaskDecide } from "./generated/zod.gen";
import { translate } from "@/i18n/provider";
import { fieldIssues, firstIssue } from "@/lib/validation";

const key = (result: Parameters<typeof firstIssue>[0]): string | undefined => firstIssue(result)?.key;

describe("task forms", () => {
  it("MAX_NOTE_LENGTH is the contract's limit of both task bodies", () => {
    for (const schema of [zTaskComplete, zTaskDecide.omit({ decision: true })]) {
      expect(schema.safeParse({ note: "x".repeat(MAX_NOTE_LENGTH) }).success).toBe(true);
      expect(schema.safeParse({ note: "x".repeat(MAX_NOTE_LENGTH + 1) }).success).toBe(false);
    }
  });

  it("complete: the note is optional, and limited", () => {
    expect(taskCompleteForm.safeParse({ note: null, evidence_file_id: 4 }).success).toBe(true);
    expect(taskCompleteForm.safeParse({ note: "تم السداد" }).success).toBe(true);
    expect(key(taskCompleteForm.safeParse({ note: "x".repeat(2001) }))).toBe("validation.tooLong");
    expect(taskCompleteForm.safeParse({ evidence_file_id: 0 }).success).toBe(false);
  });

  it("hand-off: the reason is mandatory", () => {
    expect(taskHandoffForm.safeParse({ note: "راجعت الرخصة" }).success).toBe(true);
    expect(key(taskHandoffForm.safeParse({ note: "" }))).toBe("tasks.handoffReasonRequired");
    expect(taskHandoffForm.safeParse({ note: null }).success).toBe(false);
    expect(key(taskHandoffForm.safeParse({ note: "x".repeat(2001) }))).toBe("validation.tooLong");
  });

  it("approve needs no note; reject needs the reason", () => {
    expect(taskApproveForm.safeParse({ decision: "approve", note: null }).success).toBe(true);
    expect(taskApproveForm.safeParse({ decision: "later" }).success).toBe(false);
    expect(taskRejectForm.safeParse({ decision: "reject", note: "المبلغ غير مطابق" }).success).toBe(true);
    expect(key(taskRejectForm.safeParse({ decision: "reject", note: "" }))).toBe("tasks.rejectReasonRequired");
  });

  it("link token: 1 to 200 characters", () => {
    expect(taskLinkForm.safeParse({ token: "a".repeat(200) }).success).toBe(true);
    expect(taskLinkForm.safeParse({ token: "" }).success).toBe(false);
    expect(taskLinkForm.safeParse({ token: "a".repeat(201) }).success).toBe(false);
  });
});

describe("evidence", () => {
  it.each(["application/pdf", "image/jpeg", "image/png", "image/webp"])("accepts %s up to 10 MB", (type) => {
    expect(evidenceFile.safeParse({ type, size: MAX_EVIDENCE_BYTES }).success).toBe(true);
  });

  it("refuses another type and a larger file, each with its message", () => {
    expect(key(evidenceFile.safeParse({ type: "image/gif", size: 10 }))).toBe("tasks.evidenceType");
    expect(key(evidenceFile.safeParse({ type: "", size: 10 }))).toBe("tasks.evidenceType");
    expect(key(evidenceFile.safeParse({ type: "application/pdf", size: MAX_EVIDENCE_BYTES + 1 }))).toBe("tasks.evidenceSize");
  });

  it("upload fields: a real case id and a kind a person may upload", () => {
    expect(evidenceUpload.safeParse({ case_id: 7, kind: "evidence" }).success).toBe(true);
    expect(evidenceUpload.safeParse({ case_id: 0, kind: "evidence" }).success).toBe(false);
    expect(evidenceUpload.safeParse({ case_id: 7, kind: "license_pdf" }).success).toBe(false);
  });
});

describe("robot definition", () => {
  const valid = { key: "balady_renew", display_name_ar: "تجديد رخصة بلدي", process_name: "Balady.Renew", step_key: "submit", account_key: "balady_main" };

  it("accepts a valid robot, with or without an action", () => {
    expect(robotCreateForm.safeParse(valid).success).toBe(true);
    expect(robotCreateForm.safeParse({ ...valid, action: "check_status" }).success).toBe(true);
  });

  it.each(["Balady", "1robot", "a", "my-robot", "روبوت", "a b", "a".repeat(64)])("refuses the key %s", (bad) => {
    const result = robotCreateForm.safeParse({ ...valid, key: bad });
    expect(result.success ? null : fieldIssues(result.error).key.key).toBe("validation.robotKey");
  });

  it("names each missing field", () => {
    const result = robotCreateForm.safeParse({ ...valid, key: "", display_name_ar: "", step_key: "", account_key: "" });
    expect(result.success).toBe(false);
    if (result.success) return;
    const issues = fieldIssues(result.error);
    expect(Object.keys(issues).sort()).toEqual(["account_key", "display_name_ar", "key", "step_key"]);
    for (const issue of Object.values(issues)) expect(issue.key).toBe("validation.required");
  });

  it("a step or an account of only spaces is missing", () => {
    const result = robotCreateForm.safeParse({ ...valid, step_key: "  ", account_key: " " });
    expect(result.success ? null : Object.keys(fieldIssues(result.error)).sort()).toEqual(["account_key", "step_key"]);
  });

  it("limits the names as the API does", () => {
    const long = robotCreateForm.safeParse({ ...valid, display_name_ar: "ا".repeat(201), process_name: "p".repeat(129) });
    expect(long.success ? null : fieldIssues(long.error)).toEqual({
      display_name_ar: { key: "validation.tooLong", params: { max: 200 } },
      process_name: { key: "validation.tooLong", params: { max: 128 } },
    });
    expect(robotCreateForm.safeParse({ ...valid, action: "pay" }).success).toBe(false);
  });

  it("an edit is checked in what changed", () => {
    expect(robotPatchForm.safeParse({}).success).toBe(true);
    expect(robotPatchForm.safeParse({ is_active: false }).success).toBe(true);
    expect(robotPatchForm.safeParse({ display_name_ar: "" }).success).toBe(false);
    expect(robotPatchForm.safeParse({ process_name: "p".repeat(129) }).success).toBe(false);
  });
});

describe("users and roles (schemas for P4)", () => {
  it("user: an email of the API's shape, 3 to 320 characters", () => {
    expect(userCreateForm.safeParse({ email: "sara@deraah.test", display_name: "سارة" }).success).toBe(true);
    for (const email of ["sara", "sara@deraah", "sara @deraah.test", "a@b.", `${"a".repeat(320)}@b.sa`]) {
      expect(userCreateForm.safeParse({ email }).success, email).toBe(false);
    }
    expect(key(userCreateForm.safeParse({ email: "sara" }))).toBe("validation.email");
    expect(userCreateForm.safeParse({ email: "a@b.sa", display_name: "x".repeat(201) }).success).toBe(false);
  });

  it("grant: a code only for a region or a branch", () => {
    expect(grantCreateForm.safeParse({ role: "admin" }).success).toBe(true);
    expect(grantCreateForm.safeParse({ role: "officer", scope_type: "branch", scope_code: "RYD-001" }).success).toBe(true);
    expect(key(grantCreateForm.safeParse({ role: "officer", scope_type: "branch" }))).toBe("validation.scopeCodeRequired");
    expect(key(grantCreateForm.safeParse({ role: "admin", scope_type: "global", scope_code: "RYD" }))).toBe("validation.scopeCodeNotAllowed");
    expect(grantCreateForm.safeParse({ role: "admin", scope_type: "city" }).success).toBe(false);
    expect(grantCreateForm.safeParse({ role: "r".repeat(65) }).success).toBe(false);
  });
});

describe("list filters", () => {
  it("asset search is limited like the API's q", () => {
    expect(assetSearch.safeParse("x".repeat(MAX_SEARCH_LENGTH)).success).toBe(true);
    expect(assetSearch.safeParse("x".repeat(MAX_SEARCH_LENGTH + 1)).success).toBe(false);
  });

  it("assets: known ranges only", () => {
    expect(assetFilters.safeParse({ kind: "balady", expires_within: 30, limit: 50, offset: 0 }).success).toBe(true);
    expect(assetFilters.safeParse({ expires_within: 4000 }).success).toBe(false);
    expect(assetFilters.safeParse({ limit: 201 }).success).toBe(false);
    expect(assetFilters.safeParse({ branch_code: "b".repeat(65) }).success).toBe(false);
  });

  it("cases: a published state only", () => {
    expect(caseFilters.safeParse({ state: ["escalated"], asset_kind: "balady", limit: 50 }).success).toBe(true);
    expect(caseFilters.safeParse({ state: ["lost"] }).success).toBe(false);
    expect(caseFilters.safeParse({ offset: -1 }).success).toBe(false);
  });
});

describe("messages", () => {
  it("every validation key has Arabic text", () => {
    const keys = ["required", "tooLong", "tooShort", "tooBig", "tooSmall", "format", "invalid", "robotKey", "email", "scopeCodeRequired", "scopeCodeNotAllowed", "searchTooLong"];
    for (const name of keys) {
      const text = translate(`validation.${name}`, { max: 5, min: 2 });
      expect(text, name).toMatch(/[؀-ۿ]/);
      expect(text, name).not.toContain("validation.");
      expect(text, name).not.toContain("{{");
    }
  });
});
