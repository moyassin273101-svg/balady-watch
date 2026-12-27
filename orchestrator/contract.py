"""The Balady robot contract (docs/rpa/BALADY_ROBOT_CONTRACT.md) as data, shared by the
platform (callback validation, launch input) and the mock robot. Keep it in step with the
document: tests/test_robots.py checks the tables against it.
"""
import json
from dataclasses import dataclass

# The contract's version. Any change to the robot's arguments (input keys, output keys, the
# out_* arguments) bumps it (docs/rpa/BALADY_ROBOT_CONTRACT.md §0). The robot echoes the
# version it implements as out_ContractVersion; a different one fails the run with
# ROBOT_CONTRACT_MISMATCH and the result is not used.
ROBOT_CONTRACT_VERSION = 3


@dataclass(frozen=True)
class RobotStep:
    seq: int
    name: str
    actions: tuple[str, ...]      # empty = every action
    screenshot: bool


# §5.1: fixed step names and seq.
STEPS: tuple[RobotStep, ...] = (
    RobotStep(10, "open_portal", (), True),
    RobotStep(20, "login_nafath_requested", (), False),   # Nafath number on screen
    RobotStep(30, "login_done", (), True),
    RobotStep(40, "open_license", (), True),
    RobotStep(50, "check_existing_request", ("submit_renewal",), True),
    RobotStep(60, "fill_renewal_form", ("submit_renewal",), True),
    RobotStep(70, "submit_request", ("submit_renewal",), True),
    RobotStep(80, "read_bill", ("submit_renewal", "verify_payment"), True),
    RobotStep(85, "read_nafath_status", ("read_nafath_status",), True),
    RobotStep(88, "attach_documents", ("attach_documents",), True),
    RobotStep(90, "read_status", ("check_status",), True),
    RobotStep(100, "download_license", ("download_license",), True),
    RobotStep(110, "logout", (), False),
)
STEP_BY_SEQ = {s.seq: s for s in STEPS}
# What people see for each step (the live panel). Platform-side only: the robot never sends
# these, so they are not part of the robot's arguments or of ROBOT_CONTRACT_VERSION.
STEP_NAMES_AR: dict[str, str] = {
    "open_portal": "فتح بوابة بلدي", "login_nafath_requested": "طلب الدخول عبر نفاذ",
    "login_done": "اكتمال تسجيل الدخول", "open_license": "فتح الرخصة",
    "check_existing_request": "التحقق من وجود طلب سابق",
    "fill_renewal_form": "تعبئة نموذج التجديد", "submit_request": "تقديم الطلب",
    "read_bill": "قراءة فاتورة السداد", "read_status": "قراءة حالة الطلب",
    "read_nafath_status": "قراءة حالة موافقة نفاذ", "attach_documents": "إرفاق المستندات",
    "download_license": "تنزيل الرخصة", "logout": "تسجيل الخروج",
}

# §4: output keys per action (all values are strings).
OUTPUT_KEYS: dict[str, tuple[str, ...]] = {
    "submit_renewal": ("request_number", "already_submitted", "sadad_bill_number",
                       "fee_amount", "portal_status"),
    "check_status": ("request_number", "portal_status", "status", "portal_notes"),
    "verify_payment": ("sadad_bill_number", "paid", "paid_at"),
    "download_license": ("license_number", "new_expiry_date", "file_id"),
    # Reserved (owner, 2026-12-14): in the contract, not implemented by the robot yet. The
    # version bump comes with the first robot that implements them.
    "lift_suspension": ("request_number", "portal_status"),
    "reissue_license": ("request_number", "portal_status"),
    # Renewal v5 (owner, 2026-12-23): reserved the same way, no version bump yet.
    "read_nafath_status": ("request_number", "approved", "read_at"),
    "attach_documents": ("request_number", "confirmation_number"),
}

# §6: error codes. TAB_CLOSED and LOCK_TIMEOUT are set by the platform, not the robot.
ERROR_CODES: tuple[str, ...] = (
    "INVALID_INPUT", "LOGIN_FAILED", "NAFATH_TIMEOUT", "LICENSE_NOT_FOUND", "NOT_ELIGIBLE",
    "REQUEST_NOT_FOUND", "UNEXPECTED_TERMS", "PORTAL_CHANGED", "PORTAL_UNAVAILABLE",
    "SYSTEM_ERROR", "LOCK_TIMEOUT", "TAB_CLOSED", "ROBOT_CONTRACT_MISMATCH",
    "PORTAL_REFUSED_FILE",
)
PLATFORM_ERROR_CODES: tuple[str, ...] = ("LOCK_TIMEOUT", "TAB_CLOSED", "ROBOT_CONTRACT_MISMATCH")


def steps_for(action: str) -> list[RobotStep]:
    return [s for s in STEPS if not s.actions or action in s.actions]


def build_input(*, run_id: int, case_ref: str, action: str, branch_code: str,
                license_number: str, cr_number: str, request_number: str,
                portal_account: str, callback_base_url: str, callback_token: str) -> str:
    """§3: the `in_BW_Input` JSON string (no credentials or personal data)."""
    return json.dumps({
        "contract_version": str(ROBOT_CONTRACT_VERSION), "run_id": str(run_id), "case_ref": case_ref,
        "action": action, "branch_code": branch_code, "license_number": license_number,
        "cr_number": cr_number, "request_number": request_number,
        "portal_account": portal_account, "callback_base_url": callback_base_url,
        "callback_token": callback_token,
    }, ensure_ascii=False)
