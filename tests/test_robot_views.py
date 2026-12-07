"""Robot read models (app.services.robot_views): what the lists cost."""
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
    world,
)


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
    assert {x["key"] for x in d["robots"]} == {x.key for x in BALADY.robots}
    assert d["config"]["https"] is False and d["config"]["heartbeat_timeout_seconds"] == 60
