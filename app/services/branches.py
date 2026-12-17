"""Branch management (docs/features/branches.md): create, edit, deactivate. A branch is never
deleted: its licenses and cases are history. A deactivated branch gets no new case and no
new license (app.services.case_opening, intake, import_plan).

Scope (branches:manage): a tenant-wide grant manages every branch; a region grant the
branches of its region, and creates branches only there; a branch grant edits its own
branch only. Anything outside the caller's scope answers 404, like a missing branch.
Every change is audited (`branch.create`, `branch.update` with before/after).
"""
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Asset, Branch, Case, Company, Region, Tenant
from app.services import audit
from app.services.access import Principal, rescoped

MAX_CODE, MAX_NAME, MAX_TEXT = 64, 200, 200
NOT_FOUND = "هذا الفرع غير موجود"
NO_REGION = "هذه المنطقة غير موجودة"
CODE_TAKEN = "كود الفرع مستخدم لفرع آخر"
CODE_UNIQUE = "uq_branches_tenant_id_code"
EDITABLE = ("name", "city", "municipality", "region_id", "is_active", "attributes")


class BranchError(Exception):
    def __init__(self, message: str, status: int, code: str | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


@dataclass(frozen=True)
class BranchFields:
    code: str
    name: str
    city: str | None = None
    municipality: str | None = None
    region_id: int | None = None
    attributes: dict[str, str] | None = None


def snapshot(branch: Branch) -> dict[str, Any]:
    return {"code": branch.code, "name": branch.name, "city": branch.city,
            "municipality": branch.municipality, "region_id": branch.region_id,
            "is_active": branch.is_active, "attributes": branch.attributes}


def _clean(value: str | None) -> str | None:
    return (value or "").strip() or None


def region_in_tenant(session: Session, tid: str, region_id: int | None) -> Region | None:
    """The region, or None for "no region". Another tenant's id is the same 422 as a
    missing one."""
    if region_id is None:
        return None
    region = session.scalars(select(Region).where(Region.tenant_id == tid,
                                                  Region.id == region_id)).first()
    if region is None:
        raise BranchError(NO_REGION, 422)
    return region


def _may_place(principal: Principal, region_id: int | None) -> None:
    if not principal.can_in_region("branches", "manage", region_id):
        raise BranchError("غير مسموح لك بإدارة الفروع في هذه المنطقة", 403)


def default_company(session: Session, tid: str) -> Company:
    company = session.scalars(select(Company).where(Company.tenant_id == tid)
                              .order_by(Company.id)).first()
    if company is None:
        tenant = session.get(Tenant, tid)
        company = Company(tenant_id=tid, name=tenant.name if tenant else tid)
        session.add(company)
        session.flush()
    return company


def _code_taken(error: IntegrityError) -> bool:
    """The unique (tenant_id, code) constraint, by its name (PostgreSQL) or its columns
    (SQLite names no constraint)."""
    text = str(error.orig)
    return CODE_UNIQUE in text or "branches.tenant_id, branches.code" in text


def create(session: Session, principal: Principal, fields: BranchFields,
           ref: dict[str, Any] | None = None) -> Branch:
    """A new active branch. 409 when the code is taken (also by an inactive branch: codes
    are never reused). Audited; flushes, the caller commits."""
    tid = principal.tenant_id
    region_in_tenant(session, tid, fields.region_id)
    _may_place(principal, fields.region_id)
    code, name = fields.code.strip(), fields.name.strip()
    if session.scalars(select(Branch.id).where(Branch.tenant_id == tid,
                                               Branch.code == code)).first() is not None:
        raise BranchError(CODE_TAKEN, 409, "branch_code_taken")
    branch = Branch(tenant_id=tid, company_id=default_company(session, tid).id, code=code,
                    name=name, city=_clean(fields.city),
                    municipality=_clean(fields.municipality), region_id=fields.region_id,
                    attributes=fields.attributes or None, is_active=True)
    session.add(branch)
    try:
        session.flush()
    except IntegrityError as e:          # the same code saved by another request since
        if not _code_taken(e):
            raise
        session.rollback()
        raise BranchError(CODE_TAKEN, 409, "branch_code_taken") from None
    audit.record(session, tid, audit.actor_of(principal), "branch.create", "branch",
                 branch.id, after={**snapshot(branch), **(ref or {})})
    return branch


def in_scope(session: Session, principal: Principal, branch_id: int,
             lock: bool = False) -> Branch:
    """The branch when the caller may manage it; anything else is the same 404. With
    lock=True the row is locked first and a region grant is checked on the branch's region
    as it is now (access.rescoped), not as it was when the request started."""
    q = select(Branch).where(Branch.tenant_id == principal.tenant_id, Branch.id == branch_id)
    branch = session.scalars(q.with_for_update() if lock else q).first()
    who = rescoped(session, principal) if lock and branch is not None else principal
    if branch is None or not who.can("branches", "manage", branch.id):
        raise BranchError(NOT_FOUND, 404)
    return branch


def _running_cases(session: Session, branch: Branch) -> int:
    return len(session.scalars(select(Case.id).join(Asset, Case.asset_id == Asset.id).where(
        Case.tenant_id == branch.tenant_id, Asset.tenant_id == branch.tenant_id,
        Asset.branch_id == branch.id, Case.state.in_(ACTIVE_CASE_STATES))).all())


def apply_changes(session: Session, principal: Principal, branch: Branch,
                  changes: dict[str, Any], ref: dict[str, Any] | None = None) -> Branch:
    """Change the fields sent (EDITABLE only; the code never changes). Moving a branch to
    another region needs the right on that region too. Deactivating is refused while a
    case of the branch runs. Audited when something changed; flushes."""
    unknown = set(changes) - set(EDITABLE)
    if unknown:
        raise BranchError("حقل لا يمكن تغييره: " + "، ".join(sorted(unknown)), 422)
    before = snapshot(branch)
    if "region_id" in changes and changes["region_id"] != branch.region_id:
        region_in_tenant(session, branch.tenant_id, changes["region_id"])
        _may_place(principal, changes["region_id"])
        branch.region_id = changes["region_id"]
    if "name" in changes:
        branch.name = changes["name"].strip()
    for key in ("city", "municipality"):
        if key in changes:
            setattr(branch, key, _clean(changes[key]))
    if "attributes" in changes:                     # merged: keys not sent stay
        branch.attributes = {**(branch.attributes or {}), **changes["attributes"]} or None
    if changes.get("is_active") is False and branch.is_active:
        running = _running_cases(session, branch)
        if running:
            raise BranchError(f"للفرع {running} حالة تجديد مفتوحة؛ أغلقها قبل إيقاف الفرع",
                              409, "branch_has_running_cases")
    if "is_active" in changes:
        branch.is_active = bool(changes["is_active"])
    if snapshot(branch) != before:
        session.flush()
        audit.record(session, branch.tenant_id, audit.actor_of(principal), "branch.update",
                     "branch", branch.id, before=before,
                     after={**snapshot(branch), **(ref or {})})
    return branch


def update(session: Session, principal: Principal, branch_id: int,
           changes: dict[str, Any]) -> Branch:
    """Edit or (de)activate a branch the caller manages. Commits."""
    branch = apply_changes(session, principal, in_scope(session, principal, branch_id,
                                                        lock=True), changes)
    session.commit()
    return branch
