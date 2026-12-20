"""The master sheet import (docs/features/branches.md): one row per branch with all its
licenses, with the license import's preview -> commit flow, file safety and permissions;
stored in `license_imports` with kind "master".

preview(): per row, the branch action (create / update / unchanged, app/services/
branch_import.py) and one action per license of the row (master_sheet.LICENSES):
new_license, supersede, unchanged (the license import's rules, import_plan._license_action),
skip (no number or no Gregorian date: only that license) or invalid (reasons). Warnings
(a Hijri date that does not match) never block. Nothing is written.

commit(): the branch rows are locked, region grants are read again on them
(access.rescoped) and the plan is computed again; if any row or license would now do
something else, a value it overwrites changed or it would archive other licenses, nothing
is written (409 import_changed). Otherwise the branch parts and the usable licenses of the valid
rows are written in ONE transaction. Idempotent like the license import.
"""
import io
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import rules
from app.models import DRAFT_TTL, Alert, Asset, Branch, LicenseImport
from app.services import (
    audit,
    branch_import,
    branches,
    case_opening,
    import_file,
    master_sheet,
    supersede,
)
from app.services.access import Principal, rescoped
from app.services.import_plan import (
    CHANGED,
    NO_BRANCH,
    LicenseImportError,
    _license_action,
    _purge,
    get_import,
)
from app.services.importer import ImportFileError
from app.services.intake import INACTIVE_BRANCH
from app.services.licenses import asset_fields
from app.timeutil import utc_now

KIND = "master"
IMPORTED_STATUS = "الحالة كما وردت في الملف الرئيسي"
WRITES = ("new_license", "supersede")


def _license_plan(session: Session, principal: Principal, row: dict[str, Any],
                  item: dict[str, Any], branch: Branch | None) -> list[dict[str, Any]]:
    out = []
    for cols in master_sheet.LICENSES:
        part = master_sheet.license_part(row, cols)
        reasons, action, replaces = list(part["reasons"]), None, []
        if part["skip"]:
            action, reasons = "skip", [part["skip"]]
        elif reasons or item["reasons"]:
            action = "invalid"
        elif branch is None:
            allowed = principal.can_in_region("imports", "create", item["region_id"])
            action = "new_license" if allowed else "invalid"
            reasons += [] if allowed else [NO_BRANCH]
        elif not (principal.can("branches", "read", branch.id)
                  and principal.can("imports", "create", branch.id)):
            action, reasons = "invalid", [NO_BRANCH]
        elif not branch.is_active:
            action, reasons = "invalid", [INACTIVE_BRANCH]
        else:
            action, why = _license_action(
                session, principal.tenant_id, branch, cols.kind, part["number"],
                date.fromisoformat(part["expiry_date"]),
                principal.can("assets", "update", branch.id))
            if why:
                action, reasons = "invalid", why
            elif action == "supersede":
                replaces = _replaced_ids(session, branch, part)
            elif action == "unchanged" and _status_differs(session, branch, part):
                part["warnings"].append("حالة الرخصة في الملف تختلف عن حالتها الحالية؛ لم "
                                        "تُغيَّر (غيِّرها من صفحة الترخيص)")
        out.append({"kind": cols.kind, "number": part["number"],
                    "expiry_date": part["expiry_date"], "status": part["status"],
                    "action": action if not item["reasons"] else None,
                    "hijri_only": part["hijri_only"], "replaces": replaces,
                    "reasons": reasons, "warnings": part["warnings"]})
    return out


def _replaced_ids(session: Session, branch: Branch, part: dict[str, Any]) -> list[int]:
    """The current licenses a supersede would archive (the commit refuses when they are
    not the same ones any more)."""
    found = supersede.plan(session, branch.tenant_id, branch.id, part["kind"],
                           date.fromisoformat(part["expiry_date"]))
    return sorted(a.id for a in found.assets)


def _row_warnings(row: dict[str, Any]) -> list[str]:
    if "opening_date" in (row.get("bad_dates") or ()):
        return ["تاريخ افتتاح المعرض غير صالح؛ لم يُستخدم"]
    return []


