"""Rule 10 (docs/AUDIT.md): every sensitive operation writes its audit_log row: who, what,
tenant, UTC time, outcome and request id. The refused attempts and the audit read are in
test_audit_api.py."""
from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from app import log_context
from app.models import AuditLog, Branch, Case
from app.services import audit, engine, robot_results
from app.services import robots as svc
from app.services.agent_checks import request_agent_run
from app.services.checks import run_daily
from app.services.import_cli import import_excel
from app.services.importer import write_template
from app.services.licenses import create_from_extraction
from app.services.seed import seed_demo
from app.services.storage import MemoryStorage, set_storage
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY
from .test_robots import OPERATOR, T0, principal, robot_task, use_provider
from .test_robots import world as world  # noqa: F401  (fixture)

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

OUTPUT = {"request_number": "R-1", "already_submitted": "false", "sadad_bill_number": "B-1",
          "fee_amount": "100.00", "portal_status": "x"}


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


def rows(session: Session, prefix: str = "") -> list[AuditLog]:
    return [r for r in session.query(AuditLog).filter_by(tenant_id=T).order_by(AuditLog.id)
            if r.action.startswith(prefix)]


def actions(session: Session, prefix: str = "") -> list[tuple[str, str, str]]:
    return [(r.action, r.actor, r.outcome) for r in rows(session, prefix)]


# --- The row itself ------------------------------------------------------------------------


def test_a_row_carries_the_request_id_and_refuses_an_unknown_outcome(session: Session) -> None:
    token = log_context.start(request_id="req-12345678")
    try:
        inside = audit.record(session, T, audit.CLI, "x.test", "x", 7)
    finally:
        log_context.end(token)
    outside = audit.record(session, T, audit.SYSTEM, "x.test", "x")
    session.commit()
    assert (inside.request_id, inside.outcome, inside.entity_id) == ("req-12345678",
                                                                     "success", "7")
    assert outside.request_id is None and isinstance(inside.at, datetime)
    with pytest.raises(ValueError, match="outcome"):
        audit.record(session, T, audit.CLI, "x.test", "x", outcome="maybe")


def test_rows_stay_append_only_with_the_new_columns(tmp_path) -> None:
    """Migration 0016 adds the columns without re-creating the table, so the triggers of
    0005 still refuse UPDATE and DELETE, also after a downgrade to 0015."""
    from alembic import command
    from sqlalchemy import create_engine

    from app.db import fix_sqlite_transactions
    from app.migrations import alembic_config, upgrade_to_head
    eng = fix_sqlite_transactions(create_engine(f"sqlite:///{tmp_path / 'audit.db'}"))
    upgrade_to_head(eng)
    insert = text("INSERT INTO audit_log (tenant_id, actor, action, entity, at) "
                  "VALUES ('deraah', 'cli', 'x.test', 'x', '2026-01-01')")
    with eng.begin() as c:
        c.execute(insert)
        assert c.execute(text("SELECT outcome, request_id FROM audit_log")).one() == (
            "success", None)
    def refuses_changes() -> None:
        for stmt in ("UPDATE audit_log SET actor = 'other'", "DELETE FROM audit_log"):
            with pytest.raises(DatabaseError, match="append-only"), eng.begin() as c:
                c.execute(text(stmt))

    refuses_changes()
    with eng.begin() as c:
        command.downgrade(alembic_config(c), "0015_case_event_request_id")
    with eng.begin() as c:
        columns = {row[1] for row in c.execute(text("PRAGMA table_info(audit_log)"))}
    assert not {"outcome", "request_id"} & columns and "actor" in columns
    refuses_changes()
    eng.dispose()


# --- Cases and the daily check ---------------------------------------------------------------


def test_the_daily_check_and_each_opened_case_are_audited(session: Session, world: dict  # noqa: F811
                                                          ) -> None:
    opened = rows(session, "case.open")          # the fixture's open_due_cases: the system
    assert len(opened) == 3 and {r.actor for r in opened} == {"system"}
    first = opened[0]
    assert first.entity == "case" and first.after["template"] == "balady_renewal"
    assert first.after["asset_kind"] == "balady" and first.after["state"] == "open"
    session.query(Case).update({"state": "cancelled"})
    session.commit()
    who = audit.Actor("admin@deraah.test", world["manager"])
    _alerts, again = run_daily(session, today=TODAY, actor=who)
    assert len(again) == 3
    assert {(r.actor, r.actor_user_id) for r in rows(session, "case.open")[3:]} == {
        ("admin@deraah.test", world["manager"])}
    [check] = rows(session, "check.run")
    assert check.actor == "admin@deraah.test"
    assert check.after["cases_opened"] == [c.id for c in again]


