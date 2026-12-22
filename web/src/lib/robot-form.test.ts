import { describe, expect, it, vi } from "vitest";

vi.mock("./oidc", () => ({
  getAccessToken: vi.fn(),
  renewSilently: vi.fn(),
  getUserManager: () => null,
}));

import { ApiError } from "./api";
import {
  buildCreateBody,
  buildPatch,
  clearedErrors,
  errorsFromSave,
  initialFormState,
  needsAction,
  refusalField,
  stepAccountMismatch,
  validateForm,
} from "./robot-form";
import type { RobotDefinitionOut } from "@/types";

const t = (key: string, options?: object): string =>
  options ? `${key}:${JSON.stringify(options)}` : key;

const DEFINITION: RobotDefinitionOut = {
  key: "balady_renewal",
  display_name_ar: "تجديد بلدي",
  process_name: "Balady_License",
  step_key: "submit",
  action: "submit_renewal",
  account_key: "balady_main",
  is_active: true,
  mode: "attended",
  provider: "uipath",
  contract_warning: null,
  last_contract_version: null,
  last_robot_version: null,
};

describe("initialFormState", () => {
  it("is empty and active for a new robot", () => {
    expect(initialFormState()).toEqual({
      key: "",
      display_name_ar: "",
      process_name: "",
      step_key: "",
      action: "",
      account_key: "",
      is_active: true,
    });
  });

  it("is prefilled from the definition being edited", () => {
    const form = initialFormState({ ...DEFINITION, is_active: false });
    expect(form.key).toBe("balady_renewal");
    expect(form.process_name).toBe("Balady_License");
    expect(form.action).toBe("submit_renewal");
    expect(form.is_active).toBe(false);
  });
});

describe("validateForm", () => {
  it("flags every missing required field, blanks included", () => {
    const errors = validateForm({ ...initialFormState(), display_name_ar: "  " }, t);
    expect(Object.keys(errors).sort()).toEqual(
      ["account_key", "display_name_ar", "key", "process_name", "step_key"],
    );
    expect(errors.key).toContain("robot.manage.error.required");
  });

  it("accepts a complete form; action is optional", () => {
    expect(validateForm({ ...initialFormState(DEFINITION), action: "" }, t)).toEqual({});
  });
});

describe("buildCreateBody", () => {
  it("trims text and omits an empty action", () => {
    const body = buildCreateBody({ ...initialFormState(DEFINITION), key: " k1 ", action: "" });
    expect(body.key).toBe("k1");
    expect(body).not.toHaveProperty("action");
  });

  it("sends the chosen action", () => {
    expect(buildCreateBody(initialFormState(DEFINITION)).action).toBe("submit_renewal");
  });
});

describe("buildPatch", () => {
  it("is empty when nothing changed", () => {
    expect(buildPatch(initialFormState(DEFINITION), DEFINITION)).toEqual({});
  });

  it("holds only the changed editable fields", () => {
    const form = { ...initialFormState(DEFINITION), process_name: "Balady_V2", is_active: false };
    expect(buildPatch(form, DEFINITION)).toEqual({ process_name: "Balady_V2", is_active: false });
  });
});

