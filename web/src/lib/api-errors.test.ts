import { describe, expect, it } from "vitest";

import { errorMessage } from "./api";

// The API's own answers after #106 (app/services/branches.py, api/schemas_branches.py, import_plan.py).
describe("the server's refusals are shown as it wrote them", () => {
  it("409 branch_code_taken and 409 import_changed: the Arabic detail", () => {
    expect(errorMessage(409, { detail: "كود الفرع مستخدم لفرع آخر", code: "branch_code_taken" })).toBe("كود الفرع مستخدم لفرع آخر");
    expect(errorMessage(409, { detail: "تغيّرت البيانات أو الصلاحيات منذ المعاينة؛ ارفع الملف من جديد لمعاينة محدَّثة", code: "import_changed" }))
      .toBe("تغيّرت البيانات أو الصلاحيات منذ المعاينة؛ ارفع الملف من جديد لمعاينة محدَّثة");
  });

  it("422 from a validator (a name of spaces only): its Arabic message, without Pydantic's English prefix", () => {
    const body = { detail: [{ type: "value_error", loc: ["body", "name"], msg: "Value error, اسم الفرع لا يكون مسافات فقط", input: "   " }] };
    expect(errorMessage(422, body)).toBe("اسم الفرع لا يكون مسافات فقط");
  });

  it("no usable detail: the status's own message", () => {
    expect(errorMessage(422, { detail: [{ msg: "Value error, " }] })).toBe(errorMessage(422, {}));
  });
});
