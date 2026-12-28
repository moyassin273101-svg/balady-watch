"""Robot read models (app.services.robot_views): what the lists cost."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.portals.adapters.balady import ADAPTER as BALADY
from app.services import robot_views as views
from app.services import robots as svc

from .conftest import auth
from .test_robots import (  # noqa: F401 - storage and world are fixtures
    MANAGER,
    OPERATOR,
    T0,
    principal,
    robot_task,
    storage,
    use_provider,
    world,
)

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")


def test_the_queue_costs_the_same_queries_however_long_it_is(session: Session, engine,
                                                             world: dict) -> None:  # noqa: F811
    """run_item() reads the run's robot, account, requester and branch: loaded with the list,
    not one query per run (review of #16)."""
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
            queue = views.account_queue(session, op, "balady_main", T0)
        finally:
            event.remove(engine, "before_cursor_execute", on_execute)
        assert len(queue["queued"]) == n - 1
        counts.append(len(seen))
    assert counts[1] == counts[2]


def test_diagnostics(api_client: TestClient, session: Session, world: dict,  # noqa: F811
                     grant) -> None:
    grant("viewer@deraah.test", "viewer")
    assert api_client.get("/robots/diagnostics",
                          headers=auth("viewer@deraah.test")).status_code == 403
    r = api_client.get("/robots/diagnostics", headers=auth(MANAGER))
    assert r.status_code == 200, r.text
    d = r.json()
    [account] = d["accounts"]
    assert account["key"] == "balady_main" and account["robot_operator"]["email"] == OPERATOR
    assert account["nafath_owner"]["email"] == MANAGER and account["active"] is None
    assert {x["key"] for x in d["robots"]} == {      # no Masar robot without masar_main
        x.key for x in BALADY.robots if BALADY.account_of(x) == "balady_main"}
    assert d["config"]["https"] is False and d["config"]["heartbeat_timeout_seconds"] == 60


def test_can_cancel_is_for_the_operator_and_cancel_any_while_the_run_can_be_cancelled(
        api_client: TestClient, session: Session, world: dict, grant) -> None:  # noqa: F811
    """`can_cancel` shows the cancel button; it answers exactly what cancel() would allow."""
    use_provider(session, "uipath")             # runs stay ready/queued: no mock robot
    grant("viewer@deraah.test", "viewer")
    grant("admin@deraah.test", "admin")
    case, other = world["cases"]["RYD-001"], world["cases"]["RYD-002"]
    op = principal(session, OPERATOR)
    # The real clock: the API sweeps with it, and a run from the past would have expired.
    ready, _ = svc.request_run(session, op, robot_task(session, case).id)
    queued, _ = svc.request_run(session, op, robot_task(session, other).id)

    def flags(email: str, case_id: int) -> list[bool]:
        runs = api_client.get(f"/cases/{case_id}/robot-runs", headers=auth(email)).json()
        return [r["can_cancel"] for r in runs]

    for email in (OPERATOR, MANAGER, "admin@deraah.test"):       # operator / cancel_any
        assert flags(email, case.id) == [True] and flags(email, other.id) == [True]
    assert flags("viewer@deraah.test", case.id) == [False]
    queue = api_client.get("/portal-accounts/balady_main/queue", headers=auth(MANAGER)).json()
    assert (queue["active"]["can_cancel"], queue["queued"][0]["can_cancel"]) == (True, True)

    # What the flag promises is what cancel() does.
    assert api_client.post(f"/robot-runs/{queued.id}/cancel",
                           headers=auth("viewer@deraah.test")).status_code == 403
    assert api_client.post(f"/robot-runs/{queued.id}/cancel",
                           headers=auth(MANAGER)).status_code == 204
    assert flags(MANAGER, other.id) == [False]                    # cancelled: nothing to cancel
    ready.status = "running"                                      # the robot started
    session.commit()
    assert flags(OPERATOR, case.id) == [True] and flags(MANAGER, case.id) == [True]
    assert flags("viewer@deraah.test", case.id) == [False]
    assert api_client.post(f"/robot-runs/{ready.id}/cancel",
                           headers=auth(MANAGER)).status_code == 204
    assert flags(OPERATOR, case.id) == [False]                    # cancelled: finished
    assert api_client.post(f"/robot-runs/{ready.id}/cancel",
                           headers=auth(MANAGER)).status_code == 409
