"""Masar batch robots (renewal v4 design §c, §d, §j.1–4): work claims, per-item results and
verdicts, Masar requests, branch names. Built on a small two-step template (open the
request, read the reply) because no registered template uses the batch robots yet (PR 4)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    Asset,
    AuditLog,
    Case,
    MasarRequest,
    PortalAccount,
    RobotDefinition,
    RobotRun,
    Task,
    TemplateStep,
    Tenant,
    WorkflowTemplate,
)
from app.services import audit
from app.services import robot_clients as clients
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now

OPEN, READ = "masar_open_request", "masar_read_reply"
STEPS = {OPEN: "masar_open", READ: "masar_reply"}


def _setup_tenant(session: Session, tid: str) -> None:
    session.add(PortalAccount(tenant_id=tid, key="masar_main", display_name_ar="مسار",
                              portal="masar", credential_asset="MasarLogin"))
    for action, step in STEPS.items():
        session.add(RobotDefinition(tenant_id=tid, key=f"robot_{step}", display_name_ar="مسار",
                                    uipath_process_name=f"Masar_{step}", action=action,
                                    mode="batch", provider="uipath", step_key=step,
                                    account_key="masar_main"))
    session.commit()


def _case(session: Session, branch_id: int, tid: str = T, number: str = "LIC-1") -> Case:
    tpl = WorkflowTemplate(tenant_id=tid, kind=f"masar_test_{number}", asset_kind="balady",
                           name="t", version=1)
    session.add(tpl)
    session.flush()
    steps = [TemplateStep(tenant_id=tid, template_id=tpl.id, seq=i + 1, key=k, name=k,
                          type="robot") for i, k in enumerate(STEPS.values())]
    asset = Asset(tenant_id=tid, branch_id=branch_id, kind="balady", number=number,
                  expiry_date=date(2027, 3, 18))
    session.add_all([*steps, asset])
    session.flush()
    case = Case(tenant_id=tid, asset_id=asset.id, template_id=tpl.id, state="in_progress")
    session.add(case)
    session.flush()
    for s in steps:
        session.add(Task(tenant_id=tid, case_id=case.id, step_id=s.id, state="pending"))
    session.commit()
    return case


def _task(session: Session, case: Case, action: str) -> Task:
    return next(t for t in case.tasks if t.step.key == STEPS[action])


@pytest.fixture
def token(session: Session, branch) -> str:  # noqa: ANN001
    _setup_tenant(session, T)
    session.add(Asset(tenant_id=T, branch_id=branch.id, kind="civil_defense", number="CD-9",
                      expiry_date=date(2027, 9, 1)))
    issued = clients.create(session, T, audit.CLI, key="masar_daily",
                            display_name_ar="روبوت مسار", actions=[OPEN, READ])
    session.commit()
    return issued.token


@pytest.fixture
def case(session: Session, branch, token: str) -> Case:  # noqa: ANN001
    return _case(session, branch.id)


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _work(client: TestClient, token: str, action: str = OPEN, **body: object) -> dict:
    r = client.post(f"/api/v1/rpa/batch/{action}/work", headers=_h(token), json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _results(client: TestClient, token: str, claim_id: str, items: list[dict],
             action: str = OPEN, version: str = "1") -> object:
    return client.post(f"/api/v1/rpa/batch/{action}/results", headers=_h(token),
                       json={"claim_id": claim_id, "contract_version": version,
                             "robot_version": "2.0.0", "items": items})


def _verdicts(r: object) -> list[str]:
    assert r.status_code == 200, r.text  # type: ignore[attr-defined]
    return [v["verdict"] for v in r.json()["items"]]  # type: ignore[attr-defined]


def _open(client: TestClient, token: str, session: Session, case: Case,
          number: str = "MS-100") -> str:
    w = _work(client, token)
    item = {"work_id": _task(session, case, OPEN).id, "status": "done",
            "masar_request_no": number, "masar_branch_name": "العليا - الرياض",
            "match_score": 0.97}
    assert _verdicts(_results(client, token, w["claim_id"], [item])) == ["recorded"]
    return w["claim_id"]


# --- Work -------------------------------------------------------------------------------


def test_work_returns_only_the_agreed_fields(api_client: TestClient, case: Case,
                                             token: str) -> None:
    w = _work(api_client, token, limit=10)
    [item] = w["items"]
    assert set(item) == {"work_id", "branch_name", "branch_code", "license_number",
                         "civil_defense_permit_no", "expiry_date", "masar_branch_name",
                         "masar_request_no", "attempt"}
    assert item["license_number"] == "LIC-1" and item["civil_defense_permit_no"] == "CD-9"
    assert item["attempt"] == 1 and item["masar_request_no"] is None
    assert w["contract_version"] == "1" and w["claim_id"].startswith("c_")
    assert _work(api_client, token)["items"] == []        # claimed: not offered again


def test_the_same_request_key_returns_the_same_claim(api_client: TestClient, case: Case,
                                                     token: str) -> None:
    first = _work(api_client, token, request_key="run-1")
    again = _work(api_client, token, request_key="run-1")
    assert again["claim_id"] == first["claim_id"] and again["items"] == first["items"]


def test_limit_above_200_is_422(api_client: TestClient, token: str) -> None:
    r = api_client.post(f"/api/v1/rpa/batch/{OPEN}/work", headers=_h(token),
                        json={"limit": 201})
    assert r.status_code == 422


def test_a_robot_on_an_action_it_does_not_hold_is_403(api_client: TestClient, session: Session,
                                                      case: Case) -> None:
    only_read = clients.create(session, T, audit.CLI, key="reader", display_name_ar="قراءة",
                               actions=[READ]).token
    session.commit()
    for path in ("work", "results"):
        body = {} if path == "work" else {"claim_id": "c_x", "contract_version": "1",
                                          "items": [{"work_id": 1, "status": "done",
                                                     "masar_request_no": "MS-1"}]}
        r = api_client.post(f"/api/v1/rpa/batch/{OPEN}/{path}", headers=_h(only_read),
                            json=body)
        assert r.status_code == 403, path


def test_an_expired_lease_counts_an_attempt_and_three_go_to_a_person(
        api_client: TestClient, session: Session, case: Case, token: str) -> None:
    task = _task(session, case, OPEN)
    for attempt in (1, 2, 3):
        w = _work(api_client, token)
        assert [i["attempt"] for i in w["items"]] == [attempt]
        session.refresh(task)
        task.batch_claimed_until = utc_now() - timedelta(seconds=1)
        session.commit()
    assert _work(api_client, token)["items"] == []       # the third lease lapsed too
    session.refresh(task)
    assert task.state == "escalated" and task.batch_attempts == 3


def test_a_task_that_gives_up_does_not_eat_the_limit(api_client: TestClient,
                                                     session: Session, branch, case: Case,  # noqa: ANN001
                                                     token: str) -> None:
    task = _task(session, case, OPEN)
    task.batch_attempts, task.batch_claim_id = 2, "c_old"
    task.batch_claimed_until = utc_now() - timedelta(seconds=1)
    session.commit()
    other = _case(session, branch.id, number="LIC-2")
    w = _work(api_client, token, limit=1)
    assert [i["work_id"] for i in w["items"]] == [_task(session, other, OPEN).id]
    session.refresh(task)
    assert task.state == "escalated"


# --- Results: masar_open_request ----------------------------------------------------------


def test_a_done_item_records_the_request_and_finishes_the_task(
        api_client: TestClient, session: Session, case: Case, token: str) -> None:
    _open(api_client, token, session, case)
    session.expire_all()
    request = session.query(MasarRequest).one()
    task = _task(session, case, OPEN)
    assert request.request_no == "MS-100" and request.state == "opened"
    assert task.state == "done" and task.batch_claim_id is None
    run = session.query(RobotRun).one()
    assert (run.mode, run.status, run.action, run.requested_by) == ("batch", "done", OPEN, None)
    assert case.asset.branch.masar_branch_name == "العليا - الرياض"
    actions = {a.action for a in session.query(AuditLog)}
    assert {"masar.request_opened", "branch.masar_name"} <= actions


def test_a_repeated_report_is_already_recorded(api_client: TestClient, session: Session,
                                               case: Case, token: str) -> None:
    claim_id = _open(api_client, token, session, case)
    item = {"work_id": _task(session, case, OPEN).id, "status": "done",
            "masar_request_no": "MS-100"}
    assert _verdicts(_results(api_client, token, claim_id, [item])) == ["already_recorded"]
    assert session.query(RobotRun).count() == 1


def test_another_number_for_the_same_case_is_a_conflict(api_client: TestClient,
                                                         session: Session, case: Case,
                                                         token: str) -> None:
    claim_id = _open(api_client, token, session, case)
    item = {"work_id": _task(session, case, OPEN).id, "status": "done",
            "masar_request_no": "MS-999"}
    assert _verdicts(_results(api_client, token, claim_id, [item])) == ["conflict"]
    session.expire_all()
    assert session.query(MasarRequest).one().request_no == "MS-100"
    assert session.query(Alert).count() == 1
    assert session.query(AuditLog).filter_by(action="masar.request_conflict").count() == 1


def test_a_number_already_used_by_another_case_is_a_conflict(
        api_client: TestClient, session: Session, branch, case: Case, token: str) -> None:  # noqa: ANN001
    other = _case(session, branch.id, number="LIC-2")
    claim_id = _open(api_client, token, session, case)     # one claim holds both cases
    r = _results(api_client, token, claim_id, [
        {"work_id": _task(session, other, OPEN).id, "status": "done",
         "masar_request_no": "MS-100"}])
    assert _verdicts(r) == ["conflict"]
    assert r.json()["items"][0]["detail"] == "رقم طلب مسار هذا مسجّل بالفعل لحالة أخرى"
    session.expire_all()
    assert session.query(MasarRequest).count() == 1
    assert "مسجّل لحالة أخرى" in session.query(Alert).one().message


def test_an_expired_claim_is_invalid_and_stores_nothing(api_client: TestClient,
                                                        session: Session, case: Case,
                                                        token: str) -> None:
    w = _work(api_client, token)
    task = _task(session, case, OPEN)
    task.batch_claimed_until = utc_now() - timedelta(seconds=1)
    session.commit()
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": task.id, "status": "done", "masar_request_no": "MS-1"}])
    assert _verdicts(r) == ["invalid"] and "انتهت" in r.json()["items"][0]["detail"]
    assert session.query(MasarRequest).count() == 0


def test_one_bad_item_does_not_spoil_the_others(api_client: TestClient, session: Session,
                                                branch, case: Case, token: str) -> None:  # noqa: ANN001
    other = _case(session, branch.id, number="LIC-2")
    w = _work(api_client, token)
    assert len(w["items"]) == 2
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": _task(session, case, OPEN).id, "status": "done",
         "masar_request_no": "not a number!"},
        {"work_id": 2147483647, "status": "done", "masar_request_no": "MS-3"},
        {"work_id": _task(session, other, OPEN).id, "status": "done",
         "masar_request_no": "MS-2", "match_score": 0.95}])
    assert _verdicts(r) == ["invalid", "unknown", "recorded"]
    assert [m.request_no for m in session.query(MasarRequest)] == ["MS-2"]


def test_branch_match_uncertain_goes_to_the_licensing_manager(
        api_client: TestClient, session: Session, case: Case, token: str) -> None:
    w = _work(api_client, token)
    task = _task(session, case, OPEN)
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": task.id, "status": "failed", "error_code": "BRANCH_MATCH_UNCERTAIN",
         "candidates": [{"name": "العليا", "score": 0.8}, {"name": "العليا 2", "score": 0.6}]}])
    assert _verdicts(r) == ["recorded"]
    session.expire_all()
    assert task.state == "escalated" and session.query(MasarRequest).count() == 0
    run = session.query(RobotRun).one()
    assert run.error_code == "BRANCH_MATCH_UNCERTAIN"
    assert [c["name"] for c in run.result_json["item"]["candidates"]] == ["العليا", "العليا 2"]


def test_a_contract_mismatch_is_409_and_stores_nothing(api_client: TestClient,
                                                       session: Session, case: Case,
                                                       token: str) -> None:
    w = _work(api_client, token)
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": _task(session, case, OPEN).id, "status": "done",
         "masar_request_no": "MS-1"}], version="2")
    assert r.status_code == 409 and session.query(MasarRequest).count() == 0


# --- Tenants, the robot button -------------------------------------------------------------


def test_another_tenants_work_id_is_unknown_and_reveals_nothing(
        api_client: TestClient, session: Session, branch, case: Case, token: str) -> None:  # noqa: ANN001
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    _setup_tenant(session, "other")
    theirs = _task(session, _case(session, branch.id, tid="other", number="LIC-X"), OPEN)
    w = _work(api_client, token)
    assert [i["work_id"] for i in w["items"]] == [_task(session, case, OPEN).id]
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": theirs.id, "status": "done", "masar_request_no": "MS-5"},
        {"work_id": 2147483647, "status": "done", "masar_request_no": "MS-5"}])
    first, second = r.json()["items"]
    assert first == second | {"work_id": theirs.id} and first["verdict"] == "unknown"
    session.expire_all()
    assert theirs.state == "pending" and session.query(MasarRequest).count() == 0
    assert session.query(AuditLog).filter_by(action="masar.result_refused").count() == 2


def test_a_request_key_reused_by_another_client_or_action_returns_nothing_of_theirs(
        api_client: TestClient, session: Session, case: Case, token: str) -> None:
    first = _work(api_client, token, request_key="run-1")
    assert len(first["items"]) == 1
    other = clients.create(session, T, audit.CLI, key="second", display_name_ar="ثان",
                           actions=[OPEN, READ]).token
    session.commit()
    assert _work(api_client, other, request_key="run-1")["items"] == []
    assert _work(api_client, token, READ, request_key="run-1")["items"] == []
    task = _task(session, case, OPEN)
    session.refresh(task)
    assert task.batch_claim_id == first["claim_id"]           # the first claim is untouched


@pytest.mark.parametrize("score", [None, 0.89])
def test_done_without_a_saved_branch_name_needs_a_sure_match(
        api_client: TestClient, session: Session, case: Case, token: str,
        score: float | None) -> None:
    w = _work(api_client, token)
    item = {"work_id": _task(session, case, OPEN).id, "status": "done",
            "masar_request_no": "MS-1", "masar_branch_name": "العليا"}
    r = _results(api_client, token, w["claim_id"], [item | {"match_score": score}])
    assert _verdicts(r) == ["invalid"] and "0.9" in r.json()["items"][0]["detail"]
    session.expire_all()
    assert session.query(MasarRequest).count() == 0 and session.query(RobotRun).count() == 0
    assert case.asset.branch.masar_branch_name is None


def test_done_with_a_saved_branch_name_needs_no_score(api_client: TestClient,
                                                      session: Session, case: Case,
                                                      token: str) -> None:
    case.asset.branch.masar_branch_name = "العليا - الرياض"
    session.commit()
    w = _work(api_client, token)
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": _task(session, case, OPEN).id, "status": "done",
         "masar_request_no": "MS-1"}])
    assert _verdicts(r) == ["recorded"]


def test_the_robot_button_refuses_a_batch_step(api_client: TestClient, session: Session,
                                               grant, case: Case) -> None:  # noqa: ANN001
    from .conftest import auth
    grant("admin@deraah.test", "admin")
    task = _task(session, case, OPEN)
    # The case names its robot (a non-renewal link): the Masar adapter wiring is PR 3c.
    case.trigger = "suspended"
    case.robot_definition_id = session.query(RobotDefinition).filter_by(action=OPEN).one().id
    session.commit()
    r = api_client.post(f"/api/v1/tasks/{task.id}/robot-run", headers=auth("admin@deraah.test"))
    assert r.status_code == 409, r.text
    assert "الدفعة اليومية" in r.json()["detail"]


def test_a_user_session_cannot_call_the_batch_routes(api_client: TestClient, grant) -> None:  # noqa: ANN001
    from .conftest import auth
    grant("admin@deraah.test", "admin")
    r = api_client.post(f"/api/v1/rpa/batch/{OPEN}/work", headers=auth("admin@deraah.test"),
                        json={})
    assert r.status_code == 401


# --- Owed security review of #128 (CodeRabbit, Codex unavailable) ------------------------


def test_a_score_out_of_range_is_one_invalid_item_not_a_422(
        api_client: TestClient, session: Session, branch, case: Case, token: str) -> None:  # noqa: ANN001
    other = _case(session, branch.id, number="LIC-2")
    w = _work(api_client, token)
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": _task(session, case, OPEN).id, "status": "done",
         "masar_request_no": "MS-1", "match_score": 1.5},
        {"work_id": _task(session, other, OPEN).id, "status": "done",
         "masar_request_no": "MS-2", "match_score": 0.95}])
    assert _verdicts(r) == ["invalid", "recorded"]
    assert [m.request_no for m in session.query(MasarRequest)] == ["MS-2"]


def test_a_failed_commit_gives_one_invalid_verdict_only(
        session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import masar_results

    def boom() -> None:
        raise RuntimeError("commit failed")
    monkeypatch.setattr(session, "commit", boom)
    out = masar_results.each(session, [{"work_id": 1}],
                             lambda raw: masar_results.verdict(raw, "recorded"))
    assert [v["verdict"] for v in out] == ["invalid"]


def test_a_failed_result_for_a_cancelled_task_reopens_nothing(
        api_client: TestClient, session: Session, case: Case, token: str) -> None:
    w = _work(api_client, token)
    task = _task(session, case, OPEN)
    task.state = "cancelled"                    # a renewal superseded the case meanwhile
    session.commit()
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": task.id, "status": "failed", "error_code": "BRANCH_MATCH_UNCERTAIN"}])
    assert _verdicts(r) == ["invalid"]
    session.refresh(task)
    assert task.state == "cancelled" and case.state != "waiting_human"


def test_a_failed_item_with_a_bad_score_is_invalid_too(api_client: TestClient, session: Session,
                                                        case: Case, token: str) -> None:
    w = _work(api_client, token)
    r = _results(api_client, token, w["claim_id"], [
        {"work_id": _task(session, case, OPEN).id, "status": "failed",
         "error_code": "PORTAL_DOWN", "match_score": 7}])
    assert _verdicts(r) == ["invalid"]