def _status_differs(session: Session, branch: Branch, part: dict[str, Any]) -> bool:
    """An unchanged license whose status in the sheet is not its current status."""
    current = session.scalars(select(Asset.status).where(
        Asset.tenant_id == branch.tenant_id, Asset.branch_id == branch.id,
        Asset.kind == part["kind"], Asset.number == part["number"],
        Asset.expiry_date == date.fromisoformat(part["expiry_date"]),
        Asset.superseded_at.is_(None))).first()
    return current is not None and current != part["status"]


def build_plan(session: Session, principal: Principal,
               rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What each row would do now. Pure read: nothing is added to the session."""
    tid = principal.tenant_id
    known = {b.code: b for b in session.scalars(select(Branch).where(Branch.tenant_id == tid))}
    find_region, seen = branch_import.region_finder(session, tid), set()
    plan: list[dict[str, Any]] = []
    for row in rows:
        item = branch_import.plan_branch(principal, known, find_region, row, seen)
        licenses = _license_plan(session, principal, row, item, known.get(row["code"]))
        plan.append({"row": row["row"], "code": row["code"], "name": row["name"],
                     "city": row.get("city") or None, "region_code": item["region_code"],
                     "region_id": item["region_id"], "valid": not item["reasons"],
                     "branch_action": item["branch_action"],
                     "branch_changes": item["branch_changes"],
                     "branch_before": item["branch_before"], "reasons": item["reasons"],
                     "warnings": _row_warnings(row) + [
                         w for lic in licenses for w in lic["warnings"]],
                     "licenses": licenses})
    return plan


def counts(plan: list[dict[str, Any]]) -> dict[str, int]:
    valid = [p for p in plan if p["valid"]]
    licenses = [lic for p in valid for lic in p["licenses"]]
    return {"rows": len(plan), "valid": len(valid), "invalid": len(plan) - len(valid),
            **{f"branches_{a}": sum(1 for p in valid if p["branch_action"] == a)
               for a in ("create", "update", "unchanged")},
            **{f"licenses_{a}": sum(1 for lic in licenses if lic["action"] == a)
               for a in ("new_license", "supersede", "unchanged", "skip", "invalid")},
            "licenses_hijri_only": sum(1 for p in valid for lic in p["licenses"]
                                       if lic["action"] == "skip" and lic.get("hijri_only")),
            "rows_with_warnings": sum(1 for p in plan if p["warnings"])}


def notices(plan: list[dict[str, Any]]) -> list[str]:
    """What the preview says above the table (Arabic)."""
    skipped = counts(plan)["licenses_hijri_only"]
    return [f"تم تخطي {skipped} رخصة لأن تاريخها هجري فقط"] if skipped else []


def preview(session: Session, principal: Principal, filename: str, data: bytes,
            now: datetime | None = None) -> tuple[LicenseImport, list[str]]:
    """Parse and plan; keep the parsed rows for the commit. Nothing else is written.
    Returns the import and the optional columns the sheet does not have. Audited
    (`master_sheet.preview`, counts only); commits."""
    at = now or utc_now()
    if not data:
        raise LicenseImportError("الملف فارغ", 400)
    if len(data) > import_file.MAX_BYTES:
        raise LicenseImportError("حجم الملف أكبر من 5 ميجابايت", 413)
    try:
        rows, missing = import_file.read_sheet(data, master_sheet.SPEC)
    except ImportFileError as e:
        raise LicenseImportError(str(e), 415 if str(e) == import_file.NOT_XLSX else 422) from None
    plan = build_plan(session, principal, rows)
    _purge(session, principal, at, KIND)
    batch = LicenseImport(tenant_id=principal.tenant_id, created_by=principal.user_id,
                          kind=KIND, filename=(filename or "").strip()[-255:] or "master.xlsx",
                          size=len(data), rows=rows, plan=plan, created_at=at,
                          expires_at=at + DRAFT_TTL, result={"missing_columns": missing})
    session.add(batch)
    session.flush()
    audit.record(session, principal.tenant_id, audit.actor_of(principal),
                 "master_sheet.preview", "import", batch.id, after=counts(plan))
    session.commit()
    return batch, missing


def _essence(plan: list[dict[str, Any]]) -> list[tuple]:
    """What must not have changed since the preview: each row's actions, the original
    values its branch update overwrites and the ids of the licenses it archives."""
    return [(p["row"], p["valid"], p["branch_action"], tuple(p["branch_changes"]),
             p.get("branch_before"),
             tuple((lic["kind"], lic["action"], tuple(lic.get("replaces") or ()))
                   for lic in p["licenses"])) for p in plan]


def _write_license(session: Session, principal: Principal, branch: Branch,
                   part: dict[str, Any], at: datetime, ref: dict[str, Any]) -> None:
    actor = audit.actor_of(principal)
    new = Asset(tenant_id=principal.tenant_id, branch_id=branch.id, kind=part["kind"],
                number=part["number"], status=part["status"], notes=part["notes"],
                expiry_date=date.fromisoformat(part["expiry_date"]),
                issue_date=date.fromisoformat(part["issue_date"]) if part["issue_date"]
                else None, source_file=f"import:{ref['import_id']}")
    session.add(new)
    session.flush()
    archived = supersede.supersede(session, new, actor, at,
                                   may_settle=principal.can("assets", "update", branch.id))
    if new.status in rules.STATUS_ALERTS:        # as POST /assets/{id}/status does
        new.status_reason = (part["notes"] or IMPORTED_STATUS)[:500]
        session.add(Alert(tenant_id=new.tenant_id, asset_id=new.id, level="critical",
                          message=rules.STATUS_ALERTS[new.status], created_at=at))
    audit.record(session, principal.tenant_id, actor, "asset.create", "asset", new.id,
                 after={**asset_fields(new), "status": new.status,
                        "status_reason": new.status_reason, "source": "import",
                        **ref, "supersedes": [a.id for a in archived]})
    case_opening.open_for_status(session, new, at, actor)


def _apply(session: Session, principal: Principal, plan: list[dict[str, Any]],
           rows: list[dict[str, Any]], at: datetime, ref: dict[str, Any]) -> None:
    by_row = {r["row"]: r for r in rows}
    for item in (p for p in plan if p["valid"]):
        source = by_row[item["row"]]
        branch = branch_import.apply_branch(session, principal, item, source, ref)
        for cols, lic in zip(master_sheet.LICENSES, item["licenses"], strict=True):
            if lic["action"] in WRITES:
                _write_license(session, principal, branch,
                               master_sheet.license_part(source, cols), at, ref)


def commit(session: Session, principal: Principal, import_id: int,
           now: datetime | None = None) -> dict[str, int]:
    """Write the valid rows, all or nothing. Audited: branch.create / branch.update,
    asset.create, asset.supersede per change and one `master_sheet.import` with the
    counts. Idempotent: a committed import returns the counts of its one commit."""
    at = now or utc_now()
    tid = principal.tenant_id
    batch = get_import(session, principal, import_id, at, lock=True, committed_ok=True,
                       kind=KIND)
    if batch.committed_at is not None:
        result = {k: v for k, v in batch.result.items() if k != "missing_columns"}
        session.rollback()
        return result
    codes = {p["code"] for p in batch.plan if p["valid"]}
    for branch_id in sorted(session.scalars(select(Branch.id).where(
            Branch.tenant_id == tid, Branch.code.in_(codes)))):
        supersede.lock_branch(session, tid, branch_id)
    principal = rescoped(session, principal)    # region grants on the locked rows, as now
    plan = build_plan(session, principal, batch.rows)
    if _essence(plan) != _essence(batch.plan):
        raise LicenseImportError(CHANGED, 409, "import_changed")
    try:
        _apply(session, principal, plan, batch.rows, at, {"import_id": batch.id})
    except (branches.BranchError, supersede.SupersedeError) as e:
        session.rollback()
        if getattr(e, "code", None) == "branch_code_taken":   # saved by another request since
            raise LicenseImportError(CHANGED, 409, "import_changed") from None
        raise LicenseImportError(e.message, e.status, e.code) from None
    except IntegrityError:               # any other conflict saved since the preview
        session.rollback()
        raise LicenseImportError(CHANGED, 409, "import_changed") from None
    result = counts(plan)
    batch.committed_at, batch.result, batch.plan, batch.rows = at, result, plan, []
    audit.record(session, tid, audit.actor_of(principal), "master_sheet.import", "import",
                 batch.id, after={"file_size": batch.size, **result})
    session.commit()
    return result


def template_bytes() -> bytes:
    """The empty master sheet (.xlsx) with the expected header row."""
    book = Workbook()
    book.active.append(list(master_sheet.COLUMNS.values()))
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
