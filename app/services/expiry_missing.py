"""A renewal that ended without a readable new expiry (owner 2026-12-19,
docs/features/renewal-submit-first.md §4).

When the download robot's date cannot be read, the case still closes, but the license is
marked: `assets.expiry_update_due_at` is set, it takes back the status it had before
in_renewal (renewal_status.restore_status), a critical alert «تم التجديد ولم يُحدَّث تاريخ
الانتهاء» is written, and the dashboard's action list shows it first (target: the asset).
While the mark is there, the daily check opens no new renewal (expiring) case for it, so
the robot does not submit the same renewal twice; a suspension or cancellation still opens
its own case.

The mark goes away by itself when the expiry is updated through an existing path: a new
license uploaded or imported supersedes this one (supersede), or a later readable date
(renewal.apply_new_expiry). Both audited, in the caller's transaction.
"""
from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import Alert, Asset, Case
from app.services import audit, renewal_status
from app.timeutil import as_utc

MESSAGE_AR = "تم التجديد ولم يُحدَّث تاريخ الانتهاء"


def mark(session: Session, case: Case, at: datetime) -> None:
    """The case closes without a new expiry: block a new renewal case until the date is
    updated, and tell a person. The caller flushes."""
    asset = case.asset
    renewal_status.restore_status(session, case, at)
    asset.expiry_update_due_at = at
    session.add(Alert(tenant_id=asset.tenant_id, asset_id=asset.id, level="critical",
                      message=MESSAGE_AR, created_at=at))
    audit.record(session, asset.tenant_id, audit.SYSTEM, "asset.expiry_not_updated", "asset",
                 asset.id, before=None,
                 after={"case_id": case.id, "status": asset.status,
                        "expiry_date": str(asset.expiry_date), "at": as_utc(at).isoformat()})


def clear(session: Session, asset: Asset, at: datetime, how: str) -> bool:
    """The expiry was updated (`how`: renewed / superseded): lift the block and remove its
    alert. False when the license was not marked."""
    if asset.expiry_update_due_at is None:
        return False
    since, asset.expiry_update_due_at = asset.expiry_update_due_at, None
    session.execute(delete(Alert).where(Alert.tenant_id == asset.tenant_id,
                                        Alert.asset_id == asset.id,
                                        Alert.kind == "license",
                                        Alert.message == MESSAGE_AR))
    audit.record(session, asset.tenant_id, audit.SYSTEM, "asset.expiry_updated", "asset",
                 asset.id, before={"expiry_update_due_at": as_utc(since).isoformat()},
                 after={"how": how, "expiry_date": str(asset.expiry_date),
                        "at": as_utc(at).isoformat()})
    return True