describe("errorsFromSave", () => {
  it("puts a create conflict under the key field", () => {
    const errors = errorsFromSave(new ApiError(409, "مكرر"), false, t);
    expect(errors).toEqual({ key: "robot.manage.error.duplicate", _form: "مكرر" });
  });

  it("keeps an edit conflict form-level (the key is read-only)", () => {
    expect(errorsFromSave(new ApiError(409, "مكرر"), true, t)).toEqual({ _form: "مكرر" });
  });

  it("shows a create 422 next to the field refusalField picked", () => {
    const detail = "هذه الخطوة ليست خطوة روبوت في قالب بوابة هذا الحساب";
    expect(errorsFromSave(new ApiError(422, detail), false, t, "account_key")).toEqual({ account_key: detail });
    const action = "يجب تحديد الإجراء (action) لهذه الخطوة";
    expect(errorsFromSave(new ApiError(422, action), false, t, "action")).toEqual({ action });
  });

  it("keeps a create 422 form-level when no field is known to be the cause", () => {
    expect(errorsFromSave(new ApiError(422, "بيانات غير صالحة"), false, t)).toEqual({ _form: "بيانات غير صالحة" });
  });

  it("keeps an edit 422 form-level: the account and the step are read-only there", () => {
    const detail = "هذه الخطوة ليست خطوة روبوت في قالب بوابة هذا الحساب";
    expect(errorsFromSave(new ApiError(422, detail), true, t)).toEqual({ _form: detail });
  });

  it("shows the server detail for other API errors", () => {
    expect(errorsFromSave(new ApiError(400, "غير صحيح"), false, t)).toEqual({ _form: "غير صحيح" });
  });

  it("falls back to the generic Arabic message for anything else", () => {
    expect(errorsFromSave(new Error("network"), false, t)).toEqual({ _form: "robot.manage.error.generic" });
  });
});

describe("validateForm (Zod schema of the body)", () => {
  const filled = { ...initialFormState(DEFINITION), key: "balady_two" };

  it("accepts a valid new robot and an unchanged edit", () => {
    expect(validateForm(filled, t)).toEqual({});
    expect(validateForm(initialFormState(DEFINITION), t, DEFINITION)).toEqual({});
  });

  it("puts the key rule under the key field", () => {
    expect(validateForm({ ...filled, key: "Balady Renewal" }, t).key).toContain("validation.robotKey");
  });

  it("limits the names of a new robot and of an edit", () => {
    expect(validateForm({ ...filled, display_name_ar: "ا".repeat(201) }, t).display_name_ar).toContain("validation.tooLong");
    const edit = validateForm({ ...initialFormState(DEFINITION), process_name: "p".repeat(129) }, t, DEFINITION);
    expect(edit.process_name).toContain('"max":128');
    expect(validateForm({ ...initialFormState(DEFINITION), display_name_ar: " " }, t, DEFINITION).display_name_ar).toContain("required");
  });
});

describe("needsAction", () => {
  const steps = [
    { step_key: "submit_renewal", account_key: "balady_main", action: "submit_renewal" as const },
    { step_key: "open_request", account_key: "masar_main", action: null },
  ];
  const form = (step_key: string, action = "", account_key = "") => ({ step_key, action, account_key });

  it("is true only for a step without a default action and no action chosen", () => {
    expect(needsAction(form("open_request"), steps)).toBe(true);
    expect(needsAction(form("open_request", "masar_open_request"), steps)).toBe(false);
    expect(needsAction(form("submit_renewal"), steps)).toBe(false);
    expect(needsAction(form("unknown"), steps)).toBe(false);
    expect(needsAction(form("open_request"), [])).toBe(false);
  });

  it("looks at the chosen account's portal when a step key is on more than one portal", () => {
    const shared = [
      { step_key: "pay", account_key: "balady_main", action: "submit_renewal" as const },
      { step_key: "pay", account_key: "masar_main", action: null },
    ];
    const accounts = [
      { key: "balady_main", portal: "balady" },
      { key: "masar_main", portal: "masar" },
      { key: "masar_two", portal: "masar" },
    ];
    expect(needsAction(form("pay", "", "masar_two"), shared, accounts)).toBe(true);
    expect(needsAction(form("pay", "", "balady_main"), shared, accounts)).toBe(false);
    expect(needsAction(form("pay"), shared)).toBe(false);
  });
});

