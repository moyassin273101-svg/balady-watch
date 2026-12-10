"""The mock robot run server-side (RPA_PROVIDER_DEFAULT=mock): the same checks as the HTTP
callbacks, without a browser or UiPath."""
import json
import logging
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RobotRun
from app.services import robot_results, robots
from app.services.robot_errors import RobotError
from orchestrator.mock import MockRobot

log = logging.getLogger("balady_watch.robots")


class _ServiceCallbacks:
    """orchestrator.mock.Callbacks over the same checks as the HTTP callbacks."""

    def __init__(self, session: Session, run_id: int, token: str) -> None:
        self.session, self.run_id, self.token = session, run_id, token

    def _run(self, allow_finished: bool = False) -> RobotRun:
        return robots.callback_run(self.session, self.run_id, self.token, allow_finished)

    def step(self, meta: dict[str, Any], screenshot: tuple[bytes, str] | None) -> None:
        robots.record_step(self.session, self._run(), meta, screenshot)

    def file(self, kind: str, filename: str, content_type: str, data: bytes) -> int:
        return robots.record_file(self.session, self._run(), kind, filename, content_type, data).id

    def result(self, body: dict[str, Any]) -> None:
        robot_results.record_result(self.session, self._run(allow_finished=True), body)


def run_mock(session: Session, tenant_id: str, run_id: int, launch: dict[str, Any],
             today: date | None = None) -> None:
    """Run the mock robot for a `ready` mock run (server-side, after the response). `today`
    pins the robot's day (the demo's clock); default: the Riyadh date."""
    s = robots.rpa_settings()
    inputs = json.loads(launch["input_arguments"]["in_BW_Input"])
    run = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tenant_id, RobotRun.id == run_id)).first()
    if run is None:                    # deleted test data, or a wrong id
        log.warning("mock robot run %s not found", run_id)
        return
    try:
        MockRobot(s.mock_scenario, s.mock_step_seconds, today=today).run(
            run.action, inputs, _ServiceCallbacks(session, run_id, inputs["callback_token"]))
    except RobotError as e:            # e.g. the run was cancelled meanwhile
        session.rollback()
        log.warning("mock robot run %s stopped: %s", run_id, e.message)
