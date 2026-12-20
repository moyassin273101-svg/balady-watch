"""Excel import through the API (docs/features/license-intake.md, part 2): a preview that
writes no license, then a commit of the valid rows.

preview(): the sheet is read (app/services/import_file.py), every row is checked with the
same field rules as the reviewed upload and against the caller's branch scope, and the
answer says what each row would do: a new branch, a new license, a license that supersedes
the current one, or nothing (unchanged). The parsed rows are kept in `license_imports`.

commit(): the plan is computed again from the stored rows; if the data changed since the
preview so that any row would now do something else, nothing is written (409). Otherwise
the valid rows are written in ONE transaction: all of them or none.

A row is refused (never guessed) when: its branch is unknown to the caller (missing, or
outside their scope: the same message), a new branch would be created without a
tenant-wide grant, the same license appears twice in the file, or the license it replaces
has a running case and the new expiry is not later (that needs a person's decision: use
the certificate upload).
"""
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import DRAFT_TTL, VERSIONED_EXCEPT, Asset, Branch, Company, LicenseImport, Tenant
from app.portals.registry import import_aliases
from app.services import audit, import_file, supersede
from app.services.access import Principal
from app.services.importer import ImportFileError
from app.services.licenses import asset_fields, field_problems
from app.timeutil import utc_now

NO_BRANCH = "الفرع غير موجود أو خارج صلاحيتك"
NOT_FOUND = "عملية الاستيراد غير موجودة"
CHANGED = "تغيّرت البيانات أو الصلاحيات منذ المعاينة؛ ارفع الملف من جديد لمعاينة محدَّثة"
MAX_CODE = 64
OPEN_PREVIEWS = 5               # per user; older uncommitted previews are removed


