"""P2.2 RPA Bridge: the run button (one robot operator), the account lock and queue, the
tab heartbeat (TAB_CLOSED), timeouts, robot callbacks, the mock robot, diagnostics."""
import hashlib
import json
import re
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.authz import ROLES, role_allows
from app.models import (
    AuditLog,
    Branch,
    Case,
    Company,
    PortalAccount,
    Region,
    RobotDefinition,
    RobotRun,
    Task,
    User,
)
from app.portals.adapters.balady import ADAPTER as BALADY
from app.services import robots as svc
from app.services.access import Principal, load_principal
from app.services.cases import open_due_cases
from app.services.storage import MemoryStorage, set_storage
from app.tenancy import DEFAULT_TENANT_ID as T
from orchestrator.contract import ERROR_CODES, OUTPUT_KEYS, STEPS, steps_for

from .conftest import TODAY, auth
from .test_cases import _asset

OPERATOR = "robot.operator@deraah.test"
MANAGER = "licensing.manager@deraah.test"
ADMIN = "admin@deraah.test"
CONTRACT = Path(__file__).resolve().parents[1] / "docs" / "rpa" / "BALADY_ROBOT_CONTRACT.md"
T0 = datetime(2026, 1, 1, 12, 0)


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


@pytest.fixture
def world(session: Session, grant) -> dict:
    """Branches RYD-001/RYD-002 (central) and JED-014 (western), a Balady license due on each,
    their cases, balady_main with OPERATOR as robot operator, MANAGER as Nafath owner."""
    co = Company(tenant_id=T, name="Demo")
    central = Region(tenant_id=T, code="central", name="الوسطى")
    western = Region(tenant_id=T, code="western", name="الغربية")
    session.add_all([co, central, western])
    session.flush()
    branches = {}
    for code, region in (("RYD-001", central), ("RYD-002", central), ("JED-014", western)):
        b = Branch(tenant_id=T, company_id=co.id, code=code, name=code, region_id=region.id)
        session.add(b)
        session.flush()
        branches[code] = b.id
    session.commit()
    for days, code in ((10, "RYD-001"), (20, "RYD-002"), (30, "JED-014")):
        _asset(session, branches[code], "balady", days, number=f"LIC-{code}")
    cases = {c.asset.branch.code: c for c in open_due_cases(session, today=TODAY)}
    operator = grant(OPERATOR, "robot_operator").user_id
    manager = grant(MANAGER, "licensing_manager").user_id
    [account] = svc.ensure_robot_setup(session, T)
    account.robot_operator_user_id, account.nafath_owner_user_id = operator, manager
    session.commit()
    return {"branches": branches, "cases": cases, "operator": operator, "manager": manager}


def robot_task(session: Session, case: Case, step_key: str = "submit_renewal") -> Task:
    """Put the case on a robot step: earlier tasks done, a pending task on `step_key`."""
    for t in case.tasks:
        t.state = "done"
    step = next(s for s in case.template.steps if s.key == step_key)
    task = Task(tenant_id=T, case_id=case.id, step_id=step.id, state="pending")
    session.add(task)
    session.commit()
    return task


def principal(session: Session, email: str) -> Principal:
    return load_principal(session, session.query(User).filter_by(email=email).one())


def use_provider(session: Session, provider: str) -> None:
    for d in session.query(RobotDefinition):
        d.provider = provider
    session.commit()


# --- The contract in code matches the document --------------------------------------------


def _table_rows(section: str) -> list[list[str]]:
    text = CONTRACT.read_text(encoding="utf-8")
    body = text.split(section, 1)[1].split("\n## ", 1)[0]
    return [[c.strip().strip("`") for c in line.strip("|").split("|")]
            for line in body.splitlines() if re.match(r"^\|\s*`?[\w-]+`?\s*\|", line)
            and not line.startswith("| seq") and not line.startswith("| `action`")
            and not line.startswith("| `error_code`") and "---" not in line]


def test_step_table_matches_the_contract() -> None:
    rows = [r for r in _table_rows("### 5.1") if r[0].isdigit()]
    assert [(int(r[0]), r[1]) for r in rows] == [(s.seq, s.name) for s in STEPS]
    assert [r[3].startswith("yes") for r in rows] == [s.screenshot for s in STEPS]


