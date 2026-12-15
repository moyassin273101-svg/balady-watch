"""Excel import of branches (docs/features/branches.md): the same preview -> commit flow and
the same file safety as the license import (app/services/import_file.py), stored in
`license_imports` with kind "branches".

preview(): each row is checked and the answer says what it would do: create the branch,
update it (only the cells that are filled and differ), or nothing (unchanged). Nothing is
written to branches. commit(): the plan is computed again; if any row would now do
something else, nothing is written (409); otherwise every valid row is written in ONE
transaction. A row is refused, never guessed, when: the code or a new branch's name is
empty, the code appears twice, the region matches no region of the tenant, or the caller
may not create or change that branch (outside their scope: one message for an existing and a
new code; within the tenant a manager can still learn that a code exists, as POST
/branches answers 409 for a taken code). An inactive branch is updated but not reactivated (use the branch screen).
"""
import io
from collections.abc import Callable
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import DRAFT_TTL, Branch, LicenseImport, Region
from app.services import audit, branches, import_file
from app.services.access import Principal
from app.services.import_plan import CHANGED, LicenseImportError, _purge, get_import
from app.services.importer import ImportFileError

KIND = "branches"
# The sheet's header row (the owner's file; one place to change).
COLUMNS: dict[str, str] = {"code": "كود الفرع", "name": "اسم الفرع", "city": "المدينة",
                           "region": "المنطقة"}
NOT_ALLOWED = "لا يمكنك إضافة هذا الفرع أو تعديله"


def _region_finder(session: Session, tid: str) -> Callable[[str], Region | None]:
    """A cell's region: by its code (any case) first, then by its exact name."""
    rows = list(session.scalars(select(Region).where(Region.tenant_id == tid)))
    by_code = {r.code.lower(): r for r in rows}
    by_name = {r.name.strip(): r for r in rows}
    return lambda cell: by_code.get(cell.lower()) or by_name.get(cell)


def _changes(branch: Branch, row: dict[str, Any], region: Region | None) -> dict[str, Any]:
    """What a row changes on an existing branch: filled cells that differ (an empty cell
    keeps the current value)."""
    changes: dict[str, Any] = {}
    if row["name"] and row["name"] != branch.name:
        changes["name"] = row["name"]
    if row["city"] and row["city"] != branch.city:
        changes["city"] = row["city"]
    if region is not None and region.id != branch.region_id:
        changes["region_id"] = region.id
    return changes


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
    if len(row["name"]) > branches.MAX_NAME:
        reasons.append(f"اسم الفرع أطول من {branches.MAX_NAME} حرفًا")
    return reasons


