"""The demo's people (P2.6): plays the officer, the finance approver, the accountant and the
robot operator on a case, through the same services their buttons call (documents.upload,
human_tasks.complete_task / decide, robots.request_run / launch, then the mock robot through
the callback checks). No shortcut around the RPA Bridge or the agent: the engine and the
agent run as usual (the Temporal worker in live mode, `drive()` in the demo seed).

Never in production: app/services/demo.py and the CLI refuse APP_ENV=production."""
import logging
import time
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_RUN_STATUSES, Asset, Branch, Case, RobotRun, Task, User
from app.runtime import is_production
from app.services import documents, engine, human_tasks, nafath, robots
from app.services.access import Principal, load_principal
from app.services.handoff import is_handoff
from app.services.robot_guards import next_definition
from app.services.robot_mock import run_mock
from orchestrator.mock import PNG

log = logging.getLogger("balady_watch.demo")

# A small PDF stands in for the scanned papers people attach.
PDF = b"%PDF-1.4\n% demo document\n%%EOF\n"
EVIDENCE: dict[str, tuple[str, str, bytes]] = {      # step key -> (kind, filename, bytes)
    "complete_documents": ("lease_contract", "lease.pdf", PDF),
    "pay_sadad": ("payment_receipt", "sadad-receipt.png", PNG),
}
NOTES = {"complete_documents": "أُرفق عقد الإيجار الساري.",
         "pay_sadad": "سُددت الفاتورة عبر سداد، والإيصال مرفق."}
WORK_STATES = ("assigned", "rejected", "escalated")
PRODUCTION_AR = "أوامر العرض غير متاحة في بيئة الإنتاج (APP_ENV=production)"


class DemoError(RuntimeError):
    """The demo is refused (Arabic message)."""


def refuse_production() -> None:
    """Every entry point of the demo calls this: it approves and uploads as people."""
    if is_production():
        raise DemoError(PRODUCTION_AR)


def principal(session: Session, user: User) -> Principal:
    return load_principal(session, user)


def _operator(session: Session, run_or_task: RobotRun | Task) -> Principal | None:
    """The robot operator of the run's account, or (a task) of the account of the step's
    robot."""
    if isinstance(run_or_task, RobotRun):
        user = run_or_task.account.robot_operator
    else:
        tid = run_or_task.tenant_id
        definition = next_definition(session, run_or_task, robots.definitions_by_step(
            session, tid, run_or_task.case.template.kind))
        account = (robots.accounts_by_key(session, tid).get(definition.account_key)
                   if definition is not None else None)
        user = account.robot_operator if account is not None else None
    return principal(session, user) if user is not None else None


def _launch_waiting_run(session: Session, case_id: int, tid: str, at: datetime) -> str | None:
    """A run the agent requested is ready for the operator: launch it (mock robot)."""
    run = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tid, RobotRun.case_id == case_id, RobotRun.status == "ready",
        RobotRun.launched_at.is_(None))).first()
    if run is None:
        return None
    who = _operator(session, run)
    if who is None:
        return None
    run, body = robots.launch(session, who, run.id, at)
    run_mock(session, tid, run.id, body)
    return f"مشغّل الروبوت شغّل الروبوت ({run.action}) بطلب من الـ Agent"


def _run_robot_step(session: Session, task: Task, at: datetime) -> str | None:
    if robots_active(session, task):
        return None
    who = _operator(session, task)
    if who is None:
        return None
    run, body = robots.request_run(session, who, task.id, at)
    if body is None:                 # queued behind another run of the account
        return None
    run_mock(session, task.tenant_id, run.id, body)
    return f"مشغّل الروبوت شغّل الروبوت ({run.action})"


def robots_active(session: Session, task: Task) -> bool:
    return session.scalars(select(RobotRun.id).where(
        RobotRun.tenant_id == task.tenant_id, RobotRun.task_id == task.id,
        RobotRun.status.in_(ACTIVE_RUN_STATUSES))).first() is not None


