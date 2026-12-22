import { ApiError } from "@/lib/api";
import { fieldIssues } from "@/lib/validation";
import { robotCreateForm, robotPatchForm } from "@/schemas/forms";
import type { PortalAccountItem, RobotDefinitionOut, RobotDefinitionPatch, RobotStepOut } from "@/types";

export interface FormErrors {
  key?: string;
  display_name_ar?: string;
  process_name?: string;
  step_key?: string;
  account_key?: string;
  action?: string;
  _form?: string;
}

export type RobotFormState = {
  key: string;
  display_name_ar: string;
  process_name: string;
  step_key: string;
  action: string;
  account_key: string;
  is_active: boolean;
};

/** Text fields of the form (everything except the is_active toggle). */
export type RobotTextField = Exclude<keyof RobotFormState, "is_active">;

type Translate = (key: string, options?: object) => string;

const LABELS: Record<string, string> = {
  key: "robot.manage.form.key",
  display_name_ar: "robot.manage.form.displayNameAr",
  process_name: "robot.manage.form.processLabel",
  step_key: "robot.manage.form.stepKey",
  account_key: "robot.manage.form.accountKey",
  action: "robot.manage.form.action",
};

/** Form state for a new robot, or prefilled from the definition being edited. */
export function initialFormState(definition?: RobotDefinitionOut): RobotFormState {
  return {
    key: definition?.key ?? "",
    display_name_ar: definition?.display_name_ar ?? "",
    process_name: definition?.process_name ?? "",
    step_key: definition?.step_key ?? "",
    action: definition?.action ?? "",
    account_key: definition?.account_key ?? "",
    is_active: definition?.is_active ?? true,
  };
}

/**
 * Field errors by the form's Zod schema (empty object when the form is valid): the body that
 * would be sent is checked, so a new robot is checked as a whole and an edit only in what
 * changed.
 */
export function validateForm(form: RobotFormState, t: Translate, definition?: RobotDefinitionOut): FormErrors {
  const parsed = definition
    ? robotPatchForm.safeParse(buildPatch(form, definition))
    : robotCreateForm.safeParse(buildCreateBody(form));
  if (parsed.success) return {};
  const errors: FormErrors = {};
  for (const [field, issue] of Object.entries(fieldIssues(parsed.error))) {
    const label = LABELS[field];
    const name = label ? t(label) : field;
    const text = t(issue.key === "validation.required" ? "robot.manage.error.required" : issue.key, { ...issue.params, field: name });
    errors[(label ? field : "_form") as keyof FormErrors] = text;
  }
  return errors;
}

/**
 * A robot serves a step only on that step's portal (the API refuses a robot on another
 * portal's step with 422). Returns the accounts whose templates have the chosen step when the
 * chosen account's portal is not theirs; null when it is, or while the step or the account
 * is empty. Portals come from GET /admin/portal-accounts; an account missing from that list
 * is compared by its key. Two portals may share a step key, hence a list.
 */
export function stepAccountMismatch(
  form: Pick<RobotFormState, "step_key" | "account_key">,
  steps: Pick<RobotStepOut, "step_key" | "account_key">[],
  accounts: readonly Pick<PortalAccountItem, "key" | "portal">[] = [],
): string[] | null {
  const step = form.step_key.trim();
  const account = form.account_key.trim();
  if (!step || !account) return null;
  const expected = [...new Set(steps.filter((s) => s.step_key === step).map((s) => s.account_key))];
  if (expected.length === 0 || expected.includes(account)) return null;
  const portalOf = new Map(accounts.map((a) => [a.key, a.portal]));
  const chosen = portalOf.get(account);
  const portals = expected.map((key) => portalOf.get(key)).filter((p): p is string => !!p);
  return chosen && portals.includes(chosen) ? null : expected;
}

