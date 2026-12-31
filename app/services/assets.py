"""Read models for assets (GET /assets) and the dashboard KPIs (GET /dashboard/summary)."""
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, contains_eager

from app.models import ACTIVE_CASE_STATES, Asset, Branch, Case, Region
from app.services import bands
from app.services.access import Principal
from app.services.asset_status import asset_in_scope
from app.services.cases import case_counts
from app.templates import RENEWAL_WINDOW_DAYS
from app.tenancy import current_tenant
from app.timeutil import riyadh_today, utc_now

NO_REGION = "-"                         # branches without a region (the dashboard's key)


@dataclass(frozen=True)
class AssetFilters:
    kind: str | None = None
    branch_code: str | None = None
    region: str | None = None
    status: str | None = None
    expires_within: int | None = None     # days from today, expired included
    expired: bool | None = None
    q: str | None = None                  # number or branch name/code, contains
    include_archived: bool = False        # also the superseded versions (history)
    band: str | None = None               # app.services.bands: the dashboard's rule
    expires_from: date | None = None      # expiry on or after (inclusive)
    expires_to: date | None = None        # expiry on or before (inclusive)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _item(asset: Asset, case_id: int | None, day: date) -> dict[str, Any]:
    b = asset.branch
    return {
        "id": asset.id, "kind": asset.kind, "number": asset.number, "branch_id": b.id,
        "branch_code": b.code, "branch_name": b.name,
        "region_code": b.region.code if b.region else None,
        "issue_date": asset.issue_date, "expiry_date": asset.expiry_date,
        "days_left": asset.days_left(day), "status": asset.status,
        "open_case_id": case_id, "superseded_at": asset.superseded_at,
        "superseded_by_id": asset.superseded_by_id, "status_reason": asset.status_reason,
    }


def get_asset(session: Session, principal: Principal, asset_id: int,
              today: date | None = None) -> dict[str, Any]:
    """One asset as the list shows it (current or archived). Outside the caller's tenant or
    branches it does not exist: StatusError 404, the same answer either way."""
    asset = asset_in_scope(session, principal, asset_id)
    case_id = session.scalar(select(func.min(Case.id)).where(
        Case.tenant_id == asset.tenant_id, Case.asset_id == asset.id,
        Case.violation_id.is_(None),            # the license's own case, not a violation's
        Case.state.in_(ACTIVE_CASE_STATES)))
    return _item(asset, case_id, today or riyadh_today())


def list_assets(session: Session, branch_ids: Collection[int] | None,
                filters: AssetFilters | None = None, limit: int = 50, offset: int = 0,
                today: date | None = None,
                tenant_id: str | None = None) -> tuple[list[dict[str, Any]], int]:
    """(page of asset items, total matching), soonest expiry first. branch_ids=None means
    every branch of the tenant."""
    tid = current_tenant(tenant_id)
    day = today or riyadh_today()
    f = filters or AssetFilters()
    # One running case per situation is allowed: the row shows the oldest (the renewal,
    # when there is one), and the asset is listed once.
    running = (select(func.min(Case.id)).where(
        Case.asset_id == Asset.id, Case.tenant_id == tid, Case.violation_id.is_(None),
        Case.state.in_(ACTIVE_CASE_STATES)).correlate(Asset).scalar_subquery())
    q = (select(Asset, running)
         .join(Branch, Asset.branch_id == Branch.id)
         .outerjoin(Region, (Branch.region_id == Region.id) & (Region.tenant_id == tid))
         .where(Asset.tenant_id == tid, Branch.tenant_id == tid))
    if branch_ids is not None:
        q = q.where(Branch.id.in_(branch_ids))
    if not f.include_archived:
        q = q.where(Asset.superseded_at.is_(None))
    if f.kind:
        q = q.where(Asset.kind == f.kind)
    if f.branch_code:
        q = q.where(Branch.code == f.branch_code)
    if f.region == NO_REGION:
        q = q.where(Branch.region_id.is_(None))
    elif f.region:
        q = q.where(Region.code == f.region)
    if f.band:                            # exactly the dashboard's count (active branches)
        q = q.where(bands.band_expr(day) == f.band, Branch.is_active.is_(True))
    if f.status:
        q = q.where(Asset.status == f.status)
    if f.expires_within is not None:
        q = q.where(Asset.expiry_date <= day + timedelta(days=f.expires_within))
    if f.expires_from is not None:
        q = q.where(Asset.expiry_date >= f.expires_from)
    if f.expires_to is not None:
        q = q.where(Asset.expiry_date <= f.expires_to)
    if f.expired is True:
        q = q.where(Asset.expiry_date < day)
    elif f.expired is False:
        q = q.where(Asset.expiry_date >= day)
    if f.q:
        like = f"%{_escape_like(f.q.strip())}%"
        q = q.where(or_(Asset.number.ilike(like, escape="\\"),
                        Branch.name.ilike(like, escape="\\"),
                        Branch.code.ilike(like, escape="\\")))
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = session.execute(
        q.options(contains_eager(Asset.branch).contains_eager(Branch.region))
        .order_by(Asset.expiry_date, Asset.id).limit(limit).offset(offset)).unique().all()
    return [_item(asset, case_id, day) for asset, case_id in rows], total


def summary(session: Session, asset_branches: Collection[int] | None,
            case_branches: Collection[int] | None, today: date | None = None,
            now: datetime | None = None, tenant_id: str | None = None) -> dict[str, Any]:
    """Dashboard KPIs. Asset counts use the caller's assets scope, case/task counts the
    cases scope (None = every branch). Archived (superseded) licenses are not counted."""
    tid = current_tenant(tenant_id)
    day = today or riyadh_today()
    at = now or utc_now()
    q = (select(func.count()).select_from(Asset).join(Branch, Asset.branch_id == Branch.id)
         .where(Asset.tenant_id == tid, Branch.tenant_id == tid,
                Asset.superseded_at.is_(None)))
    if asset_branches is not None:
        q = q.where(Branch.id.in_(asset_branches))
    window = day + timedelta(days=RENEWAL_WINDOW_DAYS)
    return {
        "assets_total": session.scalar(q) or 0,
        "in_renewal_window": session.scalar(
            q.where(Asset.expiry_date >= day, Asset.expiry_date <= window)) or 0,
        "expired": session.scalar(q.where(Asset.expiry_date < day)) or 0,
        "suspended": session.scalar(q.where(Asset.status == "suspended")) or 0,
        "cancelled": session.scalar(q.where(Asset.status == "cancelled")) or 0,
        **case_counts(session, case_branches, at, tid),
        "generated_at": at,
    }
