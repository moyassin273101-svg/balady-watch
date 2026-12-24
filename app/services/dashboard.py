"""Read-only queries that feed the Streamlit dashboard."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Query, Session

from app import rules
from app.models import Alert, Branch, License
from app.portals.registry import KindLabels
from app.tenancy import current_tenant

# {asset kind: Arabic label}, live from the Portal Adapters (app.portals).
LICENSE_TYPE_AR: Mapping[str, str] = KindLabels()

# Display state derived from days left (independent of the stored workflow status).
STATE_AR: dict[str, str] = {
    "expired": "منتهي",
    "critical": "حرج (أسبوع)",
    "due_30": "خلال 30 يوم",
    "due_90": "خلال 90 يوم",
    "ok": "ساري",
}

LEVEL_AR: dict[str, str] = {
    "critical": "حرج",
    "escalate": "تصعيد",
    "warn": "تحذير",
    "info": "تذكير",
}

STATUS_AR: dict[str, str] = {
    "active": "نشط",
    "renewing": "تحت التجديد",
    "in_renewal": "قيد التجديد",
    "expired": "منتهي",
}

_SEVERITY: dict[str, int] = {"critical": 0, "escalate": 1, "warn": 2, "info": 3}


def license_state(days_left: int) -> str:
    if days_left < 0:
        return "expired"
    if days_left <= 7:
        return "critical"
    if days_left <= 30:
        return "due_30"
    if days_left <= 90:
        return "due_90"
    return "ok"


@dataclass(frozen=True)
class Kpis:
    total: int
    expired: int
    due_30: int
    renewing: int


@dataclass(frozen=True)
class LicenseRow:
    license_id: int
    branch_code: str
    branch_name: str
    city: str
    type: str
    number: str
    expiry_date: date
    days_left: int
    state: str
    status: str


@dataclass(frozen=True)
class ActionItem:
    license_id: int
    branch_code: str
    branch_name: str
    city: str
    type: str
    days_left: int
    level: str
    message: str
    dependency_issues: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DependencyWarning:
    license_id: int
    branch_code: str
    branch_name: str
    city: str
    balady_expiry: date
    issues: list[str]


@dataclass(frozen=True)
class AlertRow:
    created_at: str
    branch_code: str
    branch_name: str
    type: str
    level: str
    message: str


def _licenses(session: Session, tenant_id: str | None) -> Query:
    return session.query(License).filter(License.tenant_id == current_tenant(tenant_id),
                                         License.superseded_at.is_(None))


def _all_licenses(session: Session, tenant_id: str | None = None) -> list[License]:
    return _licenses(session, tenant_id).join(Branch).order_by(License.expiry_date).all()


def kpis(session: Session, today: date | None = None,
         tenant_id: str | None = None) -> Kpis:
    lics = _licenses(session, tenant_id).all()
    days = [l.days_left(today) for l in lics]
    return Kpis(
        total=len(lics),
        expired=sum(1 for d in days if d < 0),
        due_30=sum(1 for d in days if 0 <= d <= 30),
        renewing=sum(1 for l in lics if l.status == "renewing"),
    )


def action_items(session: Session, today: date | None = None,
                 tenant_id: str | None = None) -> list[ActionItem]:
    """Licenses needing action now: critical/escalate, or any alert with a
    dependency problem. Most severe first, then fewest days left."""
    items: list[ActionItem] = []
    for lic in _all_licenses(session, tenant_id):
        result = rules.evaluate(lic, today)
        if not result:
            continue
        level, msg = result
        deps = rules.check_dependencies(lic)
        if level not in ("critical", "escalate") and not deps:
            continue
        b = lic.branch
        items.append(ActionItem(
            license_id=lic.id, branch_code=b.code, branch_name=b.name, city=b.city or "",
            type=lic.type, days_left=lic.days_left(today), level=level, message=msg,
            dependency_issues=deps,
        ))
    items.sort(key=lambda i: (_SEVERITY[i.level], i.days_left))
    return items


def license_rows(session: Session, today: date | None = None, *,
                 city: str | None = None, type_: str | None = None,
                 state: str | None = None, tenant_id: str | None = None) -> list[LicenseRow]:
    rows: list[LicenseRow] = []
    for lic in _all_licenses(session, tenant_id):
        b = lic.branch
        days = lic.days_left(today)
        row = LicenseRow(
            license_id=lic.id, branch_code=b.code, branch_name=b.name, city=b.city or "",
            type=lic.type, number=lic.number or "", expiry_date=lic.expiry_date,
            days_left=days, state=license_state(days), status=lic.status,
        )
        if city and row.city != city:
            continue
        if type_ and row.type != type_:
            continue
        if state and row.state != state:
            continue
        rows.append(row)
    return rows


def cities(session: Session, tenant_id: str | None = None) -> list[str]:
    q = session.query(Branch.city).filter(Branch.tenant_id == current_tenant(tenant_id))
    return sorted({c for (c,) in q.distinct() if c})


def dependency_warnings(session: Session,
                        tenant_id: str | None = None) -> list[DependencyWarning]:
    out: list[DependencyWarning] = []
    for lic in _licenses(session, tenant_id).filter(License.type == "balady").all():
        issues = rules.check_dependencies(lic)
        if issues:
            b = lic.branch
            out.append(DependencyWarning(
                license_id=lic.id, branch_code=b.code, branch_name=b.name,
                city=b.city or "", balady_expiry=lic.expiry_date, issues=issues,
            ))
    out.sort(key=lambda w: w.balady_expiry)
    return out


def recent_alerts(session: Session, limit: int = 100,
                  tenant_id: str | None = None) -> list[AlertRow]:
    # Outer joins: a violation alert may have no license (unlinked); it still shows.
    q = (session.query(Alert, License, Branch)
         .filter(Alert.tenant_id == current_tenant(tenant_id))
         .outerjoin(License, Alert.license_id == License.id)
         .outerjoin(Branch, License.branch_id == Branch.id)
         .order_by(Alert.created_at.desc(), Alert.id.desc())
         .limit(limit))
    return [
        AlertRow(created_at=a.created_at.strftime("%Y-%m-%d %H:%M"),
                 branch_code=b.code if b else "—", branch_name=b.name if b else "—",
                 type=l.type if l else a.kind, level=a.level, message=a.message)
        for a, l, b in q.all()
    ]