class LicenseImportError(Exception):
    def __init__(self, message: str, status: int, code: str | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def _license_action(session: Session, tid: str, branch: Branch, kind: str,
                    number: str | None, expiry: date, can_settle: bool) -> tuple[str, list[str]]:
    """(action, reasons) for a row on an existing branch."""
    if kind in VERSIONED_EXCEPT:
        same = session.scalars(select(Asset.id).where(
            Asset.tenant_id == tid, Asset.branch_id == branch.id, Asset.kind == kind,
            Asset.number == number, Asset.expiry_date == expiry,
            Asset.superseded_at.is_(None))).first()
        return ("unchanged" if same else "new_license"), []
    found = supersede.plan(session, tid, branch.id, kind, expiry)
    if not found.assets:
        return "new_license", []
    if any(a.number == number and a.expiry_date == expiry for a in found.assets):
        return "unchanged", []
    if found.case is not None and found.case_rule == "ask":
        return "supersede", ["للترخيص الحالي حالة تجديد مفتوحة وتاريخ الانتهاء الجديد ليس أحدث؛ "
                             "ارفع الشهادة من شاشة التراخيص لتحديد مصير الحالة"]
    if found.case is not None and not can_settle:
        return "supersede", ["للترخيص الحالي حالة تجديد مفتوحة؛ استبداله لمدير التراخيص"]
    return "supersede", []


def build_plan(session: Session, principal: Principal,
               rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What each row would do now. Pure read: nothing is added to the session."""
    tid = principal.tenant_id
    aliases = import_aliases()
    branches = {b.code: b for b in session.scalars(select(Branch).where(
        Branch.tenant_id == tid))}
    may_add_branch = principal.can("imports", "create")           # tenant-wide grant
    pending: set[str] = set()                                     # new branches of this file
    seen: set[tuple[str, str, str | None]] = set()
    plan: list[dict[str, Any]] = []
    for row in rows:
        reasons = list(row["problems"])
        code, kind = row["code"], aliases.get(row["type"])
        number = row["number"] or None
        expiry = date.fromisoformat(row["expiry"]) if row["expiry"] else None
        action, new_branch = None, False
        if not code:
            reasons.append("كود الفرع فارغ")
        elif len(code) > MAX_CODE:
            reasons.append(f"كود الفرع أطول من {MAX_CODE} حرفًا")
        if kind is None:
            reasons.append(f"نوع ترخيص غير معروف: {row['type'][:40] or '(فارغ)'}")
        elif expiry is None:
            reasons.append("تاريخ الانتهاء فارغ أو غير صالح (المتوقع YYYY-MM-DD أو DD/MM/YYYY)")
        else:
            reasons.extend(field_problems(kind, number, None, expiry))
        branch = branches.get(code)
        visible = branch is not None and principal.can("branches", "read", branch.id) \
            and principal.can("imports", "create", branch.id)
        if code and branch is None and may_add_branch:
            new_branch = code not in pending
            if new_branch and not row["name"]:
                reasons.append(f"اسم الفرع مطلوب للفرع الجديد {code}")
        elif code and not visible:
            reasons.append(NO_BRANCH)
        elif branch is not None and not branch.is_active:
            reasons.append("هذا الفرع موقوف؛ لا تُضاف له تراخيص جديدة")
        key = (code, kind or "", number if kind in VERSIONED_EXCEPT else None)
        if not reasons and key in seen:
            reasons.append("الترخيص مكرَّر في الملف للفرع والنوع نفسيهما")
        if not reasons and kind is not None and expiry is not None:
            seen.add(key)
            if branch is None:
                action = "new_license"
                pending.add(code)
            else:
                action, why = _license_action(
                    session, tid, branch, kind, number, expiry,
                    principal.can("assets", "update", branch.id))
                reasons.extend(why)
        plan.append({"row": row["row"], "branch_code": code, "branch_name": row["name"],
                     "kind": kind, "number": number, "expiry_date": row["expiry"],
                     "valid": not reasons, "action": action if not reasons else None,
                     "new_branch": new_branch and not reasons, "reasons": reasons})
    return plan


def counts(plan: list[dict[str, Any]]) -> dict[str, int]:
    valid = [p for p in plan if p["valid"]]
    return {"rows": len(plan), "valid": len(valid), "invalid": len(plan) - len(valid),
            "new_branches": sum(1 for p in valid if p["new_branch"]),
            "new_licenses": sum(1 for p in valid if p["action"] == "new_license"),
            "superseded": sum(1 for p in valid if p["action"] == "supersede"),
            "unchanged": sum(1 for p in valid if p["action"] == "unchanged")}


def preview(session: Session, principal: Principal, filename: str, data: bytes,
            now: datetime | None = None) -> LicenseImport:
    """Parse and plan; keep the parsed rows for the commit. No license or branch is written.
    Commits the import row and its audit row (`asset.import_preview`, counts only)."""
    at = now or utc_now()
    if not data:
        raise LicenseImportError("الملف فارغ", 400)
    if len(data) > import_file.MAX_BYTES:
        raise LicenseImportError("حجم الملف أكبر من 5 ميجابايت", 413)
    try:
        rows = import_file.read_rows(data)
    except ImportFileError as e:
        raise LicenseImportError(str(e), 415 if str(e) == import_file.NOT_XLSX else 422) from None
    plan = build_plan(session, principal, rows)
    _purge(session, principal, at)
    name = (filename or "").strip()[-255:] or "import.xlsx"
    batch = LicenseImport(tenant_id=principal.tenant_id, created_by=principal.user_id,
                          filename=name, size=len(data), rows=rows, plan=plan,
                          created_at=at, expires_at=at + DRAFT_TTL)
    session.add(batch)
    session.flush()
    audit.record(session, principal.tenant_id, audit.actor_of(principal),
                 "asset.import_preview", "import", batch.id, after=counts(plan))
    session.commit()
    return batch


def _purge(session: Session, principal: Principal, at: datetime,
           kind: str = "licenses") -> None:
    """Previews are working data, not records: the tenant's expired uncommitted ones go,
    and the caller keeps at most OPEN_PREVIEWS - 1 older ones of this kind. Committed
    imports stay."""
    tid = principal.tenant_id
    open_ = (LicenseImport.tenant_id == tid, LicenseImport.committed_at.is_(None))
    session.execute(delete(LicenseImport).where(*open_, LicenseImport.expires_at <= at))
    mine = session.scalars(select(LicenseImport.id).where(
        *open_, LicenseImport.created_by == principal.user_id, LicenseImport.kind == kind)
        .order_by(LicenseImport.id.desc())).all()
    if len(mine) >= OPEN_PREVIEWS:
        session.execute(delete(LicenseImport).where(
            LicenseImport.tenant_id == tid, LicenseImport.id.in_(mine[OPEN_PREVIEWS - 1:])))


def get_import(session: Session, principal: Principal, import_id: int,
               now: datetime | None = None, lock: bool = False,
               committed_ok: bool = False, kind: str = "licenses") -> LicenseImport:
    """The caller's own import (or any, for a tenant-wide admin): 404 otherwise, 409 once
    committed (unless `committed_ok`: the commit route answers again with the result), 410
    when expired."""
    q = select(LicenseImport).where(LicenseImport.tenant_id == principal.tenant_id,
                                    LicenseImport.id == import_id, LicenseImport.kind == kind)
    batch = session.scalars(q.with_for_update() if lock else q).first()
    if batch is None or not (batch.created_by == principal.user_id
                             or principal.can("imports", "manage")):
        raise LicenseImportError(NOT_FOUND, 404)
    if batch.committed_at is not None:
        if committed_ok:
            return batch
        raise LicenseImportError("سبق تنفيذ هذا الاستيراد", 409, "import_already_committed")
    if batch.expires_at <= (now or utc_now()):
        raise LicenseImportError("انتهت صلاحية المعاينة؛ ارفع الملف من جديد", 410,
                                 "import_expired")
    return batch


def _company(session: Session, tid: str) -> Company:
    company = session.scalars(select(Company).where(Company.tenant_id == tid)
                              .order_by(Company.id)).first()
    if company is None:
        tenant = session.get(Tenant, tid)
        company = Company(tenant_id=tid, name=tenant.name if tenant else tid)
        session.add(company)
        session.flush()
    return company


def _essence(plan: list[dict[str, Any]]) -> list[tuple]:
    return [(p["row"], p["valid"], p["action"], p["new_branch"]) for p in plan]


def apply_plan(session: Session, tid: str, actor: audit.Actor, plan: list[dict[str, Any]],
               rows: list[dict[str, Any]], at: datetime, ref: dict[str, Any],
               may_settle: Callable[[int], bool], company_id: int | None = None) -> None:
    """Write a plan's valid rows in the caller's transaction (flushes; the caller commits or
    rolls back): new branches, new licenses, and the supersede of the ones they replace.
    The API commit and the CLI import both write through here. `ref` names the import in
    each audit row."""
    by_row = {r["row"]: r for r in rows}
    branches = {b.code: b for b in session.scalars(select(Branch).where(
        Branch.tenant_id == tid))}
    label = "import:" + str(next(iter(ref.values())))
    for item in (p for p in plan if p["valid"] and p["action"] != "unchanged"):
        source = by_row[item["row"]]
        branch = branches.get(item["branch_code"])
        if branch is None:
            branch = Branch(tenant_id=tid, code=item["branch_code"], name=source["name"],
                            company_id=company_id or _company(session, tid).id,
                            city=source["city"] or None)
            session.add(branch)
            session.flush()
            branches[branch.code] = branch
            audit.record(session, tid, actor, "branch.create", "branch", branch.id,
                         after={"code": branch.code, "name": branch.name,
                                "city": branch.city, **ref})
        new = Asset(tenant_id=tid, branch_id=branch.id, kind=item["kind"],
                    number=item["number"], status="active",
                    expiry_date=date.fromisoformat(item["expiry_date"]),
                    source_file=label[:255])
        session.add(new)
        session.flush()
        archived = supersede.supersede(session, new, actor, at,
                                       may_settle=may_settle(branch.id))
        audit.record(session, tid, actor, "asset.create", "asset", new.id,
                     after={**asset_fields(new), "source": "import", **ref,
                            "supersedes": [a.id for a in archived]})


def commit(session: Session, principal: Principal, import_id: int,
           now: datetime | None = None) -> dict[str, int]:
    """Write the valid rows of a previewed import, all or nothing. Audited: `branch.create`,
    `asset.create`, `asset.supersede` per row and one `asset.import` with the counts.
    Idempotent: an import that is already committed writes nothing and returns the counts
    of its one commit, so a client that lost the first answer can ask again."""
    at = now or utc_now()
    tid, actor = principal.tenant_id, audit.actor_of(principal)
    batch = get_import(session, principal, import_id, at, lock=True, committed_ok=True)
    if batch.committed_at is not None:
        result = dict(batch.result)
        session.rollback()               # releases the row lock; nothing was written
        return result
    codes = {p["branch_code"] for p in batch.plan if p["valid"]}
    for branch_id in sorted(session.scalars(select(Branch.id).where(
            Branch.tenant_id == tid, Branch.code.in_(codes)))):
        supersede.lock_branch(session, tid, branch_id)
    plan = build_plan(session, principal, batch.rows)
    if _essence(plan) != _essence(batch.plan):
        raise LicenseImportError(CHANGED, 409, "import_changed")
    try:
        apply_plan(session, tid, actor, plan, batch.rows, at, {"import_id": batch.id},
                   lambda branch_id: principal.can("assets", "update", branch_id))
    except supersede.SupersedeError as e:
        session.rollback()
        raise LicenseImportError(e.message, e.status, e.code) from None
    except IntegrityError:               # e.g. another import created the same branch code
        session.rollback()
        raise LicenseImportError(CHANGED, 409, "import_changed") from None
    result = counts(plan)
    # The parsed cells are not needed any more: only the plan and the counts are kept.
    batch.committed_at, batch.result, batch.plan, batch.rows = at, result, plan, []
    audit.record(session, tid, actor, "asset.import", "import", batch.id,
                 after={"file_size": batch.size, **result})
    session.commit()
    return result
