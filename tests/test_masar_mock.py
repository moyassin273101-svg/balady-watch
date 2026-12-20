"""The mock Masar batch robot drives the real batch routes end to end (contract §7), and
the "run the robot" button refuses a step that the daily batch robot serves."""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Case, MasarRequest, RobotDefinition
from orchestrator.mock_batch import MockBatchRobot
from tests.conftest import auth
from tests.test_masar_batch import OPEN, READ, _task, case, token  # noqa: F401

ADMIN = "admin@deraah.test"


def test_the_mock_robot_opens_then_reads_the_reply(api_client: TestClient, session: Session,
                                                   case: Case, token: str) -> None:  # noqa: F811
    robot = MockBatchRobot(api_client, token)
    assert [v["verdict"] for v in robot.run(OPEN)] == ["recorded"]
    assert [v["verdict"] for v in robot.run(READ)] == ["recorded"]
    session.expire_all()
    request = session.query(MasarRequest).one()
    assert request.request_no.startswith("MOCK-") and request.closure is False
    assert _task(session, case, READ).outcome == "no_closure"


def test_the_mock_robot_reports_an_uncertain_branch(api_client: TestClient, session: Session,
                                                    case: Case, token: str) -> None:  # noqa: F811
    robot = MockBatchRobot(api_client, token, scenario="uncertain")
    assert [v["verdict"] for v in robot.run(OPEN)] == ["recorded"]
    session.expire_all()
    assert _task(session, case, OPEN).state == "escalated"
    assert robot.reported[0]["error_code"] == "BRANCH_MATCH_UNCERTAIN"


def test_the_robot_button_refuses_a_batch_step(api_client: TestClient, session: Session,
                                               grant, case: Case) -> None:  # noqa: ANN001, F811
    grant(ADMIN, "admin")
    task = _task(session, case, OPEN)
    # The case names its robot (a non-renewal link): the Masar adapter wiring is PR 3b.
    case.trigger = "suspended"
    case.robot_definition_id = session.query(RobotDefinition).filter_by(action=OPEN).one().id
    session.commit()
    r = api_client.post(f"/api/v1/tasks/{task.id}/robot-run", headers=auth(ADMIN))
    assert r.status_code == 409, r.text
    assert "الدفعة اليومية" in r.json()["detail"]
