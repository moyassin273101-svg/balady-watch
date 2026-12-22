"""Renewal v4 PR 4b: the Masar reply recorded by hand and the closure decision (transfer /
cancel), over the API on the real v4 template, plus the Masar fields of the task view."""
from datetime import UTC, date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Alert, Asset, AuditLog, Branch, Case, MasarRequest, Tenant
from app.services import closure_decision
from app.tenancy import DEFAULT_TENANT_ID as T
from orchestrator.mock_batch import MockBatchRobot
from tests.conftest import auth
from tests.test_renewal_v4_flow import MANAGER, READ, T0, _opened, _step, _tasks, v4  # noqa: F401

OFFICER, OTHER_MANAGER, ADMIN = "officer@deraah.test", "m2@deraah.test", "admin@deraah.test"
WHEN = (T0 + timedelta(hours=2)).replace(tzinfo=UTC).isoformat()


def _reply_url(session: Session, case: Case) -> str:
    return f"/api/v1/tasks/{_tasks(session, case)['masar_clearance_reply'].id}/masar-reply"


def _reply(api_client: TestClient, url: str, closure: bool = False, who: str = MANAGER,
           **extra: object):  # noqa: ANN202
    return api_client.post(url, headers=auth(who),
                           json={"closure": closure, "replied_at": WHEN, **extra})


@pytest.fixture
def opened(api_client: TestClient, session: Session, v4: dict) -> Case:  # noqa: F811
    _opened(api_client, session, v4)
    return v4["case"]


@pytest.fixture
def deciding(api_client: TestClient, session: Session, opened: Case) -> Case:
    """Masar said closure (entered by hand); the closure decision waits for the manager."""
    assert _reply(api_client, _reply_url(session, opened), True).status_code == 200
    _step(session, opened)
    assert _tasks(session, opened)["closure_decision"].state == "assigned"
    return opened


@pytest.fixture
def second(session: Session, branch: Branch) -> Branch:
    b = Branch(tenant_id=T, company_id=branch.company_id, code="RYD-002", name="فرع الملقا")
    session.add(b)
    session.commit()
    return b


def _decide(api_client: TestClient, session: Session, case: Case, body: dict,
            who: str = MANAGER):  # noqa: ANN202
    task = _tasks(session, case)["closure_decision"]
    return api_client.post(f"/api/v1/tasks/{task.id}/closure-decision", headers=auth(who),
                           json=body)


# --- manual Masar reply -------------------------------------------------------------------


def test_a_manual_no_closure_goes_on_with_v3(api_client: TestClient, session: Session,
                                            opened: Case) -> None:
    r = _reply(api_client, _reply_url(session, opened), reply_text="لا يوجد إغلاق")
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "recorded" and r.json()["task"]["outcome"] == "no_closure"
    _step(session, opened)
    tasks = _tasks(session, opened)
    assert tasks["closure_decision"].state == "skipped"
    assert tasks["submit_renewal"].state == "pending"
    request = session.query(MasarRequest).one()
    assert (request.state, request.closure, request.reply_text) == ("replied", False,
                                                                    "لا يوجد إغلاق")
    row = session.query(AuditLog).filter_by(action="masar.reply").one()
    assert row.actor == MANAGER and row.after["manual"] is True


def test_the_same_reply_again_and_a_different_one(api_client: TestClient, session: Session,
                                                  opened: Case) -> None:
    url = _reply_url(session, opened)
    assert _reply(api_client, url).status_code == 200
    again = _reply(api_client, url)
    assert again.status_code == 200 and again.json()["verdict"] == "already_recorded"
    other = _reply(api_client, url, True)
    assert other.status_code == 409 and "إفادة مختلفة" in other.json()["detail"]
    assert session.query(AuditLog).filter_by(action="masar.reply_conflict",
                                             outcome="denied").count() == 1
    assert session.query(Alert).filter(Alert.message.like("%إفادة مختلفة%")).count() == 1
    # the robot finds nothing left to read: the task is done
    assert MockBatchRobot(api_client, _token(session)).run(READ) == []


def _token(session: Session) -> str:
    from app.services import audit
    from app.services import robot_clients as clients
    issued = clients.create(session, T, audit.CLI, key="masar_late", display_name_ar="م",
                            actions=[READ])
    session.commit()
    return issued.token


