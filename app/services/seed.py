"""Demo data: 20 branches across Saudi cities with a realistic mix of states."""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.migrations import reset_schema
from app.models import Branch, Company, License, Region, RenewalJob, User
from app.services import audit
from app.services.cases import open_due_cases
from app.services.robots import ensure_robot_setup
from app.services.tenants import UnknownTenantError, ensure_tenant
from app.services.users import create_user, ensure_roles, grant_role
from app.tenancy import DEFAULT_TENANT_ID, current_tenant

DEMO_COMPANY = "Demo Retail"

# (code, branch name, city, {license_type: days_until_expiry}, renewing_types)
# Scenarios covered: expired, critical (<=7), escalate (<=30), warn (<=60),
# info (<=90), healthy, Balady without Civil Defense, Civil Defense expiring
# before Balady, and licenses already in the renewal queue.
DEMO_BRANCHES: list[tuple[str, str, str, dict[str, int], tuple[str, ...]]] = [
    ("RYD-001", "فرع العليا", "الرياض", {"balady": 5, "civil_defense": 200, "commercial_register": 310}, ()),
    ("RYD-002", "فرع النخيل", "الرياض", {"balady": 240, "civil_defense": 260, "commercial_register": 180, "signboard": 22}, ()),
    ("JED-014", "فرع التحلية", "جدة", {"balady": 45, "civil_defense": 20, "commercial_register": 400}, ()),
    ("JED-021", "فرع الروضة", "جدة", {"balady": -12, "civil_defense": 150, "commercial_register": 95}, ("balady",)),
    ("DMM-007", "فرع الشاطئ", "الدمام", {"balady": 85, "commercial_register": 25}, ()),
    ("KHB-003", "فرع الكورنيش", "الخبر", {"balady": 300, "civil_defense": 330, "commercial_register": 290}, ()),
    ("MKH-005", "فرع العزيزية", "مكة المكرمة", {"balady": 28, "civil_defense": 14, "commercial_register": 120}, ("balady",)),
    ("MED-002", "فرع قباء", "المدينة المنورة", {"balady": 60, "civil_defense": 400, "signboard": -5}, ()),
    ("TIF-001", "فرع شهار", "الطائف", {"balady": 180, "civil_defense": 190, "commercial_register": 2}, ()),
    ("ABH-003", "فرع المنسك", "أبها", {"balady": 400, "civil_defense": 400, "commercial_register": 365}, ()),
    ("KMS-004", "فرع الضيافة", "خميس مشيط", {"balady": 75, "civil_defense": 70, "commercial_register": 200}, ()),
    ("TBK-001", "فرع المروج", "تبوك", {"balady": 7, "civil_defense": 3, "commercial_register": 260}, ()),
    ("HAL-002", "فرع السمراء", "حائل", {"balady": 150, "civil_defense": 160, "commercial_register": 55}, ()),
    ("BRD-006", "فرع الريان", "بريدة", {"balady": 33, "civil_defense": 210, "commercial_register": 340}, ()),
    ("UNZ-001", "فرع الصفاء", "عنيزة", {"balady": 210, "civil_defense": 220, "signboard": 40}, ()),
    ("HAS-002", "فرع المبرز", "الأحساء", {"balady": -3, "civil_defense": 300, "commercial_register": 15}, ()),
    ("JZN-001", "فرع الشاطئ الجنوبي", "جازان", {"balady": 19, "commercial_register": 280}, ()),
    ("NJR-001", "فرع الفيصلية", "نجران", {"balady": 365, "civil_defense": 380, "commercial_register": 330}, ()),
    ("JBL-003", "فرع الفناتير", "الجبيل", {"balady": 52, "civil_defense": 90, "commercial_register": -30}, ("commercial_register",)),
    ("YNB-001", "فرع النخيل", "ينبع", {"balady": 120, "civil_defense": 110, "commercial_register": 88}, ()),
]

# region code -> (Arabic name, branch code prefixes)
DEMO_REGIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "central": ("المنطقة الوسطى", ("RYD", "BRD", "UNZ")),
    "western": ("المنطقة الغربية", ("JED", "MKH", "MED", "TIF", "YNB")),
    "eastern": ("المنطقة الشرقية", ("DMM", "KHB", "HAS", "JBL")),
    "southern": ("المنطقة الجنوبية", ("ABH", "KMS", "JZN", "NJR")),
    "northern": ("المنطقة الشمالية", ("TBK", "HAL")),
}