def build_plan(session: Session, principal: Principal,
               rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What each row would do now. Pure read."""
    tid = principal.tenant_id
    known = {b.code: b for b in session.scalars(select(Branch).where(Branch.tenant_id == tid))}
    find_region = _region_finder(session, tid)
    seen: set[str] = set()
    plan: list[dict[str, Any]] = []
    for row in rows:
        reasons, code = _check(row, seen), row["code"]
        region = find_region(row["region"]) if row["region"] else None
        if row["region"] and region is None:
            reasons.append(f"منطقة غير معروفة: {row['region'][:40]}")
        branch, action, changes = known.get(code), None, {}
        if not reasons:
            if branch is None:
                action = "create"
                if not row["name"]:
                    reasons.append("اسم الفرع مطلوب للفرع الجديد")
                elif not principal.can_in_region("branches", "manage",
                                                 region.id if region else None):
                    reasons.append(NOT_ALLOWED)
            elif not principal.can("branches", "manage", branch.id):
                reasons.append(NOT_ALLOWED)
            else:
                changes = _changes(branch, row, region)
                action = "update" if changes else "unchanged"
                if "region_id" in changes and not principal.can_in_region(
                        "branches", "manage", changes["region_id"]):
                    reasons.append(NOT_ALLOWED)
        plan.append({"row": row["row"], "code": code, "name": row["name"],
                     "city": row["city"] or None,
                     "region_code": region.code if region else None,
                     "valid": not reasons, "action": action if not reasons else None,
                     "changes": sorted(changes) if not reasons else [],
                     "reasons": reasons})
    return plan


def counts(plan: list[dict[str, Any]]) -> dict[str, int]:
    valid = [p for p in plan if p["valid"]]
    return {"rows": len(plan), "valid": len(valid), "invalid": len(plan) - len(valid),
            **{k: sum(1 for p in valid if p["action"] == k)
               for k in ("create", "update", "unchanged")}}


def preview(session: Session, principal: Principal, filename: str, data: bytes,
            now: datetime | None = None) -> LicenseImport:
    """Parse and plan; keep the parsed rows for the commit. No branch is written. Commits the
    import row and its audit row (`branch.import_preview`, counts only)."""
    at = now or datetime.utcnow()
    if not data:
        raise LicenseImportError("الملف فارغ", 400)
    if len(data) > import_file.MAX_BYTES:
        raise LicenseImportError("حجم الملف أكبر من 5 ميجابايت", 413)
    try:
        rows = import_file.read_rows(data, COLUMNS, dates=())
    except ImportFileError as e:
        raise LicenseImportError(str(e), 415 if str(e) == import_file.NOT_XLSX else 422) from None
    plan = build_plan(session, principal, rows)
    _purge(session, principal, at, KIND)
    batch = LicenseImport(tenant_id=principal.tenant_id, created_by=principal.user_id,
                          kind=KIND, filename=(filename or "").strip()[-255:] or "branches.xlsx",
                          size=len(data), rows=rows, plan=plan, created_at=at,
                          expires_at=at + DRAFT_TTL)
    session.add(batch)
    session.flush()
    audit.record(session, principal.tenant_id, audit.actor_of(principal),
                 "branch.import_preview", "import", batch.id, after=counts(plan))
    session.commit()
    return batch


def _essence(plan: list[dict[str, Any]]) -> list[tuple]:
    return [(p["row"], p["valid"], p["action"], tuple(p["changes"])) for p in plan]


def _apply(session: Session, principal: Principal, plan: list[dict[str, Any]],
           rows: list[dict[str, Any]], ref: dict[str, Any]) -> None:
    by_row = {r["row"]: r for r in rows}
    regions = {r.code: r.id for r in session.scalars(select(Region).where(
        Region.tenant_id == principal.tenant_id))}
    for item in (p for p in plan if p["valid"] and p["action"] != "unchanged"):
        source = by_row[item["row"]]
        region_id = regions.get(item["region_code"]) if item["region_code"] else None
        if item["action"] == "create":
            branches.create(session, principal, branches.BranchFields(
                item["code"], source["name"], source["city"] or None, None, region_id), ref)
            continue
        branch = session.scalars(select(Branch).where(
            Branch.tenant_id == principal.tenant_id, Branch.code == item["code"])).one()
        wanted = _changes(branch, source, session.get(Region, region_id) if region_id else None)
        branches.apply_changes(session, principal, branch, wanted, ref)


def commit(session: Session, principal: Principal, import_id: int,
           now: datetime | None = None) -> dict[str, int]:
    """Write the valid rows, all or nothing. Audited: `branch.create` / `branch.update` per
    row and one `branch.import` with the counts. Idempotent: a committed import writes
    nothing and returns the counts of its one commit."""
    at = now or datetime.utcnow()
    batch = get_import(session, principal, import_id, at, lock=True, committed_ok=True,
                       kind=KIND)
    if batch.committed_at is not None:
        result = dict(batch.result)
        session.rollback()
        return result
    plan = build_plan(session, principal, batch.rows)
    if _essence(plan) != _essence(batch.plan):
        raise LicenseImportError(CHANGED, 409, "import_changed")
    try:
        _apply(session, principal, plan, batch.rows, {"import_id": batch.id})
    except branches.BranchError as e:
        session.rollback()
        raise LicenseImportError(e.message, e.status, e.code) from None
    except IntegrityError:               # e.g. a branch with the same code was added since
        session.rollback()
        raise LicenseImportError(CHANGED, 409, "import_changed") from None
    result = counts(plan)
    batch.committed_at, batch.result, batch.plan, batch.rows = at, result, plan, []
    audit.record(session, principal.tenant_id, audit.actor_of(principal), "branch.import",
                 "import", batch.id, after={"file_size": batch.size, **result})
    session.commit()
    return result


def template_bytes() -> bytes:
    """The empty branch import template (.xlsx) with the expected header row."""
    book = Workbook()
    book.active.append(list(COLUMNS.values()))
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
