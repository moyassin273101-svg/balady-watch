"""License intake on a real Postgres (integration): the branch lock that keeps one current
license per branch and kind when two people confirm at the same moment."""
import threading
from datetime import timedelta

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.migrations import upgrade_to_head
from app.models import Asset, Branch, Company, LicenseDraft, User
from app.services import audit, intake
from app.services.access import load_principal
from app.services.users import create_user, grant_role
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today, utc_now

pytestmark = pytest.mark.integration


def test_two_confirms_at_once_leave_one_current_license(pg_engine: Engine) -> None:
    upgrade_to_head(pg_engine)
    now = utc_now()
    with Session(pg_engine) as s:
        company = Company(tenant_id=T, name="Test Retail")
        s.add(company)
        s.flush()
        branch = Branch(tenant_id=T, company_id=company.id, code="RYD-001", name="فرع العليا")
        s.add(branch)
        user = create_user(s, T, "admin@intake.test", None, audit.CLI)
        grant_role(s, T, user.id, "admin", "global", None, audit.CLI)
        s.flush()
        drafts = [LicenseDraft(tenant_id=T, created_by=user.id, branch_id=branch.id,
                               s3_key=f"{T}/license-intake/fake-{n}.pdf", filename="c.pdf",
                               content_type="application/pdf", size=9, extracted={},
                               created_at=now, expires_at=now + timedelta(hours=1))
                  for n in range(2)]
        s.add_all(drafts)
        s.commit()
        user_id, draft_ids = user.id, [d.id for d in drafts]

    errors: list[BaseException] = []
    start = threading.Barrier(2)

    def confirm(n: int) -> None:
        try:
            with Session(pg_engine) as s:
                principal = load_principal(s, s.get(User, user_id))
                start.wait(timeout=10)
                intake.confirm_draft(s, principal, draft_ids[n], intake.Fields(
                    "balady", f"B-{n}", None, riyadh_today() + timedelta(days=400 + n)))
        except BaseException as e:      # noqa: BLE001 - reported by the assertion below
            errors.append(e)

    threads = [threading.Thread(target=confirm, args=(n,), daemon=True) for n in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == [] and not any(t.is_alive() for t in threads)
    with Session(pg_engine) as s:
        rows = s.query(Asset).order_by(Asset.id).all()
        assert len(rows) == 2                                    # nothing deleted
        current = [a for a in rows if a.superseded_at is None]
        assert len(current) == 1                                 # one current license
        [old] = [a for a in rows if a.superseded_at is not None]
        assert old.superseded_by_id == current[0].id


def test_a_full_excel_import_on_postgres(pg_engine: Engine) -> None:
    """Preview then commit through the services: branches created, a license superseded,
    one current license per branch and kind, and the import's audit rows."""
    import io

    from openpyxl import Workbook

    from app.models import AuditLog, LicenseImport
    from app.services import import_plan
    from app.services.importer import HEADERS

    upgrade_to_head(pg_engine)
    later = riyadh_today() + timedelta(days=400)
    book = Workbook()
    book.active.append(HEADERS)
    for n in range(1, 41):                       # 40 branches, two licenses each
        book.active.append([f"BR-{n:03d}", f"فرع {n}", "الرياض", "رخصة بلدي", f"B-{n}", later])
        book.active.append([f"BR-{n:03d}", "", "", "دفاع مدني", f"CD-{n}",
                            later + timedelta(days=30)])
    book.active.append(["BR-001", "", "", "سفينة", "X", later])           # invalid
    data = io.BytesIO()
    book.save(data)
    with Session(pg_engine) as s:
        company = Company(tenant_id=T, name="Test Retail")
        s.add(company)
        s.flush()
        first = Branch(tenant_id=T, company_id=company.id, code="BR-001", name="فرع 1")
        s.add(first)
        s.flush()
        old = Asset(tenant_id=T, branch_id=first.id, kind="balady", number="B-OLD",
                    expiry_date=riyadh_today() + timedelta(days=200))
        s.add(old)
        user = create_user(s, T, "manager@import.test", None, audit.CLI)
        grant_role(s, T, user.id, "licensing_manager", "global", None, audit.CLI)
        s.commit()
        principal = load_principal(s, s.get(User, user.id))
        batch = import_plan.preview(s, principal, "licenses.xlsx", data.getvalue())
        assert import_plan.counts(batch.plan) == {
            "rows": 81, "valid": 80, "invalid": 1, "new_branches": 39, "new_licenses": 79,
            "superseded": 1, "unchanged": 0}
        assert s.query(Asset).count() == 1                        # the preview wrote nothing
        result = import_plan.commit(s, principal, batch.id)
        assert result["valid"] == 80
        old_id, import_id = old.id, batch.id
    with Session(pg_engine) as s:
        assert s.query(Branch).count() == 40
        assert s.query(Asset).filter(Asset.superseded_at.is_(None)).count() == 80
        assert s.get(Asset, old_id).superseded_by_id is not None
        assert {a.tenant_id for a in s.query(Asset)} == {T}
        assert s.get(LicenseImport, import_id).committed_at is not None
        actions = [a.action for a in s.query(AuditLog)]
        assert actions.count("asset.import") == 1 and actions.count("asset.create") == 80