/** POST /admin/robot-definitions body; `action` is sent only when chosen. */
export function buildCreateBody(form: RobotFormState): Record<string, string> {
  const body: Record<string, string> = {
    key: form.key.trim(),
    display_name_ar: form.display_name_ar.trim(),
    process_name: form.process_name.trim(),
    step_key: form.step_key.trim(),
    account_key: form.account_key.trim(),
  };
  if (form.action) body.action = form.action;
  return body;
}

/** PATCH body with only the editable fields that changed (empty when nothing changed). */
export function buildPatch(form: RobotFormState, definition: RobotDefinitionOut): RobotDefinitionPatch {
  const patch: RobotDefinitionPatch = {};
  const name = form.display_name_ar.trim();
  const process = form.process_name.trim();
  if (name !== definition.display_name_ar) patch.display_name_ar = name;
  if (process !== definition.process_name) patch.process_name = process;
  if (form.is_active !== definition.is_active) patch.is_active = form.is_active;
  return patch;
}

type StepRow = Pick<RobotStepOut, "step_key" | "account_key" | "action">;
type AccountRow = Pick<PortalAccountItem, "key" | "portal">;

/**
 * The chosen step has no default action on the chosen account's portal (or, when that portal
 * is unknown, on any portal that has the step), and none is chosen: the API refuses the robot
 * with 422 («يجب تحديد الإجراء (action) لهذه الخطوة»). Unknown steps (list not loaded) are false.
 */
export function needsAction(
  form: Pick<RobotFormState, "step_key" | "account_key" | "action">,
  steps: readonly StepRow[],
  accounts: readonly AccountRow[] = [],
): boolean {
  const matching = steps.filter((s) => s.step_key === form.step_key.trim());
  const portalOf = new Map(accounts.map((a) => [a.key, a.portal]));
  const chosen = portalOf.get(form.account_key.trim());
  const onPortal = chosen ? matching.filter((s) => portalOf.get(s.account_key) === chosen) : [];
  const rows = onPortal.length > 0 ? onPortal : matching;
  return !form.action && rows.length > 0 && rows.every((s) => !s.action);
}

/** Where a create 422 belongs; only a cause the form can see points at a field. */
export type RefusalField = "action" | "account_key" | "_form";

export function refusalField(
  form: Pick<RobotFormState, "step_key" | "account_key" | "action">,
  steps: readonly StepRow[],
  accounts: readonly AccountRow[] = [],
): RefusalField {
  // The API refuses an unknown account or a step of another portal before a missing action.
  const account = form.account_key.trim();
  const unknownAccount = accounts.length > 0 && !accounts.some((a) => a.key === account);
  if (unknownAccount || stepAccountMismatch(form, [...steps], accounts)) return "account_key";
  return needsAction(form, steps, accounts) ? "action" : "_form";
}

/**
 * Map a failed save to form errors. A 409 on create is most likely a taken key, so the hint
 * goes under the key field; on edit the key is read-only, so the server detail stays form-level.
 * A 422 on create is the API's Arabic detail next to `field` (see `refusalField`); on edit the
 * account and step are read-only, so a 422 stays form-level.
 */
export function errorsFromSave(cause: unknown, isEdit: boolean, t: Translate, field: RefusalField = "_form"): FormErrors {
  if (cause instanceof ApiError) {
    if (cause.status === 409 && !isEdit) {
      return { key: t("robot.manage.error.duplicate"), _form: cause.message };
    }
    if (cause.status === 422 && !isEdit) return { [field]: cause.message };
    return { _form: cause.message };
  }
  return { _form: t("robot.manage.error.generic") };
}

/** Fields whose change can resolve a server refusal shown elsewhere (a 422 under the account or action). */
const LINKED: readonly RobotTextField[] = ["step_key", "account_key", "action"];

/** Errors left after `field` changes: its own, a server message under a linked field, and the form-level one go. */
export function clearedErrors(prev: FormErrors, field: RobotTextField): FormErrors {
  const next: FormErrors = { ...prev, [field]: undefined, _form: undefined };
  if (LINKED.includes(field)) for (const linked of LINKED) next[linked] = undefined;
  return next;
}