def _do_person_step(session: Session, task: Task, at: datetime) -> str | None:
    if task.assignee is None or task.state not in WORK_STATES or is_handoff(task):
        return None                  # a hand-off waits for a real decision (demo: on screen)
    who = principal(session, task.assignee)
    if task.step.type == "approval":
        human_tasks.decide(session, who, task.id, "approve", "الرسوم معتمدة.", at)
        return f"{task.assignee.email} اعتمد «{task.step.name}»"
    evidence = None
    if task.step.key in EVIDENCE:
        kind, filename, data = EVIDENCE[task.step.key]
        doc = documents.upload(session, who, task.case_id, filename, data, kind, at)
        evidence = doc.id
    human_tasks.complete_task(session, who, task.id, NOTES.get(task.step.key), evidence, at)
    return f"{task.assignee.email} ضغط «تم» على «{task.step.name}»"


def act(session: Session, tid: str, case_id: int, at: datetime | None = None) -> str | None:
    """One action of a person or of the robot operator, if the case waits for one. Returns
    what was done (Arabic, for the CLI), or None when the case waits for something else:
    the engine, the agent, a robot run, or a hand-off a real person must decide."""
    refuse_production()
    now = at or datetime.utcnow()
    done = _launch_waiting_run(session, case_id, tid, now)
    if done:
        return done
    case = engine.find_case(session, tid, case_id)
    task = engine.current_task(session, case) if case is not None else None
    if task is None or nafath_task(session, task):
        return None                  # the robot opens and closes the Nafath task itself
    if task.step.type == "robot" and task.state == "pending":
        return _run_robot_step(session, task, now)
    if task.step.type in ("human", "approval"):
        return _do_person_step(session, task, now)
    return None


def nafath_task(session: Session, task: Task) -> bool:
    step = nafath.nafath_step(session, task.case)
    return step is not None and step.id == task.step_id


def drive(session: Session, tid: str, case_id: int, check: Callable[[Session, int], object],
          *, people: bool = True, until: Callable[[Task | None], bool] | None = None,
          at: datetime | None = None, max_moves: int = 80) -> str:
    """Run a case without Temporal: the engine step, the agent's check (`check`) and, when
    `people`, the people's actions, until the case closes, nothing can move, or `until`
    holds for the current task. Returns the engine's last action ("closed", "wait", ...)."""
    refuse_production()
    for _ in range(max_moves):
        nxt = engine.step_case(session, tid, case_id, at)
        if nxt.action == "closed":
            return "closed"
        task = (session.scalars(select(Task).where(Task.tenant_id == tid,
                                                   Task.id == nxt.task_id)).first()
                if nxt.task_id else None)
        if until is not None and until(task):
            return "until"
        if nxt.action == "check":
            check(session, nxt.task_id)
            continue
        if not people or act(session, tid, case_id, at) is None:
            return nxt.action
    log.warning("demo case %s did not settle in %s moves", case_id, max_moves)
    return "stuck"


def case_of_branch(session: Session, tid: str, code: str) -> int | None:
    """The newest Balady case of the branch (the demo picks its case by branch code)."""
    return session.scalars(
        select(Case.id).join(Asset, Case.asset_id == Asset.id).join(Branch)
        .where(Case.tenant_id == tid, Branch.code == code, Asset.kind == "balady")
        .order_by(Case.id.desc())).first()


def run_live(sessions: Callable[[], Session], tid: str, case_id: int, *, timeout: float,
             poll: float = 2.0, report: Callable[[str], None] = log.info) -> str:
    """Live mode, beside the worker (the engine and the agent run on Temporal): do each
    person's action as soon as the case waits for it, until the case closes, it waits on a
    hand-off, or `timeout` seconds pass. Returns "closed", "handoff" or "timeout"."""
    refuse_production()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with sessions() as session:
            case = engine.find_case(session, tid, case_id)
            if case is None or case.state == "closed":
                return "closed"
            task = engine.current_task(session, case)
            if task is not None and is_handoff(task):
                return "handoff"
            done = act(session, tid, case_id)
        if done:
            report(done)
        else:
            time.sleep(poll)
    return "timeout"
