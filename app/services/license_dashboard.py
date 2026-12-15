"""The license dashboard (P3, docs/features/license-dashboard-api.md): band counts in total,
by region, by branch and by kind, in ONE grouped query over the caller's branches; plus
the scope and a cases summary. Archived versions and deactivated branches are left out.
The query count does not grow with the number of branches (tests/test_dashboard_api.py).
"""
from collections.abc import Collection
from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import Asset, Branch, Region
from app.portals.registry import kind_labels
from app.services import bands
from app.services.cases import case_counts
from app.timeutil import riyadh_today

NO_REGION = "-"                         # the key of "no region" (also GET /assets?region=-)
NO_REGION_LABEL = "بدون منطقة"


def scoped_branches(tid: str, branch_ids: Collection[int] | None,
                    region: str | None) -> Select:
    """Active branches of the tenant in `branch_ids` (None: all), optionally one region
    (NO_REGION: branches without one). Columns: id, code, name, region_code, region_name."""
    q = (select(Branch.id, Branch.code, Branch.name, Region.code.label("region_code"),
                Region.name.label("region_name"))
         .outerjoin(Region, (Branch.region_id == Region.id) & (Region.tenant_id == tid))
         .where(Branch.tenant_id == tid, Branch.is_active.is_(True)))
    if branch_ids is not None:
        q = q.where(Branch.id.in_(branch_ids))
    if region == NO_REGION:
        q = q.where(Branch.region_id.is_(None))
    elif region:
        q = q.where(Region.code == region)
    return q


def _empty() -> dict[str, int]:
    return dict.fromkeys(bands.BANDS, 0)


def _add(groups: dict[str, dict[str, Any]], key: str, label: str, band: str, n: int,
         **extra: Any) -> None:
    group = groups.setdefault(key, {"key": key, "label": label, "counts": _empty(),
                                    "total": 0, **extra})
    group["counts"][band] += n
    group["total"] += n


def license_counts(session: Session, tid: str, branch_ids: Collection[int] | None,
                   region: str | None, day: date) -> dict[str, Any]:
    """Totals and groups of the current licenses of the branches in scope (one query)."""
    b = scoped_branches(tid, branch_ids, region).subquery()
    band = bands.band_expr(day).label("band")
    cols = (b.c.id, b.c.code, b.c.name, b.c.region_code, b.c.region_name, Asset.kind, band)
    rows = session.execute(
        select(*cols, func.count()).select_from(Asset)
        .join(b, Asset.branch_id == b.c.id)
        .where(Asset.tenant_id == tid, Asset.superseded_at.is_(None))
        .group_by(*cols)).all()
    labels = kind_labels()
    totals = _empty()
    by_region: dict[str, dict[str, Any]] = {}
    by_branch: dict[str, dict[str, Any]] = {}
    by_kind: dict[str, dict[str, Any]] = {}
    for branch_id, code, name, region_code, region_name, kind, band_key, n in rows:
        totals[band_key] += n
        _add(by_region, region_code or NO_REGION, region_name or NO_REGION_LABEL, band_key, n)
        _add(by_branch, code, name, band_key, n, branch_id=branch_id, region_code=region_code)
        _add(by_kind, kind, labels.get(kind, kind), band_key, n)
    order = list(labels)
    return {"totals": totals, "total": sum(totals.values()),
            "by_region": sorted(by_region.values(), key=lambda g: g["key"]),
            "by_branch": sorted(by_branch.values(), key=lambda g: g["key"]),
            "by_kind": sorted(by_kind.values(), key=lambda g: (
                order.index(g["key"]) if g["key"] in order else len(order), g["key"]))}


def _case_branches(in_scope: list[Any], region: str | None,
                   case_branches: Collection[int] | None) -> Collection[int] | None:
    """The cases scope narrowed to the page's region, when one is chosen."""
    if region is None:
        return case_branches
    ids = {r.id for r in in_scope}
    return ids if case_branches is None else ids & set(case_branches)


def dashboard(session: Session, tid: str, asset_branches: Collection[int] | None,
              case_branches: Collection[int] | None, region: str | None = None,
              day: date | None = None, now: datetime | None = None) -> dict[str, Any]:
    """The whole dashboard: as_of, bands, scope, counts and the cases summary. A caller
    without cases:read passes case_branches=frozenset() (zeros)."""
    day, at = day or riyadh_today(), now or datetime.utcnow()
    in_scope = session.execute(scoped_branches(tid, asset_branches, region)).all()
    regions = sorted({(r.region_code, r.region_name) for r in in_scope if r.region_code})
    cases = case_counts(session, _case_branches(in_scope, region, case_branches), at, tid)
    return {"as_of": day, "generated_at": at, "bands": bands.describe(day),
            "scope": {"all": asset_branches is None and region is None,
                      "regions": [{"code": c, "name": n} for c, n in regions],
                      "branches": len(in_scope)},
            **license_counts(session, tid, asset_branches, region, day),
            "cases": {"active": cases["cases_active"],
                      "overdue_tasks": cases["tasks_overdue"],
                      "escalated": cases["cases_by_state"].get("escalated", 0)}}
