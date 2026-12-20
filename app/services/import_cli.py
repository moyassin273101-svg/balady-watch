"""The operator's Excel import (`python cli.py import <file>`).

It writes through the same plan as the API import (app/services/import_plan.py): the file is
read with the same safety checks, every row gets the same field rules, and a row whose
branch already has a license of the kind creates a **new version** that archives the old
one. An expiry date is never changed in place and nothing is deleted. There is no preview
step: the valid rows are written in one transaction and the refused rows are reported.

The operator runs it on the server and acts for the whole tenant: no branch scope applies,
new branches may be created, and a running case of a replaced license is closed when the
new expiry is later (otherwise the row is refused: use the certificate upload).
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Branch
from app.services import audit, import_file, import_plan, supersede
from app.services.importer import ImportFileError, RowError, _get_company

__all__ = ["ImportFileError", "ImportReport", "import_excel"]
from app.services.tenants import ensure_tenant
from app.timeutil import utc_now


@dataclass
class ImportReport:
    branches_created: int = 0
    licenses_created: int = 0          # every new license row, the superseding ones included
    licenses_superseded: int = 0       # of those, how many archived a current license
    unchanged: int = 0
    errors: list[RowError] = field(default_factory=list)


@dataclass(frozen=True)
class _Operator:
    """Stands where the API has a Principal: the whole tenant, every action."""
    tenant_id: str
    user_id: int = 0

    def can(self, resource: str, action: str, branch_id: int | None = None) -> bool:
        return True


def import_excel(session: Session, path: str | Path, company_name: str = "Demo Retail",
                 tenant_id: str | None = None, actor: audit.Actor = audit.SYSTEM,
                 now: datetime | None = None) -> ImportReport:
    """Import the first sheet of an .xlsx file. Audited like the API import: `branch.create`,
    `asset.create`, `asset.supersede` per row and one `asset.import` summary. Commits."""
    at = now or utc_now()
    name = Path(path).name
    try:
        data = Path(path).read_bytes()
    except OSError:
        raise ImportFileError("تعذّر فتح ملف Excel — تأكد أنه بصيغة .xlsx") from None
    if len(data) > import_file.MAX_BYTES:
        raise ImportFileError("حجم الملف أكبر من 5 ميجابايت")
    rows = import_file.read_rows(data)
    tid = ensure_tenant(session, tenant_id).id
    codes = {r["code"] for r in rows}
    for branch_id in sorted(session.scalars(select(Branch.id).where(
            Branch.tenant_id == tid, Branch.code.in_(codes)))):
        supersede.lock_branch(session, tid, branch_id)     # as the API commit does
    plan = import_plan.build_plan(session, _Operator(tid), rows)   # type: ignore[arg-type]
    counts = import_plan.counts(plan)
    try:
        company_id = _get_company(session, company_name, tid).id if counts["valid"] else None
        import_plan.apply_plan(session, tid, actor, plan, rows, at, {"file": name},
                               lambda _branch_id: True, company_id)
    except supersede.SupersedeError as e:
        session.rollback()
        raise ImportFileError(e.message) from None
    report = ImportReport(
        branches_created=counts["new_branches"],
        licenses_created=counts["new_licenses"] + counts["superseded"],
        licenses_superseded=counts["superseded"], unchanged=counts["unchanged"],
        errors=[RowError(p["row"], "؛ ".join(p["reasons"])) for p in plan if not p["valid"]])
    audit.record(session, tid, actor, "asset.import", "import", after={
        "file": name, "branches_created": report.branches_created,
        "licenses_created": report.licenses_created,
        "licenses_superseded": report.licenses_superseded, "unchanged": report.unchanged,
        "rows_refused": len(report.errors)})
    session.commit()
    return report