def test_reply_refusals(api_client: TestClient, session: Session, v4: dict) -> None:  # noqa: F811
    case = v4["case"]
    _step(session, case)
    first = _tasks(session, case)["masar_clearance_request"]
    url = f"/api/v1/tasks/{first.id}/masar-reply"
    assert _reply(api_client, url).status_code == 409             # not the reply step
    assert api_client.post("/api/v1/tasks/999999/masar-reply", headers=auth(MANAGER),
                           json={"closure": False, "replied_at": WHEN}).status_code == 404


@pytest.mark.parametrize("body", [
    {"closure": False, "replied_at": "2026-12-21T11:00:00"},             # no offset
    {"closure": False, "replied_at": "2999-06-01T09:00:00+03:00"},       # the future
    {"closure": False, "replied_at": "2026-12-01T09:00:00+03:00"},       # before the request
    {"closure": False, "replied_at": WHEN, "reply_text": "x" * 2001},
    {"closure": False, "replied_at": WHEN, "tenant_id": "other"},        # extra field
    {"replied_at": WHEN},
])
def test_reply_bad_bodies(api_client: TestClient, session: Session, opened: Case,
                          body: dict) -> None:
    r = api_client.post(_reply_url(session, opened), headers=auth(MANAGER), json=body)
    assert r.status_code == 422, r.text
    assert session.query(MasarRequest).one().state == "opened"


def test_reply_access(api_client: TestClient, session: Session, opened: Case, grant,  # noqa: ANN001
                      second: Branch) -> None:
    url = _reply_url(session, opened)
    grant(OFFICER, "branch_officer")
    assert _reply(api_client, url, who=OFFICER).status_code == 403
    grant(OTHER_MANAGER, "licensing_manager", "branch", second.code)  # another branch only
    assert _reply(api_client, url, who=OTHER_MANAGER).status_code == 404
    assert api_client.post(url, json={"closure": False, "replied_at": WHEN}).status_code == 401


def test_reply_on_a_closed_case(api_client: TestClient, session: Session,
                                opened: Case) -> None:
    opened.state = "closed"
    session.commit()
    assert _reply(api_client, _reply_url(session, opened)).status_code == 409


# --- closure decision ---------------------------------------------------------------------


def test_transfer_moves_the_license_and_closes_the_case(
        api_client: TestClient, session: Session, deciding: Case, second: Branch) -> None:
    asset = deciding.asset
    number, expiry, old = asset.number, asset.expiry_date, asset.branch_id
    r = _decide(api_client, session, deciding, {"decision": "transfer",
                                                "target_branch_id": second.id})
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "transfer"
    session.expire_all()
    assert (asset.branch_id, asset.number, asset.expiry_date) == (second.id, number, expiry)
    assert deciding.state == "closed" and deciding.outcome == "transfer"
    assert session.get(Branch, old).is_active                    # the old branch stays
    row = session.query(AuditLog).filter_by(action="asset.transfer").one()
    assert (row.before, row.after, row.actor) == ({"branch_id": old},
                                                  {"branch_id": second.id}, MANAGER)
    assert session.query(AuditLog).filter_by(action="case.closure_decision").count() == 1
    assert _decide(api_client, session, deciding, {"decision": "cancel",
                                                   "reason": "x"}).status_code == 409


def test_transfer_to_a_branch_with_a_current_license_is_refused(
        api_client: TestClient, session: Session, deciding: Case, second: Branch) -> None:
    session.add(Asset(tenant_id=T, branch_id=second.id, kind="balady", number="LIC-TAKEN",
                      expiry_date=date(2028, 1, 1)))
    session.commit()
    old = deciding.asset.branch_id
    r = _decide(api_client, session, deciding, {"decision": "transfer",
                                                "target_branch_id": second.id})
    assert r.status_code == 409 and "ترخيص حالي" in r.json()["detail"]
    session.expire_all()
    assert deciding.asset.branch_id == old and deciding.state != "closed"
    assert _tasks(session, deciding)["closure_decision"].state == "assigned"


def test_a_cancelled_license_on_the_target_does_not_block(
        api_client: TestClient, session: Session, deciding: Case, second: Branch) -> None:
    session.add(Asset(tenant_id=T, branch_id=second.id, kind="balady", number="LIC-GONE",
                      expiry_date=date(2028, 1, 1), status="cancelled"))
    session.commit()
    r = _decide(api_client, session, deciding, {"decision": "transfer",
                                                "target_branch_id": second.id})
    assert r.status_code == 200, r.text
    session.expire_all()
    assert deciding.asset.branch_id == second.id and deciding.state == "closed"


