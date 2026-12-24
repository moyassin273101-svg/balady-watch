"""Demo data: 20 branches across Saudi cities with a realistic mix of states."""
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.migrations import reset_schema
from app.models import Branch, Case, Company, License, Region, RenewalJob, Task, User
from app.services import audit
from app.services.agent_steps import record_agent_step
from app.services.cases import open_due_cases
from app.services.events import emit
from app.services.robot_registry import ensure_robot_setup
from app.services.seed_violations import seed_violations
from app.services.tenants import UnknownTenantError, ensure_tenant
from app.services.users import create_user, ensure_roles, grant_role
from app.tenancy import DEFAULT_TENANT_ID, current_tenant
from app.timeutil import riyadh_today, utc_now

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
              tenant_id: str | None = None, now: datetime | None = None) -> int:
    """Create demo data. Returns the number of branches created. Commits.

    reset=True drops every table and rebuilds the schema from the migrations first.
    """
    tid = current_tenant(tenant_id)
    if reset:
        # The rebuilt schema only holds the default tenant (migration 0002): refuse any
        # other tenant before dropping anything.
        if tid != DEFAULT_TENANT_ID:
            raise UnknownTenantError(
                f"الجهة (tenant) '{tid}' لن تكون موجودة بعد --reset — لم يُحذف شيء؛ "
                f"احذف DEFAULT_TENANT أو اجعله '{DEFAULT_TENANT_ID}'")
        engine = session.get_bind()
        session.close()
        reset_schema(engine)
    elif session.query(Branch).filter_by(tenant_id=tid).count():
        raise SeedError("قاعدة البيانات تحتوي بيانات بالفعل — استخدم --reset لمسحها وإعادة التعبئة")

    t = today or riyadh_today()
    seed_base(session, tid, t)
    seed_violations(session, tid, t)
    cases = open_due_cases(session, today=t, tenant_id=tid,   # the 90-day renewal window
                           actor=audit.CLI)
    _seed_case_progress(session, tid, cases, now or utc_now())
    audit.record(session, tid, audit.CLI, "seed.demo", "database",
                 after={"reset": reset, "branches": len(DEMO_BRANCHES), "cases": len(cases)})
    session.commit()
    return len(DEMO_BRANCHES)


def seed_base(session: Session, tid: str, t: date) -> None:
    """Regions, branches, licenses, demo users and the Balady robot account (operator and
    Nafath owner). No cases. Commits."""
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


# branch code -> what the agent did on its Balady case, so the demo has agent steps, "my
# tasks" and a robot step to start before the agent itself runs (agents/renewal/, P2.3).
# Each entry: agent steps on step 1 as (tool, decision, confidence, Arabic summary), then the
# step the case waits on: (step key, assignee email or None, assigned days ago, due in days).
DEMO_PROGRESS: dict[str, tuple[tuple[tuple[str, str, float, str], ...],
                               tuple[str, str | None, float, float]]] = {
    "RYD-001": ((
        ("read_asset", "info", 0.99, "رخصة بلدي لفرع العليا تنتهي خلال 5 أيام: التجديد عاجل."),
        ("check_dependencies", "approved", 0.96,
         "شهادة الدفاع المدني والسجل التجاري ساريان وينتهيان بعد رخصة بلدي."),
        ("read_documents", "approved", 0.91,
         "قرأ الوكيل نتيجة الروبوت: رقم الطلب وفاتورة سداد موجودان."),
        ("request_robot_run", "info", 0.95,
         "قدّم الروبوت طلب التجديد على بوابة بلدي: الرسوم بانتظار الاعتماد."),
    ), ("approve_fees", "finance@deraah.test", 1, 4)),
    "JED-014": ((
        ("read_asset", "info", 0.99, "رخصة بلدي لفرع التحلية تنتهي خلال 45 يومًا."),
        ("check_dependencies", "rejected", 0.94,
         "شهادة الدفاع المدني تنتهي خلال 20 يومًا، أي قبل رخصة بلدي: يجب تجديدها أولًا."),
        ("create_human_task", "handoff_human", 0.55,
         "لا يُشغَّل روبوت التقديم قبل تجديد شهادة الدفاع المدني: القرار لمدير التراخيص."),
    ), ("submit_renewal", DEMO_NAFATH_OWNER, 6, -1)),
    "BRD-006": ((
        ("read_asset", "info", 0.99, "رخصة بلدي لفرع الريان تنتهي خلال 33 يومًا."),
        ("check_dependencies", "approved", 0.97,
         "شهادة الدفاع المدني والسجل التجاري ساريان وينتهيان بعد رخصة بلدي."),
        ("request_robot_run", "info", 0.95,
         "الطلب جاهز للتقديم على بوابة بلدي: في انتظار مشغّل الروبوت."),
    ), ("submit_renewal", None, 0, 1)),
}