def test_error_codes_and_output_keys_match_the_contract() -> None:
    codes = [r[0] for r in _table_rows("## 6. Error codes")]
    assert codes == list(ERROR_CODES)
    text = CONTRACT.read_text(encoding="utf-8").split("## 4. Output", 1)[1]
    for action, keys in OUTPUT_KEYS.items():
        line = next(ln for ln in text.splitlines() if ln.startswith(f"| `{action}`"))
        cell = line.replace(r"\|", "/").split("|")[2]      # "\|" is a pipe inside a cell
        cell = re.sub(r"\([^)]*\)", "", cell)                 # drop "(mapped: ...)"
        assert re.findall(r"`(\w+)`", cell) == list(keys)


def test_every_action_logs_in_and_out() -> None:
    for action in OUTPUT_KEYS:
        names = [s.name for s in steps_for(action)]
        assert names[:4] == ["open_portal", "login_nafath_requested", "login_done",
                             "open_license"] and names[-1] == "logout"


# --- Permissions and the button -------------------------------------------------------------


def test_only_robot_operator_may_run_and_everyone_who_sees_cases_sees_runs() -> None:
    assert [r for r in ROLES if role_allows(r, "robots", "run")] == ["admin", "robot_operator"]
    assert [r for r in ROLES if role_allows(r, "robots", "diagnose")] == [
        "admin", "licensing_manager", "robot_operator"]
    assert [r for r in ROLES if role_allows(r, "robots", "cancel_any")] == [
        "admin", "licensing_manager"]
    for role in ROLES:
        assert role_allows(role, "robots", "read") == role_allows(role, "cases", "read")


def test_case_detail_shows_the_button_to_the_account_operator_only(
        api_client: TestClient, session: Session, world: dict) -> None:
    case = world["cases"]["RYD-001"]
    task = robot_task(session, case)

    def step(email: str) -> dict:
        body = api_client.get(f"/cases/{case.id}", headers=auth(email)).json()
        return next(t for t in body["timeline"] if t["id"] == task.id)

    mine = step(OPERATOR)
    assert mine["robot"] == {"key": "balady_submit_renewal",
                             "display_name_ar": "روبوت تقديم طلب التجديد"}
    assert mine["can_run_robot"] is True
    assert step(MANAGER)["can_run_robot"] is False           # sees the robot, no button
    # A second robot_operator who is not the account's operator gets no button either.
    from app.services import audit
    from app.services.users import create_user, grant_role
    other = create_user(session, T, "other.op@deraah.test", None, audit.CLI)
    grant_role(session, T, other.id, "robot_operator", "global", None, audit.CLI)
    session.commit()
    assert step("other.op@deraah.test")["can_run_robot"] is False


# --- Request, lock, queue -------------------------------------------------------------------


