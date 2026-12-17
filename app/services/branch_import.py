"""The branch part of a master sheet row (app/services/master_import.py): what the row does
to its branch (create, update the filled cells that differ, or nothing) and writing it.

A row is refused, never guessed, when: the code or a new branch's name is empty, the code
appears twice in the file, the region matches no region of the tenant, or the caller may
not create or change that branch (branches:manage, the scope rules of
app/services/branches.py; one message for an existing and a new code). An inactive branch
is updated but not reactivated (use the branch screen). Regions are never created.
"""
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Branch, Region
from app.services import branches, master_sheet
from app.services.access import Principal

NOT_ALLOWED = "لا يمكنك إضافة هذا الفرع أو تعديله"


def region_finder(session: Session, tid: str) -> Callable[[str], Region | None]:
    """A cell's region: by its code (any case) first, then by its exact name."""
    rows = list(session.scalars(select(Region).where(Region.tenant_id == tid)))
    by_code = {r.code.lower(): r for r in rows}
    by_name = {r.name.strip(): r for r in rows}
    return lambda cell: by_code.get(cell.lower()) or by_name.get(cell)


def changes(branch: Branch, row: dict[str, Any], region: Region | None) -> dict[str, Any]:
    """What a row changes on an existing branch: filled cells that differ (an empty cell
    keeps the current value)."""
    out: dict[str, Any] = {}
    for key, current in (("name", branch.name), ("city", branch.city),
                         ("municipality", branch.municipality)):
        if row.get(key) and row[key] != current:
            out[key] = row[key]
    if region is not None and region.id != branch.region_id:
        out["region_id"] = region.id
    attrs = {k: v for k, v in master_sheet.attributes(row).items()
             if (branch.attributes or {}).get(k) != v}
    if attrs:
        out["attributes"] = attrs
    return out


def originals(branch: Branch | None, wanted: dict[str, Any]) -> dict[str, Any]:
    """The current values an update overwrites (per attribute key for attributes): the
    commit refuses when one of them changed since the preview."""
    if branch is None:
        return {}
    out = {k: getattr(branch, k) for k in wanted if k != "attributes"}
    if "attributes" in wanted:
        out["attributes"] = {k: (branch.attributes or {}).get(k) for k in wanted["attributes"]}
    return out


def _check(row: dict[str, Any], seen: set[str]) -> list[str]:
    reasons = list(row["problems"])
    code = row["code"]
    if not code:
        reasons.append("كود الفرع فارغ")
    elif len(code) > branches.MAX_CODE:
        reasons.append(f"كود الفرع أطول من {branches.MAX_CODE} حرفًا")
    elif code in seen:
        reasons.append("كود الفرع مكرَّر في الملف")
    seen.add(code)                       # also an invalid row: its code is taken in the file
    return reasons


def plan_branch(principal: Principal, known: dict[str, Branch],
                find_region: Callable[[str], Region | None], row: dict[str, Any],
                seen: set[str]) -> dict[str, Any]:
    """The branch part of a row's plan. Pure read."""
    reasons, code = _check(row, seen), row["code"]
    region = find_region(row["region"]) if row.get("region") else None
    if row.get("region") and region is None:
        reasons.append(f"منطقة غير معروفة: {row['region'][:40]}")
    branch, action, wanted = known.get(code), None, {}
    if not reasons:
        if branch is None:
            action = "create"
            if not row["name"]:
                reasons.append("اسم الفرع مطلوب للفرع الجديد")
            elif not principal.can_in_region("branches", "manage",
                                             region.id if region else None):
                reasons.append(NOT_ALLOWED)
        elif not principal.can("branches", "manage", branch.id):
            reasons.append(NOT_ALLOWED)          # before the values: no hint about them
        else:
            wanted = changes(branch, row, region)
            action = "update" if wanted else "unchanged"
            if "region_id" in wanted and not principal.can_in_region(
                    "branches", "manage", wanted["region_id"]):
                reasons.append(NOT_ALLOWED)
    return {"branch_action": action if not reasons else None,
            "branch_changes": sorted(wanted) if not reasons else [],
            "branch_before": originals(branch, wanted) if not reasons else {},
            "region_code": region.code if region else None,
            "region_id": region.id if region else None,
            "branch_id": branch.id if branch else None, "reasons": reasons}


def apply_branch(session: Session, principal: Principal, item: dict[str, Any],
                 source: dict[str, Any], ref: dict[str, Any]) -> Branch:
    """Write the branch part of a valid row (flushes; audited by app.services.branches)."""
    if item["branch_action"] == "create":
        return branches.create(session, principal, branches.BranchFields(
            item["code"], source["name"], source.get("city") or None,
            source.get("municipality") or None, item["region_id"],
            master_sheet.attributes(source) or None), ref)
    branch = session.scalars(select(Branch).where(
        Branch.tenant_id == principal.tenant_id, Branch.code == item["code"])).one()
    if item["branch_action"] == "update":
        region = session.get(Region, item["region_id"]) if item["region_id"] else None
        branches.apply_changes(session, principal, branch, changes(branch, source, region),
                               ref)
    return branch
