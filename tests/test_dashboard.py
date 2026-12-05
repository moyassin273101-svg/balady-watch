"""Tests for dashboard queries, demo seed and uncertain-field detection."""
from datetime import date

import pytest

from app.models import Branch, License, RenewalJob
from app.services import dashboard as d
from app.services.licenses import REVIEW_FIELDS, uncertain_fields
from app.services.seed import SeedError, seed_demo
from tests.conftest import TODAY


@pytest.mark.parametrize(("days", "state"), [(-1, "expired"), (0, "critical"), (7, "critical"),
                                             (8, "due_30"), (30, "due_30"), (31, "due_90"),
                                             (90, "due_90"), (91, "ok")])
def test_license_state(days, state):
    assert d.license_state(days) == state


def test_kpis(session, add_license):
    add_license("balady", -2)
    add_license("civil_defense", 0)
    add_license("commercial_register", 30)
    add_license("signboard", 31, status="renewing")
    k = d.kpis(session, TODAY)
    assert k == d.Kpis(total=4, expired=1, due_30=2, renewing=1)


def test_action_items_sorted_most_severe_first(session, add_license):
    add_license("commercial_register", 25)   # escalate
    add_license("signboard", 3)              # critical
    add_license("other", -10)                # critical, expired
    add_license("civil_defense", 50)         # warn, no deps -> excluded
    add_license("balady", 80)                # info, but CD expires before -> included
    items = d.action_items(session, TODAY)
    assert [(i.type, i.level) for i in items] == [
        ("other", "critical"), ("signboard", "critical"),
        ("commercial_register", "escalate"), ("balady", "info"),
    ]
    assert items[-1].dependency_issues


def test_license_rows_filters(session, add_license):
    add_license("balady", -1)
    add_license("civil_defense", 200)
    assert len(d.license_rows(session, TODAY)) == 2
    assert [r.type for r in d.license_rows(session, TODAY, state="expired")] == ["balady"]
    assert [r.type for r in d.license_rows(session, TODAY, type_="civil_defense")] == ["civil_defense"]
    assert d.license_rows(session, TODAY, city="جدة") == []
    assert d.cities(session) == ["الرياض"]


def test_dependency_warnings(session, add_license):
    add_license("balady", 100)
    warnings = d.dependency_warnings(session)
    assert len(warnings) == 1
    assert "لا توجد شهادة دفاع مدني" in warnings[0].issues[0]


def test_seed_demo(session):
    n = seed_demo(session, today=TODAY)
    assert n == 20
    assert session.query(Branch).count() == 20
    assert len(d.cities(session)) >= 15
    k = d.kpis(session, TODAY)
    assert k.expired >= 3 and k.due_30 >= 5 and k.renewing == 3
    assert session.query(RenewalJob).count() == 3
    assert d.dependency_warnings(session)
    states = {r.state for r in d.license_rows(session, TODAY)}
    assert states == set(d.STATE_AR)


def test_seed_refuses_when_data_exists_and_reset_works(session):
    seed_demo(session, today=TODAY)
    with pytest.raises(SeedError):
        seed_demo(session, today=TODAY)
    seed_demo(session, today=TODAY, reset=True)
    assert session.query(Branch).count() == 20
    assert session.query(License).count() > 20


def test_uncertain_fields():
    full = {"type": "balady", "number": "1", "issue_date": "2025-01-01",
            "expiry_date": "2026-01-01", "confidence": 0.95}
    assert uncertain_fields(full) == set()
    assert uncertain_fields({**full, "uncertain_fields": ["expiry_date", "city"]}) == {"expiry_date"}
    assert uncertain_fields({**full, "number": None}) == {"number"}
    assert uncertain_fields({**full, "confidence": 0.4}) == set(REVIEW_FIELDS)
    assert uncertain_fields({**full, "confidence": None}) == set(REVIEW_FIELDS)
