"""A license the authority suspended or cancelled (docs/features/license-intake.md). A
person records it today (the daily robot feed is a later phase); a critical alert is raised
at once, and the daily check repeats it while the status lasts (app/rules.py)."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import rules
from app.models import MANUAL_STATUSES, Alert, Asset
from app.services import audit, case_opening
from app.services.access import Principal


class StatusError(Exception):
    def __init__(self, message: str, status: int, code: str | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def asset_in_scope(session: Session, principal: Principal, asset_id: int) -> Asset:
    """The asset when the caller may read it; anything else is the same 404."""
    asset = session.scalars(select(Asset).where(
        Asset.tenant_id == principal.tenant_id, Asset.id == asset_id)).first()
    if asset is None or not principal.can("assets", "read", asset.branch_id):
        raise StatusError("هذا الترخيص غير موجود", 404)
    return asset


def set_status(session: Session, principal: Principal, asset_id: int, status: str,
               reason: str | None = None, now: datetime | None = None) -> Asset:
    """Record that the license is suspended, cancelled, or active again. Audited
    (`asset.status`); suspended and cancelled raise a critical alert and open the case the
    admin linked to that situation, if any. Commits."""
    at = now or datetime.utcnow()
    asset = asset_in_scope(session, principal, asset_id)
    if not principal.can("assets", "update", asset.branch_id):
        raise StatusError("غير مسموح لك بتغيير حالة هذا الترخيص", 403)
    if status not in MANUAL_STATUSES:
        raise StatusError("الحالة المطلوبة غير مسموح بها", 422)
    if not asset.is_current:
        raise StatusError("هذا الترخيص مؤرشف وله إصدار أحدث؛ غيِّر حالة الإصدار الحالي", 409,
                          "asset_archived")
    note = (reason or "").strip() or None
    if status in rules.STATUS_ALERTS and note is None:
        raise StatusError("سبب الإيقاف أو الإلغاء مطلوب", 422)
    if asset.status == status:
        return asset
    before = {"status": asset.status, "status_reason": asset.status_reason}
    asset.status = status
    asset.status_reason = note if status in rules.STATUS_ALERTS else None
    if status in rules.STATUS_ALERTS:
        session.add(Alert(tenant_id=asset.tenant_id, asset_id=asset.id, level="critical",
                          message=rules.STATUS_ALERTS[status], created_at=at))
    audit.record(session, asset.tenant_id, audit.actor_of(principal), "asset.status",
                 "asset", asset.id, before=before,
                 after={"status": status, "status_reason": asset.status_reason})
    # The case of the new situation, when the admin linked and enabled one for this kind
    # (case_triggers); with no link the alert above is all that happens.
    case_opening.open_for_status(session, asset, at, audit.actor_of(principal))
    session.commit()
    return asset
