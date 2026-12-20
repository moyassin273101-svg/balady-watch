"""P2.5 emails and timers: who gets a task email, SLA reminders and escalation (stages run
by the step engine), the mailer (token hashed, never stored raw; retries), and the Nafath
task opened by the robot's login step. No SMTP: the mailer takes a fake sender."""
from collections.abc import Iterator
from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import AgentStep, Case, Notification, RobotRun, RobotRunStep, Task, User
from app.portals.base import PortalAdapter
from app.services import engine, mailer, nafath
from app.services.agent_checks import fail_check, pass_check
from app.services.cases import open_due_cases
from app.services.email_render import Email
from app.services.robot_registry import ensure_robot_setup
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY
from .steps import task_at
from .test_cases import _asset

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

NOW = datetime(2026, 1, 1, 9, 0)
OFFICER = "officer@deraah.test"
MANAGER = "licensing.manager@deraah.test"
OWNER = "nafath.owner@deraah.test"
DAY = 24 * 3600


@pytest.fixture
def case(session: Session, branch, grant) -> Case:
    grant(OFFICER, "branch_officer", "branch", "RYD-001")
    grant(MANAGER, "licensing_manager")
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    [c] = open_due_cases(session, today=TODAY)
    return c


def _docs_task(session: Session, case: Case) -> Task:
    """Pass the first check: the engine opens complete_documents (5 days, branch officer)."""
    pass_check(session, task_at(case, "check_requirements"), "تمام", NOW)
    session.commit()
    engine.step_case(session, T, case.id, now=NOW)
    return session.query(Task).filter(Task.case_id == case.id,
                                      Task.state == "assigned").one()


def _mails(session: Session, kind: str | None = None) -> list[tuple[str, str]]:
    q = session.query(Notification).order_by(Notification.id)
    return [(n.kind, n.user.email) for n in q if kind is None or n.kind == kind]


def test_a_person_step_emails_its_assignee(session: Session, case: Case) -> None:
    task = _docs_task(session, case)
    assert task.assignee.email == OFFICER
    assert _mails(session) == [("assigned", OFFICER)]
    engine.step_case(session, T, case.id, now=NOW + timedelta(minutes=1))
    assert len(_mails(session)) == 1                       # idempotent


def test_sla_stages_remind_then_copy_the_manager_then_escalate(session: Session,
                                                               case: Case) -> None:
    task = _docs_task(session, case)
    nxt = engine.step_case(session, T, case.id, now=NOW + timedelta(days=2.5))
    assert task.sla_stage == 1 and _mails(session, "reminder") == [("reminder", OFFICER)]
    assert nxt.wait_seconds == int(2.5 * DAY) + 1          # until 100%
    engine.step_case(session, T, case.id, now=NOW + timedelta(days=2.6))
    assert len(_mails(session, "reminder")) == 1           # never twice
    engine.step_case(session, T, case.id, now=NOW + timedelta(days=5))
    assert _mails(session, "overdue") == [("overdue", OFFICER), ("overdue", MANAGER)]
    nxt = engine.step_case(session, T, case.id, now=NOW + timedelta(days=7.5))
    session.refresh(case)
    assert (task.state, task.sla_stage, case.state) == ("escalated", 3, "escalated")
    assert _mails(session, "escalated") == [("escalated", MANAGER), ("escalated", OFFICER)]
    assert task.assignee.email == MANAGER                  # moved to the licensing manager
    step = session.query(AgentStep).filter_by(task_id=task.id, tool="sla").one()
    assert step.decision == "handoff_human" and "150%" in step.summary_ar
    assert nxt.wait_seconds is None


def test_a_worker_back_after_a_long_outage_acts_on_the_highest_stage_only(
        session: Session, case: Case) -> None:
    task = _docs_task(session, case)
    engine.step_case(session, T, case.id, now=NOW + timedelta(days=9))
    assert task.sla_stage == 3
    assert _mails(session) == [("assigned", OFFICER), ("escalated", MANAGER),
                               ("escalated", OFFICER)]


def test_returned_work_is_emailed_and_the_second_return_escalates(session: Session,
                                                                 case: Case) -> None:
    task = _docs_task(session, case)
    task.state = "submitted"
    fail_check(session, task, "العقد منتهي")
    assert task.state == "rejected" and _mails(session, "returned") == [("returned", OFFICER)]
    task.state = "submitted"
    fail_check(session, task, "لسه منتهي")
    assert task.state == "escalated" and task.assignee.email == MANAGER
    assert _mails(session, "escalated") == [("escalated", MANAGER), ("escalated", OFFICER)]


# --- Mailer -----------------------------------------------------------------------------


class Outbox:
    def __init__(self, fail: int = 0) -> None:
        self.sent: list[tuple[str, Email]] = []
        self.fail = fail

    def __call__(self, to: str, email: Email) -> None:
        if self.fail:
            self.fail -= 1
            raise ConnectionRefusedError("smtp down")
        self.sent.append((to, email))


