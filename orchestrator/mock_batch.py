"""Mock Masar batch robot (docs/rpa/MASAR_ROBOT_CONTRACT.md §7): the daily run of either
action against the platform's batch routes, so tests and the demo cover the contract
without UiPath. It talks HTTP only (an httpx-like client), with its robot client token.

    python -m orchestrator.mock_batch masar_open_request ok   # needs BALADY_API, MASAR_ROBOT_TOKEN

Scenarios: ok (opens / reads "no closure"), uncertain (BRANCH_MATCH_UNCERTAIN for a branch
with no saved Masar name), no_reply, closure. The token is read from the environment and
never printed.
"""
import os
import sys
import uuid
from dataclasses import dataclass, field
from datetime import UTC
from typing import Any, Protocol

from app.timeutil import utc_now

CONTRACT_VERSION = "1"
ROBOT_VERSION = "mock-batch-1"
SCENARIOS = ("ok", "uncertain", "no_reply", "closure")


class Http(Protocol):
    def post(self, url: str, *, headers: dict[str, str], json: dict[str, Any]) -> Any: ...


@dataclass
class MockBatchRobot:
    http: Http
    token: str
    scenario: str = "ok"
    prefix: str = "/api/v1/rpa/batch"
    reported: list[dict[str, Any]] = field(default_factory=list)

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        r = self.http.post(f"{self.prefix}/{path}", json=body,
                           headers={"Authorization": f"Bearer {self.token}"})
        r.raise_for_status()
        return dict(r.json())

    def run(self, action: str, limit: int = 50) -> list[dict[str, Any]]:
        """One daily run: claim, then report each item right after it is handled (§3)."""
        work = self._post(f"{action}/work", {"limit": limit, "request_key": uuid.uuid4().hex})
        verdicts = []
        for item in work["items"]:
            result = self._result(action, item)
            body = {"claim_id": work["claim_id"], "contract_version": CONTRACT_VERSION,
                    "robot_version": ROBOT_VERSION, "items": [result]}
            verdicts += self._post(f"{action}/results", body)["items"]
            self.reported.append(result)
        return verdicts

    def _result(self, action: str, item: dict[str, Any]) -> dict[str, Any]:
        wid = item["work_id"]
        if action == "masar_open_request":
            if self.scenario == "uncertain" and not item["masar_branch_name"]:
                return {"work_id": wid, "status": "failed",
                        "error_code": "BRANCH_MATCH_UNCERTAIN",
                        "candidates": [{"name": item["branch_name"], "score": 0.72}]}
            return {"work_id": wid, "status": "done", "masar_request_no": f"MOCK-{wid}",
                    "masar_branch_name": item["masar_branch_name"] or item["branch_name"],
                    "match_score": 0.95}
        number = item["masar_request_no"]
        if self.scenario == "no_reply":
            return {"work_id": wid, "masar_request_no": number, "status": "no_reply"}
        closure = "yes" if self.scenario == "closure" else "no"
        return {"work_id": wid, "masar_request_no": number, "status": "done",
                "closure": closure, "reply_text": "إفادة تجريبية",
                "replied_at": utc_now().replace(tzinfo=UTC).isoformat(timespec="seconds")}


def main(argv: list[str]) -> int:
    import httpx
    action = argv[1] if len(argv) > 1 else "masar_open_request"
    scenario = argv[2] if len(argv) > 2 else "ok"
    if scenario not in SCENARIOS:
        print("scenario: " + ", ".join(SCENARIOS))
        return 2
    base = os.getenv("BALADY_API", "http://127.0.0.1:8000")
    with httpx.Client(base_url=base, timeout=30) as http:
        robot = MockBatchRobot(http, os.environ["MASAR_ROBOT_TOKEN"], scenario)
        for v in robot.run(action):
            print(v["work_id"], v["verdict"], v.get("detail") or "")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
