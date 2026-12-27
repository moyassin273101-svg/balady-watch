"""The robot's result callback (docs/rpa/BALADY_ROBOT_CONTRACT.md §4, §5.3), with the
contract version check.

The robot reports the contract version it implements (out_ContractVersion) and its own
version (out_RobotVersion) with every result. Both are stored on the run. A different
contract version fails the run with ROBOT_CONTRACT_MISMATCH: its output is not stored, so
neither the agent nor a guard acts on it, and the task goes to a person (robot_guards).
A robot that sends no contract version (built before the rule) is accepted for now; the
diagnostics page warns about it.
"""
import logging
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models import LOCK_STATUSES, RobotRun
from app.services import audit, stage_proof
from app.services.robot_errors import RobotError
from app.services.robots import finish_run, touch_run
from app.timeutil import utc_now
from orchestrator.contract import (
    ERROR_CODES,
    OUTPUT_KEYS,
    PLATFORM_ERROR_CODES,
    ROBOT_CONTRACT_VERSION,
)

log = logging.getLogger("balady_watch.robots")

MISMATCH = "ROBOT_CONTRACT_MISMATCH"


def _version(body: dict[str, Any], key: str, limit: int) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str | int):
        raise RobotError("يجب أن يكون رقم الإصدار نصًا", 422)
    text = str(value).strip()
    return text[:limit] or None


def mismatch_message(sent: str) -> str:
    return (f"الروبوت يعمل بإصدار عقد {sent} والمنصة تعمل بالإصدار {ROBOT_CONTRACT_VERSION}؛ "
            "لم تُسجَّل نتيجته. حدّث الروبوت (أو المنصة) قبل أي تشغيل آخر")


def _repeat(run: RobotRun, status: str, output: dict[str, str], code: str | None,
            contract: str | None) -> bool:
    """A second copy of the result that finished the run (the robot retries callbacks)."""
    if run.error_code == MISMATCH:
        return contract == run.contract_version
    return (run.status == status and (run.result_json or {}) == output
            and run.error_code == code)


def record_result(session: Session, run: RobotRun, body: dict[str, Any],
                  now: datetime | None = None) -> RobotRun:
    """§5.3: idempotent; a different second result is 409. Commits."""
    at = now or utc_now()
    status = body.get("status")
    output = body.get("output") or {}
    code = body.get("error_code") or None
    if status not in ("done", "failed") or not isinstance(output, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in output.items()):
        raise RobotError("نتيجة الروبوت ناقصة أو غير صحيحة", 422)
    if status == "failed" and (code not in ERROR_CODES or code in PLATFORM_ERROR_CODES):
        raise RobotError("رمز الخطأ غير معروف", 422)
    contract = _version(body, "contract_version", 16)
    robot = _version(body, "robot_version", 64)
    if run.status not in LOCK_STATUSES:
        if _repeat(run, status, output, code, contract):
            return run
        log.warning("robot run %s: result %s after %s refused", run.id, status, run.status)
        raise RobotError("انتهى هذا التشغيل بنتيجة أخرى", 409, run.id)
    touch_run(session, run, at)
    run.robot_version, run.contract_version = robot, contract
    message = (str(body.get("error_message"))[:2000] if body.get("error_message") else None)
    if contract is not None and contract != str(ROBOT_CONTRACT_VERSION):
        log.warning("robot run %s: contract %s, platform %s", run.id, contract,
                    ROBOT_CONTRACT_VERSION)
        run.result_json = None             # never read: the robot speaks another contract
        finish_run(session, run, "failed", MISMATCH, mismatch_message(contract), at,
                   audit.ROBOT, "result")
        session.commit()
        return run
    if contract is None:
        log.warning("robot run %s: no out_ContractVersion (robot %s)", run.id, robot or "?")
    missing = [k for k in OUTPUT_KEYS[run.action] if k not in output] if status == "done" else []
    if status == "done" and not missing:   # a staged step: no done without its proof values
        missing = stage_proof.result_problems(run, output)
    run.result_json = output
    if missing:          # a "done" without the contract's keys cannot be checked: fail it
        log.warning("robot run %s: output without %s", run.id, ", ".join(missing))
        status, code = "failed", "SYSTEM_ERROR"
        message = "نتيجة الروبوت ناقصة: " + "، ".join(missing)
    finish_run(session, run, status, code if status == "failed" else None, message, at,
               audit.ROBOT, "result")
    session.commit()
    return run
