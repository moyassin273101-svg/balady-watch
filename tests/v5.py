"""Helpers for the renewal v5 (stages) tests. Not a test module.

A v5 case is driven on SQLite without robots: prove() stores what a step's proof is read
from (a Masar request, a done robot run with a screenshot, a document, a decision) and
marks the task done, the way the robot, the agent or a person would. All numbers are fake.
"""
from collections.abc import Callable
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models import (
    OPEN_TASK_STATES,
    Asset,
    Branch,
    Case,
    Document,
    MasarRequest,
    PortalAccount,
    RobotDefinition,
    RobotRun,
    RobotRunStep,
    Task,
)
from app.services import audit, engine, renewal_version
from app.services.cases import open_due_cases
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.test_renewal_switch import masar_ready

TODAY = date(2026, 12, 27)
T0 = datetime(2026, 12, 27, 9, 0)
V5_ACTIONS = ("read_nafath_status", "attach_documents")
MANAGER = "manager@deraah.test"


def v5_ready(session: Session, tid: str = T) -> None:
    """Everything the switch to v5 needs: the Masar account and robots, and the two v5
    robots activated (they are seeded inactive)."""
    masar_ready(session, tid)
    for d in session.query(RobotDefinition).filter(
            RobotDefinition.tenant_id == tid, RobotDefinition.action.in_(V5_ACTIONS)):
        d.is_active = True
    session.commit()


def open_v5_case(session: Session, branch: Branch, tid: str = T, number: str = "LIC-V5") -> Case:
    v5_ready(session, tid)
    renewal_version.set_version(session, tid, "balady_renewal", 5, audit.CLI)
    session.add_all([
        Asset(tenant_id=tid, branch_id=branch.id, kind="balady", number=number,
              expiry_date=date(2027, 2, 1)),
        Asset(tenant_id=tid, branch_id=branch.id, kind="civil_defense", number=f"CD-{number}",
              expiry_date=date(2027, 9, 1))])
    session.commit()
    [case] = open_due_cases(session, today=TODAY, tenant_id=tid)
    return case


def step(session: Session, case: Case, now: datetime = T0) -> engine.Next:
    session.expire_all()
    return engine.step_case(session, case.tenant_id, case.id, now)


def tasks(session: Session, case: Case) -> dict[str, Task]:
    session.expire_all()
    return {t.step.key: t for t in sorted(case.tasks, key=lambda t: t.id)}


def current(session: Session, case: Case) -> Task | None:
    session.expire_all()
    open_ = [t for t in case.tasks if t.state in OPEN_TASK_STATES]
    return min(open_, key=lambda t: (t.step.seq, t.id)) if open_ else None


def add_doc(session: Session, case: Case, kind: str, user_id: int | None = None,
            run_id: int | None = None) -> Document:
    doc = Document(tenant_id=case.tenant_id, case_id=case.id, kind=kind, s3_key=f"k/{kind}",
                   filename=f"{kind}.pdf", content_type="application/pdf", size=10,
                   uploaded_by=user_id, robot_run_id=run_id, uploaded_at=T0)
    session.add(doc)
    session.flush()
    return doc


def add_run(session: Session, task: Task, action: str, result: dict[str, str],
            shot: bool = True) -> RobotRun:
    """A done run of the step's own robot, with a screenshot step."""
    tid = task.tenant_id
    definition = session.query(RobotDefinition).filter_by(tenant_id=tid, action=action).first()
    account = session.query(PortalAccount).filter_by(
        tenant_id=tid, key=definition.account_key).one()
    run = RobotRun(tenant_id=tid, case_id=task.case_id, task_id=task.id,
                   robot_definition_id=definition.id, portal_account_id=account.id,
                   action=action, mode=definition.mode, provider="mock", status="done",
                   result_json=result, finished_at=T0)
    session.add(run)
    session.flush()
    session.add(RobotRunStep(tenant_id=tid, run_id=run.id, seq=10, name="open_portal",
                             status="success", screenshot_key="k/shot" if shot else None))
    session.flush()
    return run


def _masar_request(session: Session, task: Task) -> None:
    session.add(MasarRequest(tenant_id=task.tenant_id, case_id=task.case_id, task_id=task.id,
                             request_no=f"MSR-{task.case_id:04d}", state="opened"))


def _masar_reply(session: Session, task: Task) -> None:
    request = session.query(MasarRequest).filter_by(case_id=task.case_id).one()
    request.state, request.closure, request.replied_at = "replied", False, T0
    task.outcome = "no_closure"


def _license(session: Session, task: Task) -> None:
    run = add_run(session, task, "download_license",
                  {"license_number": "LIC-V5", "new_expiry_date": "2028-02-01", "file_id": "1"})
    add_doc(session, task.case, "license_pdf", run_id=run.id)


def _documents(session: Session, task: Task) -> None:
    for kind in ("lease_contract", "cd_certificate"):
        add_doc(session, task.case, kind, task.assignee_id)


def _receipt(session: Session, task: Task) -> None:
    task.evidence_file_id = add_doc(session, task.case, "payment_receipt", task.assignee_id).id


def _decision(session: Session, task: Task) -> None:
    task.check_result = {"ok": True, "reason": "تم الاعتماد", "decided_by": "human"}


def _robot(action: str, result: dict[str, str]) -> Callable[[Session, Task], None]:
    return lambda session, task: add_run(session, task, action, result) and None


PROVERS: dict[str, Callable[[Session, Task], None]] = {
    "masar_clearance_request": _masar_request,
    "masar_clearance_reply": _masar_reply,
    "submit_renewal": _robot("submit_renewal", {"request_number": "REQ-0001"}),
    "nafath_approval": lambda session, task: None,           # no proof of its own
    "nafath_verify": _robot("read_nafath_status", {"approved": "true", "read_at": "x"}),
    "request_documents": _documents,
    "attach_documents": _robot("attach_documents", {"confirmation_number": ""}),
    "approve_fees": _decision,
    "pay_sadad": _receipt,
    "verify_payment": _robot("verify_payment", {"paid": "true"}),
    "track_request": _robot("check_status", {"status": "issued"}),
    "download_license": _license,
    "close_case": lambda session, task: None,                # the engine archives
}


def finish(session: Session, task: Task, proof: bool = True) -> None:
    """Mark the task done, with its step's proof stored (or without: proof=False)."""
    if proof:
        PROVERS[task.step.key](session, task)
    task.state, task.completed_at = "done", T0
    if task.assignee_id is not None:
        task.completed_by = task.assignee_id
    session.commit()


def advance(session: Session, case: Case, until: str | None = None) -> Task | None:
    """Run the case, proving every step, until the task of step `until` is open (returned,
    untouched) or the case closes (None)."""
    for _ in range(60):
        if step(session, case).action == "closed":
            return None
        task = current(session, case)
        if task is None:
            continue
        if task.step.key == until:
            return task
        finish(session, task)
    raise AssertionError("the case did not reach " + str(until))
