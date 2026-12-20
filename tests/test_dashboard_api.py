"""The license dashboard API (docs/features/license-dashboard-api.md): one band per license,
grouped counts, the action list, and that a card's count equals its list total. Fake data."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models import Asset, Branch, Company, Region
from app.services import bands
from app.services.action_list import action_list
from app.services.case_opening import open_due_cases
from app.services.license_dashboard import dashboard
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today, utc_now

from .conftest import auth
from .steps import open_task

ADMIN, CENTRAL = "admin@dash.test", "central@dash.test"


def test_one_band_per_license_first_match_wins() -> None:
    day = date(2026, 12, 15)
    cases = [("active", -1, "expired"), ("active", 0, "d0_30"), ("active", 30, "d0_30"),
             ("active", 31, "d31_60"), ("active", 60, "d31_60"), ("active", 61, "d61_90"),
             ("active", 90, "d61_90"), ("active", 91, "valid"), ("renewing", 5, "d0_30"),
             ("expired", 200, "expired"), ("suspended", -10, "suspended"),
             ("cancelled", 5, "cancelled"), ("in_renewal", 5, "in_renewal"),
             ("in_renewal", 200, "in_renewal"), ("in_renewal", -2, "expired")]
    for status, left, band in cases:
        assert bands.band_of(status, day + timedelta(days=left), day) == band, (status, left)
    info = {b["key"]: b for b in bands.describe(day)}
    assert [b["key"] for b in bands.describe(day)] == list(bands.BANDS)
    assert (info["d31_60"]["min_days"], info["d31_60"]["max_days"]) == (31, 60)
    assert info["valid"]["from_date"] == day + timedelta(days=91)


@pytest.fixture
def org(session: Session, grant) -> dict:  # noqa: ANN001
    co = Company(tenant_id=T, name="Test Retail")
    central = Region(tenant_id=T, code="central", name="الوسطى")
    western = Region(tenant_id=T, code="western", name="الغربية")
    session.add_all([co, central, western])
    session.flush()
    made = {}
    for code, region in (("TST-1", central), ("TST-2", western), ("TST-3", None)):
        made[code] = Branch(tenant_id=T, company_id=co.id, code=code, name=f"فرع {code}",
                            region_id=region.id if region else None)
    made["TST-9"] = Branch(tenant_id=T, company_id=co.id, code="TST-9", name="مغلق",
                           region_id=central.id, is_active=False)
    session.add_all(made.values())
    session.flush()
    today = riyadh_today()

    def lic(branch: str, kind: str, left: int, status: str = "active", **kw: object) -> Asset:
        asset = Asset(tenant_id=T, branch_id=made[branch].id, kind=kind, number=f"N-{left}",
                      expiry_date=today + timedelta(days=left), status=status, **kw)
        session.add(asset)
        return asset

    lic("TST-1", "balady", -5)                       # expired
    lic("TST-1", "civil_defense", 10)                # d0_30
    lic("TST-1", "signboard", 45, "suspended")       # suspended wins over the window
    lic("TST-2", "balady", 75)                       # d61_90
    lic("TST-2", "civil_defense", 400)               # valid
    lic("TST-2", "signboard", 400, "cancelled")
    lic("TST-3", "balady", 40)                       # d31_60, no region
    lic("TST-3", "civil_defense", 5, superseded_at=utc_now())   # archived: out
    lic("TST-9", "balady", -1)                       # deactivated branch: out
    session.commit()
    grant(ADMIN, "admin")
    grant(CENTRAL, "licensing_manager", "region", "central")
    return {k: b.id for k, b in made.items()}


def test_counts_by_band_region_branch_and_kind(api_client: TestClient, org: dict) -> None:
    r = api_client.get("/api/v1/dashboard/licenses", headers=auth(ADMIN))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["as_of"] == riyadh_today().isoformat()
    assert body["totals"] == {"cancelled": 1, "suspended": 1, "expired": 1, "in_renewal": 0,
                              "d0_30": 1,
                              "d31_60": 1, "d61_90": 1, "valid": 1}
    assert body["total"] == 7 and body["scope"]["all"] is True
    regions = {g["key"]: g for g in body["by_region"]}
    assert set(regions) == {"central", "western", "-"}
    assert regions["-"]["label"] == "بدون منطقة" and regions["-"]["counts"]["d31_60"] == 1
    assert regions["central"]["total"] == 3
    assert {g["key"]: g["region_code"] for g in body["by_branch"]} == {
        "TST-1": "central", "TST-2": "western", "TST-3": None}
    assert {g["key"]: g["total"] for g in body["by_kind"]} == {
        "balady": 3, "civil_defense": 2, "signboard": 2}
    assert [b["key"] for b in body["bands"]] == list(bands.BANDS)
    one = api_client.get("/api/v1/dashboard/licenses", params={"region": "-"},
                         headers=auth(ADMIN)).json()
    assert (one["total"], one["scope"]["branches"], one["scope"]["all"]) == (1, 1, False)


def test_a_card_count_equals_its_list_total(api_client: TestClient, org: dict) -> None:
    for region in (None, "central", "-"):
        params = {"region": region} if region else {}
        counts = api_client.get("/api/v1/dashboard/licenses", params=params,
                                headers=auth(ADMIN)).json()["totals"]
        for band, n in counts.items():
            listed = api_client.get("/api/v1/assets", params={**params, "band": band},
                                    headers=auth(ADMIN))
            assert listed.status_code == 200, listed.text
            assert int(listed.headers["X-Total-Count"]) == n, (region, band)
    assert api_client.get("/api/v1/assets", params={"band": "soon"},
                          headers=auth(ADMIN)).status_code == 422


def test_the_dashboard_is_scoped(api_client: TestClient, org: dict) -> None:
    body = api_client.get("/api/v1/dashboard/licenses", headers=auth(CENTRAL)).json()
    assert body["total"] == 3 and body["scope"]["all"] is False
    assert body["scope"]["regions"] == [{"code": "central", "name": "الوسطى"}]
    other = api_client.get("/api/v1/dashboard/licenses", params={"region": "western"},
                           headers=auth(CENTRAL)).json()
    assert other["total"] == 0                                  # outside: empty, no leak
    actions = api_client.get("/api/v1/dashboard/actions", headers=auth(CENTRAL)).json()
    assert {i["branch_code"] for i in actions["items"]} == {"TST-1"}
    for path in ("/api/v1/dashboard/licenses", "/api/v1/dashboard/actions"):
        assert api_client.get(path).status_code == 401
        assert api_client.get(path, params={"region": "x y"},
                              headers=auth(ADMIN)).status_code == 422


def test_the_action_list_is_ranked_and_paged(api_client: TestClient, session: Session,
                                             org: dict) -> None:
    opened = open_due_cases(session, riyadh_today())
    case = next(c for c in opened if c.asset.branch.code == "TST-2")   # balady, 75 days
    for other in opened:                         # keep one running case
        if other is not case:
            other.state = "closed"
    task = open_task(case)
    task.state, task.due_at = "assigned", utc_now() - timedelta(hours=1)
    session.commit()
    page = api_client.get("/api/v1/dashboard/actions", params={"limit": 3},
                          headers=auth(ADMIN)).json()
    items = page["items"]
    assert [i["rank"] for i in items] == sorted(i["rank"] for i in items)
    assert items[0]["reason"] == "expired_no_case" and items[0]["target"]["type"] == "asset"
    assert len(items) == 3 and page["total"] > 3
    everything = api_client.get("/api/v1/dashboard/actions", params={"limit": 100},
                                headers=auth(ADMIN)).json()["items"]
    reasons = [i["reason"] for i in everything]
    assert {"suspended", "cancelled"} <= set(reasons)
    assert "TST-9" not in {i["branch_code"] for i in everything}
    late = next(i for i in everything if i["reason"] == "overdue_task")
    assert late["target"] == {"type": "case", "id": case.id} and late["task_id"] == task.id
    assert reasons.index("cancelled") < reasons.index("overdue_task")


def test_the_query_count_does_not_grow_with_branches(session: Session, org: dict) -> None:
    def queries() -> int:
        seen: list[str] = []
        bind = session.get_bind()
        listener = lambda *a, **k: seen.append(a[2])  # noqa: E731
        event.listen(bind, "before_cursor_execute", listener)
        try:
            session.expire_all()
            dashboard(session, T, None, None)
            action_list(session, T, None, None, limit=50)
        finally:
            event.remove(bind, "before_cursor_execute", listener)
        return len(seen)

    few = queries()
    co = session.query(Company).first()
    for n in range(30):
        b = Branch(tenant_id=T, company_id=co.id, code=f"TST-X{n}", name="فرع")
        session.add(b)
        session.flush()
        session.add(Asset(tenant_id=T, branch_id=b.id, kind="balady", number=f"X{n}",
                          expiry_date=riyadh_today() + timedelta(days=n), status="active"))
    session.commit()
    assert queries() == few


def test_get_branches_returns_the_region(api_client: TestClient, org: dict) -> None:
    listed = {b["code"]: b for b in api_client.get("/api/v1/branches",
                                                   headers=auth(ADMIN)).json()}
    assert listed["TST-1"]["region"]["code"] == "central"
    assert listed["TST-3"]["region"] is None and "TST-9" not in listed