def test_closing_a_case_is_audited_as_the_system(session: Session, world: dict) -> None:  # noqa: F811
    case = world["cases"]["RYD-001"]
    for t in case.tasks:
        t.state = "done"
    for s in case.template.steps:
        if s.id not in {t.step_id for t in case.tasks}:
            robot_task(session, case, s.key).state = "done"
    session.commit()
    assert engine.step_case(session, T, case.id, T0) == engine.Next("closed")
    [closed] = rows(session, "case.close")
    assert (closed.actor, closed.entity_id, closed.outcome) == ("system", str(case.id), "success")
    assert closed.before["state"] != "closed" and closed.after["state"] == "closed"


# --- Robot runs ------------------------------------------------------------------------------


def test_a_run_is_audited_from_start_to_result(session: Session, world: dict,  # noqa: F811
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RPA_CONSOLE_PROCESSES", "Balady_License")   # ready, not yet launched
    use_provider(session, "uipath")
    op = principal(session, OPERATOR)
    task = robot_task(session, world["cases"]["RYD-001"])
    run, _ = svc.request_run(session, op, task.id, T0)
    svc.launch(session, op, run.id, T0)
    robot_results.record_result(session, run, {"status": "done", "output": OUTPUT}, T0)
    robot_results.record_result(session, run, {"status": "done", "output": OUTPUT}, T0)  # repeat
    assert actions(session, "robot_run.") == [
        ("robot_run.start", OPERATOR, "success"), ("robot_run.launch", OPERATOR, "success"),
        ("robot_run.result", "robot", "success")]
    result = rows(session, "robot_run.result")[0]
    assert result.entity_id == str(run.id)
    assert result.after == {"case_id": run.case_id, "task_id": task.id,
                            "action": "submit_renewal", "status": "done", "error_code": None}
    assert "token" not in str([r.after for r in rows(session, "robot_run.")])


def test_cancel_failure_and_timeouts_are_audited(session: Session, world: dict) -> None:  # noqa: F811
    use_provider(session, "uipath")
    op = principal(session, OPERATOR)
    first, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-001"]).id, T0)
    second, _ = svc.request_run(session, op,
                                robot_task(session, world["cases"]["RYD-002"]).id, T0)
    third, _ = svc.request_run(session, op, robot_task(session, world["cases"]["JED-014"]).id, T0)
    svc.cancel(session, op, first.id, T0)                            # second becomes ready
    robot_results.record_result(session, second, {
        "status": "failed", "error_code": "SYSTEM_ERROR", "error_message": "x"}, T0)
    svc.sweep(session, T, T0 + svc.rpa_settings().start_timeout * 2)   # third: never started
    finished = [(r.action, r.actor, r.outcome, r.after["error_code"])
                for r in rows(session, "robot_run.") if r.action != "robot_run.start"]
    assert finished == [("robot_run.cancel", OPERATOR, "success", None),
                        ("robot_run.result", "robot", "failed", "SYSTEM_ERROR"),
                        ("robot_run.timeout", "system", "failed", "LOCK_TIMEOUT")]
    assert rows(session, "robot_run.timeout")[0].entity_id == str(third.id)


def test_the_agent_run_and_the_robot_file_are_audited(session: Session, world: dict) -> None:  # noqa: F811
    use_provider(session, "uipath")
    case = world["cases"]["RYD-001"]
    task = robot_task(session, case, "download_license")
    run, _ = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    doc = svc.record_file(session, run, "license_pdf", "license.pdf", "application/pdf",
                          b"%PDF-1.4 x", T0)
    [upload] = rows(session, "document.upload")
    assert (upload.actor, upload.entity_id) == ("robot", str(doc.id))
    assert upload.after["run_id"] == run.id and upload.after["case_id"] == case.id

    agent_task = robot_task(session, world["cases"]["RYD-002"], "verify_payment")
    agent_task.state = "checking"
    agent_run = request_agent_run(session, agent_task, T0)
    session.commit()
    start = rows(session, "robot_run.start")[-1]
    assert (start.actor, start.entity_id, start.outcome) == ("agent", str(agent_run.id),
                                                             "success")


# --- Licenses: created, edited, imported -------------------------------------------------------


def test_a_created_license_is_audited_under_its_actor(session: Session, branch: Branch) -> None:
    who = audit.Actor("officer@deraah.test")
    lic = create_from_extraction(session, branch, {"type": "balady", "number": "B-9",
                                                   "expiry_date": "2027-06-01"}, actor=who)
    [row] = rows(session, "asset.create")
    assert (row.actor, row.entity, row.entity_id) == ("officer@deraah.test", "asset", str(lic.id))
    assert row.after == {"branch_id": branch.id, "kind": "balady", "number": "B-9",
                         "issue_date": None, "expiry_date": "2027-06-01",
                         "source": "extraction"}


def test_an_import_audits_each_change_and_its_summary(session: Session, tmp_path) -> None:
    first = write_template(tmp_path / "a.xlsx", [
        ["RYD-100", "فرع الملقا", "الرياض", "بلدي", "B-1", "2027-03-01"],
        ["RYD-100", "فرع الملقا", "الرياض", "نوع غير معروف", "X-1", "2027-03-01"]])
    again = write_template(tmp_path / "b.xlsx", [["RYD-100", "", "", "بلدي", "B-2", "2028-03-01"]])
    import_excel(session, first, actor=audit.CLI)
    import_excel(session, again, actor=audit.CLI)
    assert actions(session) == [
        ("branch.create", "cli", "success"), ("asset.create", "cli", "success"),
        ("asset.import", "cli", "success"), ("asset.supersede", "cli", "success"),
        ("asset.create", "cli", "success"), ("asset.import", "cli", "success")]
    archived = rows(session, "asset.supersede")[0]
    assert archived.before["expiry_date"] == "2027-03-01"          # the old row is not changed
    assert archived.after["new_expiry_date"] == "2028-03-01"
    summary = rows(session, "asset.import")[0].after
    assert summary == {"file": "a.xlsx", "branches_created": 1, "licenses_created": 1,
                       "licenses_superseded": 0, "unchanged": 0, "rows_refused": 1}


def test_the_demo_seed_is_audited_as_the_cli(session: Session) -> None:
    seed_demo(session, today=TODAY)
    [seed] = rows(session, "seed.demo")
    assert seed.actor == "cli" and seed.after["reset"] is False and seed.after["cases"] > 0
    assert {r.actor for r in rows(session, "case.open")} == {"cli"}


def test_the_closed_tab_is_audited(session: Session, world: dict) -> None:  # noqa: F811
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"]["RYD-001"])
    run, body = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    svc.abandon(session, run.id, body["launch_token"], T0)
    svc.abandon(session, run.id, body["launch_token"], T0)          # already finished: no-op
    [gone] = rows(session, "robot_run.abandon")
    assert (gone.actor, gone.outcome, gone.after["error_code"]) == ("system", "failed",
                                                                    "TAB_CLOSED")


def test_the_management_demo_and_its_keycloak_users_are_audited(session: Session) -> None:
    from sqlalchemy import create_engine

    from app.services.demo import demo_seed
    from app.services.demo_keycloak import DemoUsersResult, record_demo_users
    staged = demo_seed(session)
    [seed] = rows(session, "demo.seed")
    assert seed.actor == "cli" and seed.after["staged_cases"] == staged
    assert {r.actor for r in rows(session, "case.open")} == {"cli"}

    result = DemoUsersResult(created=["b@deraah.test"], updated=["a@deraah.test"])
    assert record_demo_users(session, result) is True
    [users] = rows(session, "demo.keycloak_users")
    assert users.after == {"created": ["b@deraah.test"], "updated": ["a@deraah.test"]}
    with Session(create_engine("sqlite://")) as empty:       # demo-users before any schema
        assert record_demo_users(empty, result) is False
