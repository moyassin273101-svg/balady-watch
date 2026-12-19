"""A renewal that closed without a readable new expiry (owner 2026-12-19): the license is
marked, takes its previous status back, shows first in the action list, opens no second
renewal case until its expiry is updated, and the mark goes away by itself."""
from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models import IN_RENEWAL, Alert, Asset, AuditLog, Case, CaseTrigger
from app.services import audit, case_triggers, engine, supersede
from app.services.action_list import action_list
from app.services.case_opening import open_due_cases, open_for_status
from app.services.expiry_missing import MESSAGE_AR
from app.templates import EXPIRING
from app.tenancy import DEFAULT_TENANT_ID as T

from . import test_renewal_close as base
from .test_renewal_close import NOW, _download

case = base.case            # fixture: a v2 renewal case of a Balady license, 40 days left
pytestmark = pytest.mark.usefixtures("renewal_v2")
LATER = datetime(2026, 12, 9, 9, 0)


@pytest.fixture
def closed(session: Session, case: Case) -> Case:
    """The case closes after a download whose date cannot be read."""
    case.asset.status, case.asset.status_before_renewal = IN_RENEWAL, "active"
    _download(session, case, "غير مقروء")
    engine.close_case(session, case, NOW)
    session.commit()
    return case


def _renewals(session: Session, asset: Asset) -> int:
    return session.query(Case).filter_by(asset_id=asset.id, trigger=EXPIRING).count()


def test_the_case_closes_and_the_license_is_marked_with_a_critical_alert(
        session: Session, closed: Case) -> None:
    asset = closed.asset
    assert closed.state == "closed"
    assert (asset.status, asset.status_before_renewal) == ("active", None)
    assert asset.expiry_update_due_at == NOW
    [alert] = session.query(Alert).filter_by(asset_id=asset.id, level="critical").all()
    assert alert.message == MESSAGE_AR
    row = session.query(AuditLog).filter_by(action="asset.expiry_not_updated").one()
    assert (row.actor, row.after["case_id"]) == ("system", closed.id)
    ended = session.query(AuditLog).filter_by(action="asset.renewal_ended").one()
    assert ended.after["case_state"] == "closed"


def test_it_is_first_in_the_action_list_and_opens_the_license(
        session: Session, closed: Case) -> None:
    items, _ = action_list(session, T, None, None, day=NOW.date(), now=NOW)
    mine = [i for i in items if i["asset_id"] == closed.asset_id]
    assert [i["reason"] for i in mine] == ["expiry_not_updated"]     # not also "no case"
    assert (mine[0]["rank"], mine[0]["target"]) == (0, {"type": "asset",
                                                        "id": closed.asset_id})
    assert items[0]["reason"] == "expiry_not_updated"


def test_listed_once_even_with_another_case_running_on_an_old_date(
        session: Session, closed: Case) -> None:
    asset = closed.asset
    asset.expiry_date = NOW.date().replace(year=NOW.year - 1)        # the old date passed
    session.add(Case(tenant_id=T, asset_id=asset.id, template_id=closed.template_id,
                     state="in_progress", trigger="suspended"))
    session.commit()
    items, _ = action_list(session, T, None, None, day=NOW.date(), now=NOW)
    assert [i["reason"] for i in items if i["asset_id"] == asset.id] == ["expiry_not_updated"]


def test_no_second_renewal_case_until_the_expiry_is_updated(
        session: Session, closed: Case) -> None:
    old = closed.asset
    assert open_due_cases(session, today=LATER.date(), tenant_id=T) == []
    assert _renewals(session, old) == 1
    new = Asset(tenant_id=T, branch_id=old.branch_id, kind="balady", number="LIC-RENEWED",
                expiry_date=old.expiry_date.replace(year=old.expiry_date.year + 1),
                status="active")
    session.add(new)
    session.flush()
    supersede.supersede(session, new, audit.CLI, LATER)  # upload, import: the same call
    session.commit()
    assert old.expiry_update_due_at is None
    assert not session.query(Alert).filter_by(asset_id=old.id, message=MESSAGE_AR).count()
    lifted = session.query(AuditLog).filter_by(action="asset.expiry_updated").one()
    assert lifted.after["how"] == "superseded"


def test_a_later_readable_date_lifts_the_mark(session: Session, closed: Case) -> None:
    _download(session, closed, "2028-01-31")
    engine.renewal.apply_new_expiry(session, closed, LATER)
    session.commit()
    assert closed.asset.expiry_update_due_at is None
    assert session.query(AuditLog).filter_by(action="asset.expiry_updated").one() \
        .after["how"] == "renewed"
    open_due_cases(session, today=LATER.date(), tenant_id=T)
    assert _renewals(session, closed.asset) == 1                  # a year left: none due


def test_the_block_is_for_renewal_only_a_suspension_opens_its_case(
        session: Session, closed: Case) -> None:
    case_triggers.ensure_defaults(session, T)
    link = session.query(CaseTrigger).filter_by(asset_kind="balady",
                                                trigger="suspended").one()
    case_triggers.update(session, T, audit.CLI, link.id, enabled=True, now=LATER)
    asset = closed.asset
    asset.status = "suspended"
    opened = open_for_status(session, asset, LATER)
    assert opened is not None and opened.trigger == "suspended"
    assert asset.expiry_update_due_at == NOW                     # still blocks a renewal