# Keycloak demo users (infra/keycloak/import/deraah-realm.json), pre-registered so their
# first login links by verified email. No admin here: the first admin is always created
# with `python cli.py create-admin <email>`.
DEMO_USERS: list[tuple[str, str, str, str | None]] = [
    ("licensing.manager@deraah.test", "licensing_manager", "global", None),
    ("riyadh.manager@deraah.test", "regional_manager", "region", "central"),
    ("finance@deraah.test", "finance_approver", "global", None),
    ("accountant@deraah.test", "accountant", "global", None),
    ("officer.ryd001@deraah.test", "branch_officer", "branch", "RYD-001"),
    ("procurement@deraah.test", "procurement", "global", None),
    ("viewer@deraah.test", "viewer", "global", None),
    ("robot.operator@deraah.test", "robot_operator", "global", None),
]
# balady_main: the operator runs the attended robots, the licensing manager gets Nafath.
DEMO_ROBOT_OPERATOR = "robot.operator@deraah.test"
DEMO_NAFATH_OWNER = "licensing.manager@deraah.test"


class SeedError(RuntimeError):
    """Raised when the DB already has data and reset was not requested."""


def seed_demo(session: Session, today: date | None = None, reset: bool = False,
              tenant_id: str | None = None) -> int:
    """Create demo data. Returns the number of branches created. Commits.

    reset=True drops every table and rebuilds the schema from the migrations first.
    """
    tid = current_tenant(tenant_id)
    if reset:
        # The rebuilt schema only holds the default tenant (migration 0002): refuse any
        # other tenant before dropping anything.
        if tid != DEFAULT_TENANT_ID:
            raise UnknownTenantError(
                f"الجهة (tenant) '{tid}' مش هتبقى موجودة بعد --reset — مفيش حاجة اتمسحت؛ "
                f"شيل DEFAULT_TENANT أو خليه '{DEFAULT_TENANT_ID}'")
        engine = session.get_bind()
        session.close()
        reset_schema(engine)
    elif session.query(Branch).filter_by(tenant_id=tid).count():
        raise SeedError("قاعدة البيانات فيها بيانات بالفعل — استخدم --reset لمسحها وإعادة التعبئة")

    t = today or date.today()
    ensure_tenant(session, tid)
    company = Company(tenant_id=tid, name=DEMO_COMPANY)
    session.add(company)
    regions = {code: Region(tenant_id=tid, code=code, name=name)
               for code, (name, _) in DEMO_REGIONS.items()}
    session.add_all(regions.values())
    session.flush()
    region_of = {prefix: regions[code] for code, (_, prefixes) in DEMO_REGIONS.items()
                 for prefix in prefixes}
    for code, name, city, lics, renewing in DEMO_BRANCHES:
        branch = Branch(tenant_id=tid, company_id=company.id, code=code, name=name, city=city,
                        municipality=f"أمانة {city}", region_id=region_of[code[:3]].id)
        session.add(branch)
        session.flush()
        for lic_type, days in lics.items():
            lic = License(tenant_id=tid, branch_id=branch.id, type=lic_type,
                          number=f"{code}-{lic_type[:3].upper()}",
                          issue_date=t + timedelta(days=days - 365),
                          expiry_date=t + timedelta(days=days),
                          status="renewing" if lic_type in renewing else "active")
            session.add(lic)
            session.flush()
            if lic_type in renewing:
                session.add(RenewalJob(tenant_id=tid, license_id=lic.id))
    _seed_users(session, tid)
    account = next(a for a in ensure_robot_setup(session, tid) if a.key == "balady_main")
    people = {u.email: u.id for u in session.query(User).filter(
        User.tenant_id == tid, User.email.in_((DEMO_ROBOT_OPERATOR, DEMO_NAFATH_OWNER)))}
    account.robot_operator_user_id = people[DEMO_ROBOT_OPERATOR]
    account.nafath_owner_user_id = people[DEMO_NAFATH_OWNER]
    session.commit()
    open_due_cases(session, today=t, tenant_id=tid)   # renewal cases for the 90-day window
    return len(DEMO_BRANCHES)


def _seed_users(session: Session, tid: str) -> None:
    ensure_roles(session, tid)
    for email, role, scope_type, scope_code in DEMO_USERS:
        if session.query(User).filter_by(tenant_id=tid, email=email).count():
            continue
        user = create_user(session, tid, email, None, audit.CLI)
        grant_role(session, tid, user.id, role, scope_type, scope_code, audit.CLI)