def test_the_mailer_sends_a_link_whose_token_is_stored_hashed(session: Session,
                                                             case: Case) -> None:
    task = _docs_task(session, case)
    session.query(User).filter_by(email=OFFICER).one().display_name = "<b>أحمد</b>"
    outbox = Outbox()
    assert mailer.send_pending(session, now=NOW, send=outbox, today=TODAY) == 1
    [(to, email)] = outbox.sent
    assert to == OFFICER
    assert email.subject == "[BW-CASE-000001] مطلوب: استكمال المستندات الناقصة — فرع العليا"
    token = email.text.split("token=")[1].split()[0]
    row = session.query(Notification).one()
    assert row.status == "sent" and row.token_hash == mailer.token_hash(token)
    assert token not in str(row.__dict__) and row.subject == email.subject
    assert row.token_expires_at == NOW + timedelta(days=7)
    assert "&lt;b&gt;أحمد" in email.html and "<b>أحمد" not in email.html   # escaped
    assert "LIC-1" in email.text and "يجب رفع إثبات" in email.text
    # Plain text is not escaped: the done link keeps "&action=complete" (round-3 finding).
    done = next(line for line in email.text.splitlines() if line.startswith("تم التنفيذ:"))
    assert done.endswith("&action=complete") and "&amp;" not in email.text
    assert "<b>أحمد</b>" in email.text
    assert task.id                                          # the task is still open


def test_a_failing_send_is_retried_then_given_up(session: Session, case: Case) -> None:
    _docs_task(session, case)
    outbox = Outbox(fail=99)
    for _ in range(mailer.MAX_ATTEMPTS):
        mailer.send_pending(session, now=NOW, send=outbox)
    row = session.query(Notification).one()
    assert (row.status, row.attempts, row.error) == ("failed", 5, "ConnectionRefusedError")
    assert row.token_hash is None


def test_no_email_about_a_task_that_is_no_longer_open(session: Session, case: Case) -> None:
    task = _docs_task(session, case)
    task.state = "done"
    session.commit()
    outbox = Outbox()
    assert mailer.send_pending(session, now=NOW, send=outbox) == 0
    assert outbox.sent == [] and session.query(Notification).one().status == "cancelled"


# --- Nafath -----------------------------------------------------------------------------


@pytest.fixture
def submit_run(session: Session, case: Case, grant) -> Iterator[RobotRun]:
    owner = grant(OWNER, "branch_officer", "branch", "RYD-001").user
    [account] = ensure_robot_setup(session)
    account.nafath_owner_user_id = owner.id
    steps = {s.key: s for s in case.template.steps}
    task = Task(tenant_id=T, case_id=case.id, step_id=steps["submit_renewal"].id,
                state="pending")
    task_at(case, "check_requirements").state = "done"
    session.add_all([task, Task(tenant_id=T, case_id=case.id, state="done",
                                step_id=steps["complete_documents"].id)])
    session.flush()
    run = RobotRun(tenant_id=T, case_id=case.id, task_id=task.id,
                   robot_definition_id=account.id, portal_account_id=account.id,
                   action="submit_renewal", mode="attended", provider="mock",
                   status="running", created_at=NOW)
    session.add(run)
    session.commit()
    yield run


def _report(session: Session, run: RobotRun, status: str) -> None:
    step = session.query(RobotRunStep).filter_by(run_id=run.id, seq=20).first()
    if step is None:
        step = RobotRunStep(tenant_id=T, run_id=run.id, seq=20, at=NOW,
                            name="login_nafath_requested", data={"nafath_number": "42"})
        session.add(step)
    step.status = status
    session.flush()
    nafath.on_robot_step(session, run, step, NOW)
    session.commit()


def test_the_robots_nafath_request_opens_the_owners_task_at_once(
        session: Session, case: Case, submit_run: RobotRun) -> None:
    _report(session, submit_run, "running")
    task = session.query(Task).filter(Task.case_id == case.id,
                                      Task.state == "assigned").one()
    assert (task.step.key, task.assignee.email, task.note) == (
        "nafath_approval", OWNER, "رقم نفاذ: 42")
    assert task.due_at == NOW + timedelta(minutes=5)
    assert _mails(session) == [("nafath", OWNER)]
    _report(session, submit_run, "running")                # reported again: same task
    assert session.query(Task).filter_by(step_id=task.step_id).count() == 1
    _report(session, submit_run, "success")
    assert task.state == "done" and "أكّد الروبوت" in task.note
    from app.models import AuditLog
    assert session.query(AuditLog).filter_by(action="task.nafath_confirmed").count() == 1