def test_ready_run_returns_the_launch_block_and_stores_token_hashes(
        session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"]["RYD-001"])
    run, body = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    assert run.status == "ready" and body is not None
    assert body["provider"] == "uipath" and body["process_name"] == "Balady_License"
    inputs = json.loads(body["input_arguments"]["in_BW_Input"])
    assert inputs["action"] == "submit_renewal" and inputs["run_id"] == str(run.id)
    assert inputs["license_number"] == "LIC-RYD-001" and inputs["portal_account"] == "balady_main"
    token = inputs["callback_token"]
    assert run.callback_token_hash == hashlib.sha256(token.encode()).hexdigest() != token
    assert run.launch_token_hash == hashlib.sha256(body["launch_token"].encode()).hexdigest()
    with pytest.raises(svc.RobotError) as again:
        svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    assert (again.value.status, again.value.run_id) == (409, run.id)


def test_others_cannot_start_and_out_of_scope_is_404(session: Session, world: dict,
                                                     grant) -> None:
    task = robot_task(session, world["cases"]["RYD-001"])
    with pytest.raises(svc.RobotError) as e:
        svc.request_run(session, principal(session, MANAGER), task.id, T0)
    assert e.value.status == 403
    grant("jed.op@deraah.test", "robot_operator", "branch", "JED-014")
    account = session.query(PortalAccount).one()
    account.robot_operator_user_id = session.query(User).filter_by(
        email="jed.op@deraah.test").one().id
    session.commit()
    with pytest.raises(svc.RobotError) as e:
        svc.request_run(session, principal(session, "jed.op@deraah.test"), task.id, T0)
    assert e.value.status == 404


def test_one_run_per_account_the_rest_queue_and_cancel_promotes(
        session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    op = principal(session, OPERATOR)
    first, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-001"]).id, T0)
    second, body = svc.request_run(session, op,
                                   robot_task(session, world["cases"]["RYD-002"]).id, T0)
    third, _ = svc.request_run(session, op, robot_task(session, world["cases"]["JED-014"]).id, T0)
    assert (first.status, second.status, third.status) == ("ready", "queued", "queued")
    assert body is None
    assert [svc.queue_position(session, r) for r in (first, second, third)] == [None, 1, 2]
    svc.cancel(session, op, first.id, T0)
    session.refresh(second)
    assert (first.status, second.status, second.launched_at) == ("cancelled", "ready", None)
    assert svc.queue_position(session, third) == 1
    queue = svc.account_queue(session, op, "balady_main", T0)
    assert queue["active"]["id"] == second.id and [q["id"] for q in queue["queued"]] == [third.id]
    svc.cancel(session, principal(session, MANAGER), third.id, T0)   # robots:cancel_any
    assert third.status == "cancelled"


def test_a_running_run_cannot_be_cancelled(session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    op = principal(session, OPERATOR)
    run, body = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-001"]).id,
                                T0)
    token = json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"]
    svc.record_step(session, svc.callback_run(session, run.id, token),
                    {"seq": 10, "name": "open_portal", "status": "running"}, None, T0)
    with pytest.raises(svc.RobotError) as e:
        svc.cancel(session, op, run.id, T0)
    assert e.value.status == 409


# --- Tab closed, timeouts ---------------------------------------------------------------------


def test_missed_heartbeats_fail_the_run_with_tab_closed_and_free_the_account(
        session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    op = principal(session, OPERATOR)
    run, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-001"]).id, T0)
    nxt, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-002"]).id, T0)
    svc.heartbeat(session, op, run.id, T0 + timedelta(seconds=50))
    assert svc.sweep(session, T, T0 + timedelta(seconds=100)) == 0     # 50 s since the last
    assert svc.sweep(session, T, T0 + timedelta(seconds=111)) == 1
    session.refresh(nxt)
    assert (run.status, run.error_code) == ("failed", "TAB_CLOSED")
    assert nxt.status == "ready"


def test_the_pagehide_beacon_fails_the_run_at_once(api_client: TestClient, session: Session,
                                                   world: dict) -> None:
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"]["RYD-001"])
    r = api_client.post(f"/tasks/{task.id}/robot-run", headers=auth(OPERATOR))
    assert r.status_code == 201, r.text
    run_id, launch = r.json()["run_id"], r.json()["launch"]
    assert api_client.post(f"/robot-runs/{run_id}/abandon", content='{"token": "nope"}',
                           headers={"Content-Type": "text/plain"}).status_code == 403
    beacon = json.dumps({"token": launch["launch_token"]})
    for _ in range(2):                                          # idempotent
        assert api_client.post(f"/robot-runs/{run_id}/abandon", content=beacon,
                               headers={"Content-Type": "text/plain"}).status_code == 204
    run = session.get(RobotRun, run_id)
    session.refresh(run)
    assert (run.status, run.error_code) == ("failed", "TAB_CLOSED")
    # The robot may still be running on the PC: its callbacks are refused from now on.
    token = json.loads(launch["input_arguments"]["in_BW_Input"])["callback_token"]
    step = api_client.post(f"/rpa/runs/{run_id}/steps", headers={"Authorization": f"Bearer {token}"},
                           data={"meta": json.dumps({"seq": 10, "name": "open_portal",
                                                     "status": "running"})})
    assert step.status_code == 409


def test_ready_not_started_expires_and_silent_running_run_times_out(
        session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    op = principal(session, OPERATOR)
    first, body = svc.request_run(session, op,
                                  robot_task(session, world["cases"]["RYD-001"]).id, T0)
    second, _ = svc.request_run(session, op,
                                robot_task(session, world["cases"]["RYD-002"]).id, T0)
    token = json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"]
    at = T0 + timedelta(seconds=5)
    svc.record_step(session, svc.callback_run(session, first.id, token),
                    {"seq": 10, "status": "running"}, None, at)
    for beat in range(1, 60):                         # the tab keeps beating, the robot is silent
        svc.heartbeat(session, op, first.id, at + timedelta(seconds=30 * beat))
    assert first.status == "running"
    svc.sweep(session, T, at + timedelta(minutes=30, seconds=1))
    session.refresh(second)
    assert (first.status, first.error_code) == ("failed", "LOCK_TIMEOUT")
    assert second.status == "ready" and second.launched_at is None    # promoted, not launched
    svc.sweep(session, T, second.ready_at + timedelta(minutes=10))
    assert (second.status, second.error_code) == ("expired", "LOCK_TIMEOUT")


# --- Callbacks ---------------------------------------------------------------------------------


def test_callbacks_record_steps_screenshots_and_the_result(
        api_client: TestClient, session: Session, world: dict, storage: MemoryStorage) -> None:
    use_provider(session, "uipath")
    case = world["cases"]["RYD-001"]
    task = robot_task(session, case)
    body = api_client.post(f"/tasks/{task.id}/robot-run", headers=auth(OPERATOR)).json()
    run_id = body["run_id"]
    token = json.loads(body["launch"]["input_arguments"]["in_BW_Input"])["callback_token"]
    bearer = {"Authorization": f"Bearer {token}"}
    url = f"/rpa/runs/{run_id}"

    assert api_client.post(f"{url}/steps", data={"meta": "{}"},
                           headers={"Authorization": "Bearer wrong"}).status_code == 401
    meta = json.dumps({"seq": 10, "name": "open_portal", "status": "success"})
    png = ("s.png", b"\x89PNG\r\n\x1a\n fake image", "image/png")
    for _ in range(2):                                          # idempotent
        r = api_client.post(f"{url}/steps", data={"meta": meta}, files={"screenshot": png},
                            headers=bearer)
        assert r.status_code == 200, r.text
    assert list(storage.objects) == [f"{T}/robot-runs/{run_id}/010-success.png"]
    for shot in (("s.gif", b"GIF89a", "image/gif"),               # type not allowed
                 ("s.png", b"<html><script>x</script>", "image/png")):  # bytes are not PNG
        bad = api_client.post(f"{url}/steps", data={"meta": meta}, files={"screenshot": shot},
                              headers=bearer)
        assert bad.status_code == 422

    output = {"request_number": "R-1", "already_submitted": "false",
              "sadad_bill_number": "B-1", "fee_amount": "100.00", "portal_status": "x"}
    done = {"status": "done", "output": output}
    assert api_client.post(f"{url}/result", json=done, headers=bearer).status_code == 204
    assert api_client.post(f"{url}/result", json=done, headers=bearer).status_code == 204
    other = {"status": "failed", "error_code": "SYSTEM_ERROR", "error_message": "x"}
    assert api_client.post(f"{url}/result", json=other, headers=bearer).status_code == 409
    assert api_client.post(f"{url}/steps", data={"meta": meta},
                           headers=bearer).status_code == 409

    runs = api_client.get(f"/cases/{case.id}/robot-runs", headers=auth(MANAGER)).json()
    assert runs[0]["status"] == "done" and runs[0]["started_at"] is not None
    assert runs[0]["steps"][0]["screenshot_url"].startswith("memory://")
    session.refresh(task)
    assert task.state == "checking"                 # agent_check verifies the robot (P2.3)


def test_done_without_the_output_keys_fails_the_run(session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"]["RYD-001"])
    run, body = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    token = json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"]
    svc.record_result(session, svc.callback_run(session, run.id, token, True),
                      {"status": "done", "output": {"request_number": "R-1"}}, T0)
    assert (run.status, run.error_code) == ("failed", "SYSTEM_ERROR")
    assert "sadad_bill_number" in run.error and task.state == "pending"


def test_a_refused_request_still_keeps_the_sweep(session: Session, session_factory,
                                                world: dict) -> None:
    """heartbeat on a run the sweep just failed: 409, and the failure and the promotion of
    the next run are saved (the request's own session is closed without a commit)."""
    use_provider(session, "uipath")
    op = principal(session, OPERATOR)
    run, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-001"]).id, T0)
    nxt, _ = svc.request_run(session, op, robot_task(session, world["cases"]["RYD-002"]).id, T0)
    ids = (run.id, nxt.id)
    request = session_factory()
    with pytest.raises(svc.RobotError) as e:
        svc.heartbeat(request, principal(request, OPERATOR), ids[0], T0 + timedelta(minutes=2))
    assert e.value.status == 409
    request.close()
    fresh = session_factory()
    assert [(r.status, r.error_code) for r in
            fresh.query(RobotRun).filter(RobotRun.id.in_(ids)).order_by(RobotRun.id)] == [
        ("failed", "TAB_CLOSED"), ("ready", None)]
    fresh.close()


def test_robot_cannot_report_a_platform_error_code(session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    run, body = svc.request_run(session, principal(session, OPERATOR),
                                robot_task(session, world["cases"]["RYD-001"]).id, T0)
    token = json.loads(body["input_arguments"]["in_BW_Input"])["callback_token"]
    with pytest.raises(svc.RobotError) as e:
        svc.record_result(session, svc.callback_run(session, run.id, token, True),
                          {"status": "failed", "error_code": "TAB_CLOSED"}, T0)
    assert e.value.status == 422


# --- The mock robot through the API --------------------------------------------------------


@pytest.mark.parametrize(("scenario", "status", "code"), [
    ("ok", "done", None), ("not_eligible", "failed", "NOT_ELIGIBLE"),
    ("nafath_timeout", "failed", "NAFATH_TIMEOUT"),
])
def test_mock_robot_runs_server_side(api_client: TestClient, session: Session, world: dict,
                                     monkeypatch: pytest.MonkeyPatch, scenario: str,
                                     status: str, code: str | None) -> None:
    monkeypatch.setenv("RPA_MOCK_SCENARIO", scenario)
    case = world["cases"]["RYD-001"]
    task = robot_task(session, case)
    r = api_client.post(f"/tasks/{task.id}/robot-run", headers=auth(OPERATOR))
    assert r.status_code == 201 and r.json()["launch"]["provider"] == "mock"
    [run] = api_client.get(f"/cases/{case.id}/robot-runs", headers=auth(OPERATOR)).json()
    assert (run["status"], run["error_code"]) == (status, code)
    if scenario == "ok":
        assert [s["name"] for s in run["steps"]] == [s.name for s in steps_for("submit_renewal")]
        nafath = next(s for s in run["steps"] if s["name"] == "login_nafath_requested")
        assert nafath["screenshot_url"] is None                 # ID on screen: no screenshot
    # The account is free again.
    assert api_client.get("/portal-accounts/balady_main/queue",
                          headers=auth(OPERATOR)).json()["active"] is None


def test_mock_download_puts_the_license_pdf_in_the_case_documents(
        api_client: TestClient, session: Session, world: dict) -> None:
    case = world["cases"]["RYD-001"]
    task = robot_task(session, case, "download_license")
    assert api_client.post(f"/tasks/{task.id}/robot-run",
                           headers=auth(OPERATOR)).status_code == 201
    docs = api_client.get(f"/cases/{case.id}", headers=auth(MANAGER)).json()["documents"]
    assert [(d["kind"], d["filename"]) for d in docs] == [("license_pdf", "license.pdf")]
    [run] = api_client.get(f"/cases/{case.id}/robot-runs", headers=auth(MANAGER)).json()
    assert run["status"] == "done"


# --- Diagnostics, admin setting, HTTPS -------------------------------------------------------


def test_diagnostics(api_client: TestClient, session: Session, world: dict, grant) -> None:
    grant("viewer@deraah.test", "viewer")
    assert api_client.get("/robots/diagnostics",
                          headers=auth("viewer@deraah.test")).status_code == 403
    r = api_client.get("/robots/diagnostics", headers=auth(MANAGER))
    assert r.status_code == 200, r.text
    d = r.json()
    [account] = d["accounts"]
    assert account["key"] == "balady_main" and account["robot_operator"]["email"] == OPERATOR
    assert account["nafath_owner"]["email"] == MANAGER and account["active"] is None
    assert {x["key"] for x in d["robots"]} == {x.key for x in BALADY.robots}
    assert d["config"]["https"] is False and d["config"]["heartbeat_timeout_seconds"] == 60


def test_admin_sets_the_robot_operator_audited(api_client: TestClient, session: Session,
                                               world: dict, grant) -> None:
    grant(ADMIN, "admin")
    url = "/admin/portal-accounts/balady_main"
    body = {"nafath_owner_user_id": world["manager"], "robot_operator_user_id": world["manager"]}
    r = api_client.put(url, json=body, headers=auth(ADMIN))
    assert r.status_code == 422, r.text
    assert "مشغّل الروبوت" in r.json()["detail"]
    body["robot_operator_user_id"] = world["operator"]
    assert api_client.put(url, json=body, headers=auth(OPERATOR)).status_code == 403
    assert api_client.put(url, json=body, headers=auth(ADMIN)).status_code == 200
    row = session.query(AuditLog).filter_by(action="portal_account.update").one()
    assert row.after == {"nafath_owner_user_id": world["manager"],
                         "robot_operator_user_id": world["operator"]}


def test_production_refuses_http_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    from api.main import check_https
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("WEB_ORIGINS", "https://bw.example.sa")
    monkeypatch.setenv("RPA_CALLBACK_BASE_URL", "http://api.example.sa")
    with pytest.raises(RuntimeError, match="http://api.example.sa"):
        check_https()
    monkeypatch.setenv("RPA_CALLBACK_BASE_URL", "https://api.example.sa")
    check_https()
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("WEB_ORIGINS", "http://localhost:3000")
    check_https()


def test_a_role_added_in_code_can_be_granted_on_an_existing_database(session: Session) -> None:
    """robot_operator is new in P2.2: granting it must not depend on a seed having run."""
    from app.models import Role
    from app.services import audit
    from app.services.users import create_user, ensure_roles, grant_role
    ensure_roles(session, T)
    session.query(Role).filter_by(tenant_id=T, key="robot_operator").delete()
    session.commit()
    user = create_user(session, T, "late.op@deraah.test", None, audit.CLI)
    grant = grant_role(session, T, user.id, "robot_operator", "global", None, audit.CLI)
    assert grant.role_id is not None


def test_steps_and_files_must_belong_to_the_run_action(session: Session, world: dict) -> None:
    use_provider(session, "uipath")
    task = robot_task(session, world["cases"]["RYD-001"])
    run, _ = svc.request_run(session, principal(session, OPERATOR), task.id, T0)
    assert run.action == "submit_renewal"
    with pytest.raises(svc.RobotError) as e:            # 100 = download_license only
        svc.record_step(session, run, {"seq": 100, "status": "success"}, None, T0)
    assert e.value.status == 422
    svc.record_step(session, run, {"seq": 70, "status": "success"}, None, T0)
    with pytest.raises(svc.RobotError, match="مش بترفع ملفات"):
        svc.record_file(session, run, "license_pdf", "l.pdf", "application/pdf", b"%PDF-1.7", T0)


def test_the_queue_costs_the_same_queries_however_long_it_is(session: Session, engine,
                                                             world: dict) -> None:
    """run_item() reads the run's robot, account, requester and branch: loaded with the list,
    not one query per run (review of #16)."""
    from sqlalchemy import event

    op = principal(session, OPERATOR)
    codes = ("RYD-001", "RYD-002", "JED-014")
    counts = []
    for n, code in enumerate(codes, start=1):
        svc.request_run(session, op, robot_task(session, world["cases"][code]).id, T0)
        session.expire_all()
        seen: list[str] = []

        def on_execute(conn, cursor, statement, *_: object, seen: list[str] = seen) -> None:
            seen.append(statement)

        event.listen(engine, "before_cursor_execute", on_execute)
        try:
            queue = svc.account_queue(session, op, "balady_main", T0)
        finally:
            event.remove(engine, "before_cursor_execute", on_execute)
        assert len(queue["queued"]) == n - 1
        counts.append(len(seen))
    assert counts[1] == counts[2]
