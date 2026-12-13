"""License intake on a real Postgres (integration): the branch lock that keeps one current
license per branch and kind when two people confirm at the same moment."""
import threading
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.migrations import upgrade_to_head
from app.models import Asset, Branch, Company, LicenseDraft, User
from app.services import audit, intake
from app.services.access import load_principal
from app.services.users import create_user, grant_role
from app.tenancy import DEFAULT_TENANT_ID as T

pytestmark = pytest.mark.integration


def test_two_confirms_at_once_leave_one_current_license(pg_engine: Engine) -> None:
    upgrade_to_head(pg_engine)
    now = datetime.utcnow()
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
                    "balady", f"B-{n}", None, date.today() + timedelta(days=400 + n)))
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