def test_the_engine_does_not_open_the_nafath_step_again(session: Session, case: Case,
                                                       submit_run: RobotRun) -> None:
    _report(session, submit_run, "running")
    _report(session, submit_run, "success")
    submit_run.task.state = "done"
    session.commit()
    engine.step_case(session, T, case.id, now=NOW)
    keys = [t.step.key for t in session.query(Task).filter_by(case_id=case.id)]
    assert keys.count("nafath_approval") == 1 and "approve_fees" in keys


def test_the_engine_gives_the_nafath_step_to_the_owner(session: Session, case: Case,
                                                      submit_run: RobotRun) -> None:
    """No Nafath request from the robot: the step still goes to the account's owner."""
    submit_run.task.state = "done"
    session.commit()
    engine.step_case(session, T, case.id, now=NOW)
    task = session.query(Task).filter(Task.case_id == case.id,
                                      Task.state == "assigned").one()
    assert (task.step.key, task.assignee.email) == ("nafath_approval", OWNER)


def test_an_adapter_nafath_step_must_be_a_human_step() -> None:
    from app.portals.adapters.balady import ADAPTER
    bad = PortalAdapter(**{**ADAPTER.__dict__, "nafath_step": "submit_renewal"})
    assert any("nafath_step" in p for p in bad.problems())
    assert ADAPTER.problems() == []


def test_late_returned_work_gets_a_fresh_sla(session: Session, case: Case) -> None:
    """Returned after the SLA mostly ran out: no instant overdue/escalation email."""
    task = _docs_task(session, case)
    late = NOW + timedelta(days=4.9)
    task.state = "submitted"
    fail_check(session, task, "العقد منتهي", now=late)
    assert (task.assigned_at, task.due_at, task.sla_stage) == (late, late + timedelta(days=5), 0)
    engine.step_case(session, T, case.id, now=late + timedelta(hours=1))
    assert [k for k, _ in _mails(session)] == ["assigned", "returned"]


def test_a_claimed_email_is_not_sent_by_a_second_pass(session: Session, case: Case) -> None:
    _docs_task(session, case)
    row = session.query(Notification).one()
    row.status, row.claimed_at = "sending", NOW            # another pass is sending it
    session.commit()
    outbox = Outbox()
    assert mailer.send_pending(session, now=NOW + timedelta(minutes=1), send=outbox) == 0
    later = NOW + timedelta(minutes=mailer.CLAIM_MINUTES + 1)     # that pass died
    assert mailer.send_pending(session, now=later, send=outbox) == 1
    assert len(outbox.sent) == 1 and session.query(Notification).one().status == "sent"


def test_smtp_starttls_verifies_the_server(monkeypatch) -> None:
    import ssl
    calls: list[tuple] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            calls.append(("connect", host, port))

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *exc: object) -> None:
            pass

        def starttls(self, context: ssl.SSLContext | None = None) -> None:
            calls.append(("starttls", context is not None
                          and context.verify_mode == ssl.CERT_REQUIRED
                          and context.check_hostname))

        def login(self, user: str, password: str) -> None:
            calls.append(("login", user))

        def send_message(self, msg: object) -> None:
            calls.append(("send", msg["To"]))

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("SMTP_STARTTLS", "true")
    monkeypatch.setenv("SMTP_USER", "mailer")
    mailer.smtp_send("a@deraah.test", Email("s", "t", "<p>h</p>"))
    assert calls == [("connect", "127.0.0.1", 1025), ("starttls", True), ("login", "mailer"),
                     ("send", "a@deraah.test")]


def test_a_link_stored_by_a_pass_that_died_is_not_sent_again(session: Session,
                                                            case: Case) -> None:
    _docs_task(session, case)
    row = session.query(Notification).one()
    row.status, row.claimed_at, row.token_hash = "sending", NOW, "a" * 64
    session.commit()
    outbox = Outbox()
    later = NOW + timedelta(minutes=mailer.CLAIM_MINUTES + 1)
    assert mailer.send_pending(session, now=later, send=outbox) == 0
    row = session.query(Notification).one()
    assert outbox.sent == [] and (row.status, row.error, row.token_hash) == (
        "sent", "UNCONFIRMED", "a" * 64)


def test_the_robot_closes_only_the_nafath_task_of_its_own_run(
        session: Session, case: Case, submit_run: RobotRun) -> None:
    _report(session, submit_run, "running")
    submit_run.status = "failed"                           # one active run per task
    session.flush()
    other = RobotRun(tenant_id=T, case_id=case.id, task_id=submit_run.task_id,
                     robot_definition_id=submit_run.robot_definition_id,
                     portal_account_id=submit_run.portal_account_id, action="submit_renewal",
                     mode="attended", provider="mock", status="running", created_at=NOW)
    session.add(other)
    session.commit()
    _report(session, other, "success")
    task = session.query(Task).filter(Task.case_id == case.id,
                                      Task.state == "assigned").one()
    assert task.step.key == "nafath_approval"              # still open