def test_transfer_targets(api_client: TestClient, session: Session, deciding: Case,
                          second: Branch, branch: Branch) -> None:
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    foreign = Branch(tenant_id="other", company_id=branch.company_id, code="X-1", name="x")
    session.add(foreign)
    session.commit()
    for target, status in [(foreign.id, 404), (999999, 404), (branch.id, 422)]:
        assert _decide(api_client, session, deciding, {
            "decision": "transfer", "target_branch_id": target}).status_code == status
    second.is_active = False
    session.commit()
    assert _decide(api_client, session, deciding, {
        "decision": "transfer", "target_branch_id": second.id}).status_code == 409


def test_a_scoped_manager_cannot_move_out_of_scope(
        api_client: TestClient, session: Session, deciding: Case, second: Branch,
        branch: Branch, grant) -> None:  # noqa: ANN001
    grant(OTHER_MANAGER, "licensing_manager", "branch", branch.code)
    task = _tasks(session, deciding)["closure_decision"]
    task.state = "escalated"                     # their manager may decide an escalated one
    session.commit()
    r = _decide(api_client, session, deciding, {"decision": "transfer",
                                                "target_branch_id": second.id},
                who=OTHER_MANAGER)
    assert r.status_code == 404


def test_cancel_cancels_the_license(api_client: TestClient, session: Session,
                                    deciding: Case) -> None:
    r = _decide(api_client, session, deciding, {"decision": "cancel",
                                                "reason": "الفرع يُغلق نهائيًا"})
    assert r.status_code == 200, r.text
    session.expire_all()
    asset = deciding.asset
    assert (asset.status, asset.status_reason) == ("cancelled", "الفرع يُغلق نهائيًا")
    assert deciding.state == "closed" and deciding.outcome == "cancel"
    row = session.query(AuditLog).filter_by(action="asset.status").one()
    assert row.after["status"] == "cancelled" and row.actor == MANAGER


@pytest.mark.parametrize("body", [
    {"decision": "cancel"}, {"decision": "cancel", "reason": "  "},
    {"decision": "transfer"}, {"decision": "close"},
    {"decision": "cancel", "reason": "x", "tenant_id": "other"},
])
def test_decision_bad_bodies(api_client: TestClient, session: Session, deciding: Case,
                             body: dict) -> None:
    assert _decide(api_client, session, deciding, body).status_code == 422


def test_decision_access_and_state(api_client: TestClient, session: Session, deciding: Case,
                                   grant, second: Branch) -> None:  # noqa: ANN001
    grant(OFFICER, "branch_officer")
    assert _decide(api_client, session, deciding, {"decision": "cancel", "reason": "x"},
                   OFFICER).status_code == 403
    grant(OTHER_MANAGER, "licensing_manager")                    # not the assignee
    assert _decide(api_client, session, deciding, {"decision": "cancel", "reason": "x"},
                   OTHER_MANAGER).status_code == 403
    reply = _tasks(session, deciding)["masar_clearance_reply"]
    assert api_client.post(f"/api/v1/tasks/{reply.id}/closure-decision", headers=auth(MANAGER),
                           json={"decision": "cancel", "reason": "x"}).status_code == 409


def test_the_decision_is_one_transaction(session: Session, deciding: Case, second: Branch,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import engine
    from tests.test_robots import principal

    def boom(*_: object) -> None:
        raise RuntimeError("close failed")
    monkeypatch.setattr(engine, "close_case", boom)
    task = _tasks(session, deciding)["closure_decision"]
    old = deciding.asset.branch_id
    with pytest.raises(RuntimeError):
        closure_decision.decide(session, principal(session, MANAGER), task.id,
                                "transfer", second.id)
    session.rollback()
    session.expire_all()
    assert deciding.asset.branch_id == old and deciding.state != "closed"
    assert session.query(AuditLog).filter_by(action="asset.transfer").count() == 0


# --- the task view (#136) -----------------------------------------------------------------


def test_the_masar_fields_of_the_task_view(api_client: TestClient, session: Session,
                                           v4: dict) -> None:  # noqa: F811
    case = v4["case"]
    _step(session, case)
    MockBatchRobot(api_client, v4["token"], "uncertain").run("masar_open_request")
    detail = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(MANAGER)).json()
    [view] = [t for t in detail["timeline"] if t["step_name"] and t["id"] ==
              _tasks(session, case)["masar_clearance_request"].id]
    assert view["waiting_for"] == "masar_branch" and view["masar_request_open"] is False
    assert view["masar_branch_candidates"][0]["score"] == 0.72
    other = [t for t in detail["timeline"] if t["id"] != view["id"]]
    assert all(t["waiting_for"] is None for t in other)