describe("refusalField", () => {
  const steps = [
    { step_key: "submit_renewal", account_key: "balady_main", action: "submit_renewal" as const },
    { step_key: "open_request", account_key: "masar_main", action: null },
  ];
  const accounts = [
    { key: "balady_main", portal: "balady" },
    { key: "masar_main", portal: "masar" },
  ];
  const form = (step_key: string, account_key: string, action = "") => ({ step_key, account_key, action });

  it("points at the action when the step needs one", () => {
    expect(refusalField(form("open_request", "masar_main"), steps, accounts)).toBe("action");
  });

  it("points at the account for a step of another portal or an unknown account", () => {
    expect(refusalField(form("submit_renewal", "masar_main"), steps, accounts)).toBe("account_key");
    expect(refusalField(form("submit_renewal", "gone"), steps, accounts)).toBe("account_key");
  });

  it("points at the account before the action, as the API checks the account first", () => {
    // open_request has no default action on Masar; a Balady account with no action chosen:
    // both causes hold, and the API (robot_registry.py) refuses the account first.
    const balady = form("open_request", "balady_main");
    expect(needsAction(balady, steps, accounts)).toBe(true);
    expect(stepAccountMismatch(balady, steps, accounts)).not.toBeNull();
    expect(refusalField(balady, steps, accounts)).toBe("account_key");
    const unknown = form("open_request", "gone");
    expect(needsAction(unknown, steps, accounts)).toBe(true);
    expect(refusalField(unknown, steps, accounts)).toBe("account_key");
  });

  it("stays form-level when the form cannot see the cause (or the lists have not loaded)", () => {
    expect(refusalField(form("submit_renewal", "balady_main"), steps, accounts)).toBe("_form");
    expect(refusalField(form("submit_renewal", "balady_main"), [], [])).toBe("_form");
  });
});

describe("clearedErrors", () => {
  const server = { account_key: "خطوة بوابة أخرى", action: "يجب تحديد الإجراء", _form: "تعذّر الحفظ", key: "مكرر" };

  it("clears the server messages under the account and the action when the step changes", () => {
    expect(clearedErrors(server, "step_key")).toEqual({ ...server, account_key: undefined, action: undefined, _form: undefined });
  });

  it("clears only the field and the form-level message for an unrelated field", () => {
    expect(clearedErrors(server, "display_name_ar")).toEqual({ ...server, _form: undefined });
  });
});

describe("stepAccountMismatch", () => {
  const steps = [
    { step_key: "submit_renewal", account_key: "balady_main" },
    { step_key: "submit_renewal", account_key: "cd_main" },
    { step_key: "verify_payment", account_key: "balady_main" },
  ];

  it("is null when the account is the step's portal account (either portal sharing the key)", () => {
    expect(stepAccountMismatch({ step_key: "submit_renewal", account_key: "balady_main" }, steps)).toBeNull();
    expect(stepAccountMismatch({ step_key: "submit_renewal", account_key: " cd_main " }, steps)).toBeNull();
  });

  it("lists the step's accounts when the account entered is another portal's", () => {
    expect(stepAccountMismatch({ step_key: "verify_payment", account_key: "cd_main" }, steps)).toEqual(["balady_main"]);
    expect(stepAccountMismatch({ step_key: "submit_renewal", account_key: "masar_main" }, steps)).toEqual(["balady_main", "cd_main"]);
  });

  it("compares by the chosen account's portal when the accounts list has the portals", () => {
    const accounts = [
      { key: "balady_main", portal: "balady" },
      { key: "balady_east", portal: "balady" },
      { key: "masar_main", portal: "masar" },
    ];
    // Another account on the step's portal: no warning.
    expect(stepAccountMismatch({ step_key: "verify_payment", account_key: "balady_east" }, steps, accounts)).toBeNull();
    // An account on another portal: the step's accounts.
    expect(stepAccountMismatch({ step_key: "verify_payment", account_key: "masar_main" }, steps, accounts)).toEqual(["balady_main"]);
    // The chosen account missing from the list: compared by its key.
    expect(stepAccountMismatch({ step_key: "verify_payment", account_key: "gone" }, steps, accounts)).toEqual(["balady_main"]);
  });

  it("says nothing while the step or the account is empty, or for a step it does not know", () => {
    expect(stepAccountMismatch({ step_key: "", account_key: "cd_main" }, steps)).toBeNull();
    expect(stepAccountMismatch({ step_key: "verify_payment", account_key: "  " }, steps)).toBeNull();
    expect(stepAccountMismatch({ step_key: "unknown", account_key: "cd_main" }, steps)).toBeNull();
  });
});
