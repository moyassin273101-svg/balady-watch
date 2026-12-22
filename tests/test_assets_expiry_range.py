"""GET /assets: the expiry range (expires_from / expires_to, inclusive) and the contract's
order (expiry_date, then id), for the web calendar (#139). Fake data."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Asset, Branch, Company
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import auth

ADMIN, SCOPED = "admin@range.test", "scoped@range.test"
DAY = date(2027, 3, 1)


@pytest.fixture
def assets(session: Session, grant) -> dict[str, Branch]:  # noqa: ANN001
    co = Company(tenant_id=T, name="Range Retail")
    session.add(co)
    session.flush()
    a, b = (Branch(tenant_id=T, company_id=co.id, code=c, name=f"فرع {c}") for c in ("R-1",
                                                                                    "R-2"))
    session.add_all([a, b])
    session.flush()
    for i, (branch, left) in enumerate([(a, -1), (a, 0), (b, 0), (a, 30), (b, 31), (a, 0)]):
        session.add(Asset(tenant_id=T, branch_id=branch.id, kind="balady", number=f"RNG-{i}",
                          expiry_date=DAY + timedelta(days=left), status="active"))
    session.commit()
    grant(ADMIN, "admin")
    grant(SCOPED, "licensing_manager", "branch", "R-1")
    return {"a": a, "b": b}


def _get(client: TestClient, who: str = ADMIN, **params: str) -> list[dict]:
    r = client.get("/api/v1/assets", params={"limit": 200, **params}, headers=auth(who))
    assert r.status_code == 200, r.text
    assert int(r.headers["X-Total-Count"]) == len(r.json())
    return r.json()


def test_the_range_is_inclusive_and_ordered(api_client: TestClient,
                                            assets: dict[str, Branch]) -> None:
    items = _get(api_client, expires_from=str(DAY), expires_to=str(DAY + timedelta(days=30)))
    days = [date.fromisoformat(i["expiry_date"]) for i in items]
    assert days == sorted(days) and days[0] == DAY and days[-1] == DAY + timedelta(days=30)
    assert len(items) == 4
    same_day = [i["id"] for i in items if i["expiry_date"] == str(DAY)]
    assert same_day == sorted(same_day)                 # then id ascending


def test_one_bound_only(api_client: TestClient, assets: dict[str, Branch]) -> None:
    assert len(_get(api_client, expires_from=str(DAY + timedelta(days=1)))) == 2
    assert len(_get(api_client, expires_to=str(DAY - timedelta(days=1)))) == 1


def test_the_range_stays_in_the_callers_scope(api_client: TestClient,
                                              assets: dict[str, Branch]) -> None:
    items = _get(api_client, SCOPED, expires_from=str(DAY), expires_to=str(DAY))
    assert len(items) == 2 and {i["branch_code"] for i in items} == {"R-1"}


@pytest.mark.parametrize("params", [{"expires_from": "2027-03-02", "expires_to": "2027-03-01"},
                                    {"expires_from": "not-a-date"},
                                    {"expires_to": "2027-02-30"}])
def test_bad_ranges_are_422(api_client: TestClient, assets: dict[str, Branch],
                            params: dict[str, str]) -> None:
    r = api_client.get("/api/v1/assets", params=params, headers=auth(ADMIN))
    assert r.status_code == 422


def test_the_order_is_in_the_contract() -> None:
    from api.main import app
    op = app.openapi()["paths"]["/api/v1/assets"]["get"]
    assert "`expiry_date` ascending" in op["description"]
    names = {p["name"] for p in op["parameters"]}
    assert {"expires_from", "expires_to"} <= names
