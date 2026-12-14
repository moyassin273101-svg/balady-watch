"""Tenant isolation: services only read and write rows of the requested tenant."""
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import Alert, Branch, Company, License, RenewalJob, Tenant
from app.services import dashboard
from app.services.checks import run_checks
from app.services.import_cli import import_excel
from app.services.importer import write_template
from app.services.licenses import create_from_extraction
from app.services.seed import seed_demo
from app.services.tenants import UnknownTenantError, ensure_tenant
from app.tenancy import DEFAULT_TENANT_ID, current_tenant

from .conftest import TODAY

OTHER = "other-co"


def _other_tenant_branch(session: Session) -> Branch:
    session.add(Tenant(id=OTHER, name="Other"))
    co = Company(tenant_id=OTHER, name="Other Retail")
    session.add(co)
    session.flush()
    b = Branch(tenant_id=OTHER, company_id=co.id, code="RYD-001", name="فرع آخر", city="جدة")
    session.add(b)
    session.flush()
    session.add(License(tenant_id=OTHER, branch_id=b.id, type="balady", number="X-1",
                        expiry_date=TODAY + timedelta(days=3)))
    session.commit()
    return b


def test_current_tenant_defaults_and_env(monkeypatch) -> None:
    monkeypatch.delenv("DEFAULT_TENANT", raising=False)
    assert current_tenant() == DEFAULT_TENANT_ID
    assert current_tenant("acme") == "acme"
    monkeypatch.setenv("DEFAULT_TENANT", "acme")
    assert current_tenant() == "acme"


def test_run_checks_ignores_other_tenants(session, add_license) -> None:
    add_license("balady", 20)
    _other_tenant_branch(session)

    alerts = run_checks(session, today=TODAY)

    assert [a.tenant_id for a in alerts] == [DEFAULT_TENANT_ID]
    # Same-day dedupe is per tenant too: a second run adds nothing.
    assert run_checks(session, today=TODAY) == []
    assert session.query(Alert).filter_by(tenant_id=OTHER).count() == 0
    assert session.query(RenewalJob).filter_by(tenant_id=OTHER).count() == 0
    jobs = session.query(RenewalJob).all()
    assert [j.tenant_id for j in jobs] == [DEFAULT_TENANT_ID]


def test_dashboard_queries_are_scoped(session, add_license) -> None:
    add_license("balady", 5)
    _other_tenant_branch(session)

    assert dashboard.kpis(session, TODAY).total == 1
    assert dashboard.kpis(session, TODAY, tenant_id=OTHER).total == 1
    assert [r.city for r in dashboard.license_rows(session, TODAY)] == ["الرياض"]
    assert dashboard.cities(session) == ["الرياض"]
    assert dashboard.cities(session, tenant_id=OTHER) == ["جدة"]
    assert all(i.city == "الرياض" for i in dashboard.action_items(session, TODAY))


def test_importer_matches_branches_within_tenant(session, branch, tmp_path) -> None:
    other = _other_tenant_branch(session)
    path = write_template(tmp_path / "in.xlsx",
                          [["RYD-001", "", "", "بلدي", "N-9", "2027-05-01"]])

    report = import_excel(session, path)

    assert report.branches_created == 0 and report.licenses_created == 1
    created = session.query(License).filter_by(number="N-9").one()
    assert created.tenant_id == DEFAULT_TENANT_ID
    assert created.branch_id == branch.id != other.id


def test_new_rows_take_the_branch_tenant(session) -> None:
    other = _other_tenant_branch(session)
    lic = create_from_extraction(session, other, {"type": "signboard", "expiry_date": "2027-01-01"})
    assert lic.tenant_id == OTHER


def test_seed_creates_tenant_and_scopes_rows(session) -> None:
    session.query(Tenant).delete()
    session.commit()
    seed_demo(session, today=TODAY)
    assert session.get(Tenant, DEFAULT_TENANT_ID) is not None
    assert {b.tenant_id for b in session.query(Branch).all()} == {DEFAULT_TENANT_ID}


def test_ensure_tenant_returns_existing_and_refuses_unknown(session) -> None:
    assert ensure_tenant(session).id == DEFAULT_TENANT_ID
    with pytest.raises(UnknownTenantError, match="acme"):
        ensure_tenant(session, "acme")
    assert session.query(Tenant).count() == 1


def test_ensure_tenant_creates_only_the_default(session) -> None:
    session.query(Tenant).delete()
    session.commit()
    assert ensure_tenant(session).name == "Deraah"


def test_import_into_unknown_tenant_fails(session, tmp_path) -> None:
    path = write_template(tmp_path / "in.xlsx", [["RYD-9", "x", "", "بلدي", "1", "2027-01-01"]])
    with pytest.raises(UnknownTenantError):
        import_excel(session, path, tenant_id="typo-tenant")


def test_seed_reset_with_unknown_tenant_deletes_nothing(session, add_license) -> None:
    add_license("balady", 20)
    with pytest.raises(UnknownTenantError, match="لم يُحذف شيء"):
        seed_demo(session, today=TODAY, reset=True, tenant_id="typo-tenant")
    assert session.query(License).count() == 1