@pytest.mark.parametrize("decision", ["transfer", "cancel"])
def test_the_robots_closure_then_the_decision(api_client: TestClient, session: Session,
                                              opened: Case, second: Branch,
                                              decision: str, v4: dict) -> None:  # noqa: F811
    MockBatchRobot(api_client, v4["token"], "closure").run(READ)
    _step(session, opened)
    body = ({"decision": "transfer", "target_branch_id": second.id} if decision == "transfer"
            else {"decision": "cancel", "reason": "إغلاق الفرع"})
    assert _decide(api_client, session, opened, body).status_code == 200
    assert _step(session, opened).action == "closed"
    session.expire_all()
    assert opened.outcome == decision and opened.asset.expiry_date == date(2027, 2, 1)


def _robots_off(session: Session) -> None:
    from app.models import RobotDefinition
    for d in session.query(RobotDefinition).filter_by(mode="batch"):
        d.is_active = False
    session.commit()


def test_a_manual_reply_works_with_the_reply_robot_off(api_client: TestClient,
                                                        session: Session,
                                                        opened: Case) -> None:
    """The manual reply is the way when the robot cannot read Masar, also when it is off."""
    _robots_off(session)
    r = _reply(api_client, _reply_url(session, opened))
    assert r.status_code == 200, r.text
    assert r.json()["task"]["outcome"] == "no_closure"


def test_the_branch_question_stays_with_the_opening_robot_off(
        api_client: TestClient, session: Session, v4: dict) -> None:  # noqa: F811
    case = v4["case"]
    _step(session, case)
    MockBatchRobot(api_client, v4["token"], "uncertain").run("masar_open_request")
    _robots_off(session)
    detail = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(MANAGER)).json()
    view = next(t for t in detail["timeline"]
                if t["id"] == _tasks(session, case)["masar_clearance_request"].id)
    assert view["waiting_for"] == "masar_branch" and view["masar_branch_candidates"]


def test_the_masar_task_routes_document_their_error_bodies() -> None:
    from api.main import app
    paths = app.openapi()["paths"]
    for path in ("/api/v1/tasks/{task_id}/masar-reply",
                 "/api/v1/tasks/{task_id}/closure-decision"):
        responses = paths[path]["post"]["responses"]
        for status in ("403", "404", "409"):
            assert "content" in responses[status], (path, status)


def _changed_elsewhere(session: Session, table: str, row_id: int, **values: str) -> None:
    """Another transaction's commit: written past the ORM, so the loaded objects are stale."""
    from sqlalchemy import text
    sets = ", ".join(f"{k} = :{k}" for k in values)
    session.execute(text(f"UPDATE {table} SET {sets} WHERE id = :id"),  # noqa: S608 - test
                    {"id": row_id, **values})


def test_a_reply_after_the_case_closed_meanwhile_is_refused(session: Session,
                                                             opened: Case) -> None:
    from app.services import masar_manual
    from app.services.handoff import HandoffError
    from tests.test_robots import principal
    task = _tasks(session, opened)["masar_clearance_reply"]
    assert opened.state != "closed"                      # loaded: the stale copy says open
    _changed_elsewhere(session, "cases", opened.id, state="closed")
    with pytest.raises(HandoffError) as e:
        masar_manual.record_reply(session, principal(session, MANAGER), task.id, False, None,
                                  (T0 + timedelta(hours=2)).replace(tzinfo=UTC))
    assert e.value.status == 409


def test_a_second_decision_on_a_finished_task_is_refused(session: Session, deciding: Case,
                                                         second: Branch) -> None:
    from app.services.handoff import HandoffError
    from tests.test_robots import principal
    task = _tasks(session, deciding)["closure_decision"]
    assert task.state in closure_decision.DECIDE_STATES
    _changed_elsewhere(session, "tasks", task.id, state="done")  # the first one committed
    with pytest.raises(HandoffError) as e:
        closure_decision.decide(session, principal(session, MANAGER), task.id, "transfer",
                                second.id)
    assert e.value.status == 409
