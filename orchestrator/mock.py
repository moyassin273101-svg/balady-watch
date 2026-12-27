"""Mock robot (robot contract §8): same step names/seq, output keys and error codes as the
UiPath robot, driven by a scenario, so tests and the demo cover each path without UiPath.

It talks to the platform through `Callbacks` (the same checks as the HTTP callbacks, token
included), never to the database directly.
"""
import time
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Protocol

from app.timeutil import riyadh_today
from orchestrator.contract import OUTPUT_KEYS, ROBOT_CONTRACT_VERSION, steps_for

SCENARIOS: tuple[str, ...] = (
    "ok", "already_submitted", "nafath_timeout", "not_eligible", "portal_unavailable",
)
# 1x1 PNG: stands in for a screenshot.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
PDF = b"%PDF-1.4\n% mock license\n%%EOF\n"
MOCK_ROBOT_VERSION = "mock-1"
# out_ContractVersion / out_RobotVersion: sent with every result (§4).
VERSIONS = {"contract_version": str(ROBOT_CONTRACT_VERSION), "robot_version": MOCK_ROBOT_VERSION}


class Callbacks(Protocol):
    def step(self, meta: dict[str, Any], screenshot: tuple[bytes, str] | None) -> None: ...
    def file(self, kind: str, filename: str, content_type: str, data: bytes) -> int: ...
    def result(self, body: dict[str, Any]) -> None: ...


@dataclass
class MockRobot:
    scenario: str = "ok"
    step_seconds: float = 0.0          # pause between steps (demo: watch the live panel)
    today: date | None = None          # tests pin it; default: the day of the run

    def __post_init__(self) -> None:
        if self.scenario not in SCENARIOS:
            raise ValueError(f"unknown mock scenario {self.scenario!r}")

    def run(self, action: str, inputs: dict[str, str], cb: Callbacks) -> None:
        for step in steps_for(action):
            cb.step({"seq": step.seq, "name": step.name, "status": "running",
                     "message": None, "data": {}}, None)
            self._pause()
            if step.name == "login_nafath_requested" and self.scenario == "nafath_timeout":
                return self._fail(cb, step, "NAFATH_TIMEOUT", "لم تتم موافقة نفاذ في الوقت المحدد")
            if step.name == "open_portal" and self.scenario == "portal_unavailable":
                return self._fail(cb, step, "PORTAL_UNAVAILABLE", "بوابة بلدي غير متاحة حاليًا")
            if step.name == "check_existing_request" and self.scenario == "not_eligible":
                return self._fail(cb, step, "NOT_ELIGIBLE",
                                  "البوابة رفضت التجديد: شهادة الدفاع المدني منتهية")
            data = {"nafath_number": "42"} if step.name == "login_nafath_requested" else {}
            shot = (PNG, "image/png") if step.screenshot else None
            cb.step({"seq": step.seq, "name": step.name, "status": "success",
                     "message": None, "data": data}, shot)
        output = self._output(action, inputs, cb)
        cb.result({"status": "done", "output": output, "error_code": None,
                   "error_message": None, **VERSIONS})

    def _pause(self) -> None:
        if self.step_seconds:
            time.sleep(self.step_seconds)

    @staticmethod
    def _fail(cb: Callbacks, step: Any, code: str, message: str) -> None:
        cb.step({"seq": step.seq, "name": step.name, "status": "failed",
                 "message": message, "data": {}}, (PNG, "image/png"))
        cb.result({"status": "failed", "output": {}, "error_code": code,
                   "error_message": message, **VERSIONS})

    def _output(self, action: str, inputs: dict[str, str], cb: Callbacks) -> dict[str, str]:
        day = self.today or riyadh_today()
        request = inputs.get("request_number") or "REQ-MOCK-0001"
        values: dict[str, str] = {
            "request_number": request, "already_submitted":
                "true" if self.scenario == "already_submitted" else "false",
            "sadad_bill_number": "SADAD-MOCK-777", "fee_amount": "1500.00",
            # "ok" is the happy path: the bill is paid, the license issued, and the new
            # expiry is a Gregorian date a year ahead (the contract allows either calendar).
            "portal_status": "صدرت الرخصة", "status": "issued", "portal_notes": "",
            "paid": "true", "paid_at": day.isoformat(),
            "license_number": inputs.get("license_number", ""),
            "new_expiry_date": (day + timedelta(days=365)).isoformat(),
            "approved": "true", "read_at": day.isoformat(), "confirmation_number": "",
        }
        if action == "download_license":
            values["file_id"] = str(cb.file("license_pdf", "license.pdf", "application/pdf",
                                            PDF))
        return {key: values[key] for key in OUTPUT_KEYS[action]}
