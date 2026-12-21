"""The mock Masar batch robot drives the real batch routes end to end (contract §7),
over the test client: no network."""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Case, MasarRequest
from orchestrator.mock_batch import MockBatchRobot
from tests import test_masar_batch as batch
from tests.test_masar_batch import OPEN, READ, _task

case, token = batch.case, batch.token      # the fixtures, shared with test_masar_batch


def test_the_mock_robot_opens_then_reads_the_reply(api_client: TestClient, session: Session,
                                                   case: Case, token: str) -> None:
    robot = MockBatchRobot(api_client, token)
    assert [v["verdict"] for v in robot.run(OPEN)] == ["recorded"]
    assert [v["verdict"] for v in robot.run(READ)] == ["recorded"]
    session.expire_all()
    request = session.query(MasarRequest).one()
    assert request.request_no.startswith("MOCK-") and request.closure is False
    assert _task(session, case, READ).outcome == "no_closure"


def test_the_mock_robot_reports_an_uncertain_branch(api_client: TestClient, session: Session,
                                                    case: Case, token: str) -> None:
    robot = MockBatchRobot(api_client, token, scenario="uncertain")
    assert [v["verdict"] for v in robot.run(OPEN)] == ["recorded"]
    session.expire_all()
    assert _task(session, case, OPEN).state == "escalated"
    assert robot.reported[0]["error_code"] == "BRANCH_MATCH_UNCERTAIN"



def test_the_mock_robot_reports_no_reply_then_closure(api_client: TestClient,
                                                      session: Session, case: Case,
                                                      token: str) -> None:
    MockBatchRobot(api_client, token).run(OPEN)
    assert [v["verdict"] for v in MockBatchRobot(api_client, token, "no_reply").run(READ)] == [
        "acknowledged"]
    assert [v["verdict"] for v in MockBatchRobot(api_client, token, "closure").run(READ)] == [
        "recorded"]
    session.expire_all()
    assert session.query(MasarRequest).one().closure is True