def _seed_case_progress(session: Session, tid: str, cases: list[Case], now: datetime) -> None:
    """Move a few demo cases past step 1 as the agent would (DEMO_PROGRESS). Commits."""
    by_branch = {c.asset.branch.code: c for c in cases if c.asset.kind == "balady"}
    emails = {email for _, (_, email, _, _) in DEMO_PROGRESS.values() if email}
    users = {u.email: u.id for u in session.query(User).filter(
        User.tenant_id == tid, User.email.in_(emails))}
    for code, (decisions, (step_key, email, since_days, due_days)) in DEMO_PROGRESS.items():
        case = by_branch.get(code)
        if case is None:
            continue
        started = now - timedelta(days=since_days, minutes=5)
        first = case.tasks[0]
        for n, (tool, decision, confidence, summary) in enumerate(decisions):
            record_agent_step(session, tid, case.id, tool=tool, summary_ar=summary,
                              decision=decision, confidence=confidence, task_id=first.id,
                              at=started + timedelta(seconds=20 * n), commit=False)
        steps = {s.key: s for s in case.template.steps}
        target = steps[step_key]
        if target.id == first.step_id:           # the case still waits on its first step
            _wait_on_first(session, first, users.get(email or ""), decisions[-1][3], now,
                           since_days, due_days)
            continue
        first.state, first.completed_at = "done", started + timedelta(minutes=2)
        problems = [d for d in decisions if d[1] == "rejected"]
        first.check_result = {"ok": not problems, "reason": (problems or decisions)[-1][3]}
        for skipped in (s for s in case.template.steps if first.step.seq < s.seq < target.seq):
            session.add(Task(tenant_id=tid, case_id=case.id, step_id=skipped.id,
                             state="skipped"))
        task = Task(tenant_id=tid, case_id=case.id, step_id=target.id,
                    state="assigned" if email else "pending",
                    assignee_id=users[email] if email else None,
                    assigned_at=now - timedelta(days=since_days) if email else None,
                    due_at=now + timedelta(days=due_days))
        session.add(task)
        session.flush()
        case.state = "waiting_human" if email else "in_progress"
        emit(session, tid, case.id, "task", {"task_id": first.id})
        emit(session, tid, case.id, "task", {"task_id": task.id})
        emit(session, tid, case.id, "case")
    session.commit()


def _wait_on_first(session: Session, first: Task, user_id: int | None, reason: str,
                   now: datetime, since_days: float, due_days: float) -> None:
    """The demo case waits on its first step: with a person, as a hand-off to them."""
    case = first.case
    if user_id is not None:
        first.state, first.assignee_id = "escalated", user_id
        first.check_result = {"ok": False, "reason": reason, "handoff": True,
                              "confidence": 0.55}
        first.assigned_at = now - timedelta(days=since_days)
        case.state = "waiting_human"
    else:                                         # the robot's step: the case is under way
        case.state = "in_progress"
    first.due_at = now + timedelta(days=due_days)
    session.flush()
    emit(session, first.tenant_id, case.id, "task", {"task_id": first.id})
    emit(session, first.tenant_id, case.id, "case")


def _seed_users(session: Session, tid: str) -> None:
    ensure_roles(session, tid)
    for email, role, scope_type, scope_code in DEMO_USERS:
        if session.query(User).filter_by(tenant_id=tid, email=email).count():
            continue
        user = create_user(session, tid, email, None, audit.CLI)
        grant_role(session, tid, user.id, role, scope_type, scope_code, audit.CLI)
