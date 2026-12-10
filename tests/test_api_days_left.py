"""`days_left` in every API response counts from today in Riyadh, not the server's UTC date.

At 21:30 UTC it is already 00:30 the next day in Riyadh (UTC+3): a license expiring on the
10th has 1 day left, not 2. web/ shows `days_left` as it comes.
"""
import re
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import timeutil
from app.services import demo
from app.services.demo import demo_seed
from tests.conftest import auth

MANAGER = "licensing.manager@deraah.test"


def _with_days_left(value: Any) -> Iterator[dict]:
    """Every object in a JSON value that has both `days_left` and `expiry_date`."""
    if isinstance(value, dict):
        if "days_left" in value and "expiry_date" in value:
            yield value
        for item in value.values():
            yield from _with_days_left(item)
    elif isinstance(value, list):
        for item in value:
            yield from _with_days_left(item)


@pytest.mark.parametrize(("utc", "riyadh_day"), [
    (datetime(2026, 12, 8, 21, 30), date(2026, 12, 9)),      # 00:30 in Riyadh: the next day
    (datetime(2026, 12, 8, 20, 59), date(2026, 12, 8)),      # 23:59 in Riyadh: the same day
], ids=["21:30-utc", "20:59-utc"])
def test_days_left_counts_from_the_riyadh_date(api_client: TestClient, session: Session,
                                               memory_storage: object,
                                               monkeypatch: pytest.MonkeyPatch, utc: datetime,
                                               riyadh_day: date) -> None:
    ids = demo_seed(session, now=utc)
    monkeypatch.setattr(timeutil, "utc_now", lambda: utc)
    paths = [("/assets", demo.DEMO_ADMIN), ("/licenses", demo.DEMO_ADMIN),
             ("/dashboard/summary", demo.DEMO_ADMIN), ("/cases", demo.DEMO_ADMIN),
             *[(f"/cases/{i}", demo.DEMO_ADMIN) for i in ids.values()],
             ("/me/tasks", MANAGER)]
    checked: set[str] = set()
    for path, user in paths:
        r = api_client.get(path, headers=auth(user))
        assert r.status_code == 200, (path, r.text)
        for item in _with_days_left(r.json()):
            expected = (date.fromisoformat(item["expiry_date"]) - riyadh_day).days
            assert item["days_left"] == expected, (path, item)
            checked.add(re.sub(r"\d+", "{id}", path))
    assert {"/assets", "/licenses", "/cases", "/cases/{id}", "/me/tasks"} <= checked, checked
