"""The management demo's data (P2.6, docs/DEMO_SCRIPT.md): `python cli.py demo-seed`.

Rebuilds the local database and loads the demo: 21 branches, the demo users (the same
emails as the development Keycloak realm), the Balady robot account, and Balady cases at
known stages, each brought there by the real engine, the real agent (scripted model) and
the mock robot (app/services/demo_driver.py):

    RYD-003  new, 90 days left: waits for the robot operator at "submit renewal" (step 1 of
             the renewal template v3; the live part of the demo)
    BRD-006  waits for the accountant's payment (step 4), email in Mailpit; in_renewal
    RYD-001  escalated: the finance approver's fees step is past 150% of its SLA
    JBL-003  closed, the license renewed with a new expiry date
    JED-014  failure: Civil Defense ends before Balady, the dependency guard handed the
             submission step to a person (the robot does not run)
    HAS-002  waits for the robot operator at "submit renewal": the run button is visible
    others   waiting at "submit renewal" (or with a person, when the guard stopped it)

The Balady situations are linked (docs/DEMO_SCRIPT.md "تغيير وضع الرخصة"): suspended to the
suspension-lift template, cancelled to the reissue template, each with an active mock robot,
through case_triggers.update (audited). Civil Defense has no situation template: a status
change there is the critical alert only.

Refused when APP_ENV=production, when the database is not local (a SQLite file, or a server
on 127.0.0.1 / localhost; checked even without APP_ENV), and when it holds data that is not
the demo's (real data is never wiped). The CLI prints the target database and needs --yes.
Running it twice gives the same demo."""
from datetime import date, datetime, timedelta

from sqlalchemy import inspect, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.migrations import reset_schema
from app.models import Branch, Case, Company, License, Region, Task, Tenant, User
from app.runtime import refuse_production
from app.services import audit, case_feed, case_triggers, engine, robot_registry
from app.services.cases import open_due_cases
from app.services.demo_driver import drive
from app.services.seed import DEMO_COMPANY, seed_base
from app.services.storage import get_storage
from app.services.users import create_admin, grant_role
from app.tenancy import DEFAULT_TENANT_ID
from app.timeutil import riyadh_today, utc_now

DEMO_ADMIN = "admin@deraah.test"
OFFICER = "officer.ryd001@deraah.test"
# (code, name, city, region, {kind: days left}): the live case, 90 days before expiry
LIVE_BRANCH = ("RYD-003", "فرع الملقا", "الرياض", "central",
               {"balady": 90, "civil_defense": 300, "commercial_register": 300})
STAGES: dict[str, str] = {
    "RYD-003": "new", "BRD-006": "awaiting_payment", "RYD-001": "escalated",
    "JBL-003": "closed", "JED-014": "handoff", "HAS-002": "awaiting_robot",
}
NAMES: dict[str, str] = {
    DEMO_ADMIN: "مدير النظام", "licensing.manager@deraah.test": "سارة القحطاني",
    "riyadh.manager@deraah.test": "فهد العتيبي", "finance@deraah.test": "نورة الشمري",
    "accountant@deraah.test": "خالد الغامدي", OFFICER: "عبدالله الدوسري",
    "procurement@deraah.test": "ريم الزهراني", "viewer@deraah.test": "ماجد الحربي",
    "robot.operator@deraah.test": "مشغّل الروبوت",
}
ESCALATED_DAYS_AGO = 4          # the fees step's SLA is 2 days: 150% is 3 days
# (situation, template, robot key, Arabic name, step = action): the Balady situations the
# demo links, each with its mock robot on balady_main, in the demo robots' one process.
SITUATION_LINKS: tuple[tuple[str, str, str, str, str], ...] = (
    ("suspended", "balady_suspension_lift", "balady_lift_suspension", "روبوت رفع الإيقاف",
     "lift_suspension"),
    ("cancelled", "balady_reissue", "balady_reissue_license", "روبوت إعادة الإصدار",
     "reissue_license"),
)
DEMO_PROCESS = "Balady_License"


DEMO_DOMAIN = "@deraah.test"
LOCAL_HOSTS = ("127.0.0.1", "localhost")


class DemoError(RuntimeError):
    """The demo seed is refused (Arabic message); nothing was deleted."""


def _is_local(url: URL) -> bool:
    """A SQLite file on this machine (not a network share), or a server on 127.0.0.1 /
    localhost with no libpq host override in the query string. The host name is all it can
    see: a tunnel on localhost to a remote server passes, which is why the CLI also prints
    the target and needs --yes."""
    if url.get_backend_name() == "sqlite":
        return not (url.database or "").startswith(("//", "\\\\"))
    overrides = {"host", "hostaddr"} & {key.lower() for key in url.query}
    return (url.host or "").lower() in LOCAL_HOSTS and not overrides


def database_target(session: Session) -> tuple[str, bool]:
    """The session's database without its password, and whether it is local (_is_local)."""
    url = session.get_bind().url
    return url.render_as_string(hide_password=True), _is_local(url)


def demo_target(session: Session) -> str:
    """The database demo-seed would wipe, without its password. DemoError unless local."""
    shown, local = database_target(session)
    if not local:
        raise DemoError(f"بيانات العرض تُحمَّل في قاعدة بيانات محلية فقط (ملف SQLite، أو خادم "
                        f"على 127.0.0.1 أو localhost)، والقاعدة الحالية {shown} — لم يُحذف شيء")
    return shown


def _foreign_data(session: Session) -> list[str]:
    """What is not the demo's: another company, a user outside the demo domain (a real
    sign-in), or another tenant."""
    tables = inspect(session.get_bind())
    found: list[str] = []
    if tables.has_table("companies"):
        found += [n for n in session.scalars(select(Company.name).distinct())
                  if n != DEMO_COMPANY]
    if tables.has_table("users"):
        found += [e for e in session.scalars(select(User.email))
                  if not (e or "").lower().endswith(DEMO_DOMAIN)]
    if tables.has_table("tenants"):
        found += [t for t in session.scalars(select(Tenant.id)) if t != DEFAULT_TENANT_ID]
    return found


def _refuse(session: Session, tid: str) -> None:
    refuse_production()
    demo_target(session)
    get_storage()           # StorageConfigError now, not after the wipe (people upload files)
    if tid != DEFAULT_TENANT_ID:
        raise DemoError(f"بيانات العرض تُحمَّل للجهة '{DEFAULT_TENANT_ID}' فقط")
    foreign = _foreign_data(session)
    if foreign:
        raise DemoError("قاعدة البيانات تحتوي بيانات غير بيانات العرض ("
                        + "، ".join(foreign[:3]) + ") — لم يُحذف شيء")


def check_seed(session: Session, tenant_id: str | None = None) -> None:
    """What demo_seed refuses, without wiping anything (the CLI checks before it stops the
    old database's workflows)."""
    _refuse(session, tenant_id or DEFAULT_TENANT_ID)


def old_workflow_ids(session: Session, tenant_id: str | None = None) -> list[str]:
    """The workflow ids stored on the cases the seed will delete ([] on an empty DB)."""
    if not inspect(session.get_bind()).has_table("cases"):
        return []
    return case_feed.stored_workflow_ids(session, tenant_id or DEFAULT_TENANT_ID)


def _people(session: Session, tid: str, t: date) -> None:
    create_admin(session, DEMO_ADMIN, tenant_id=tid)
    code, name, city, region, licenses = LIVE_BRANCH
    company = session.scalars(select(Company).where(Company.tenant_id == tid)).one()
    reg = session.scalars(select(Region).where(Region.tenant_id == tid,
                                               Region.code == region)).one()
    branch = Branch(tenant_id=tid, company_id=company.id, code=code, name=name, city=city,
                    municipality=f"أمانة {city}", region_id=reg.id)
    session.add(branch)
    session.flush()
    for kind, days in licenses.items():
        session.add(License(tenant_id=tid, branch_id=branch.id, type=kind,
                            number=f"{code}-{kind[:3].upper()}",
                            issue_date=t + timedelta(days=days - 365),
                            expiry_date=t + timedelta(days=days), status="active"))
    users = {u.email: u for u in session.scalars(select(User).where(User.tenant_id == tid))}
    grant_role(session, tid, users[OFFICER].id, "branch_officer", "branch", code, audit.CLI)
    for email, display in NAMES.items():
        if email in users:
            users[email].display_name = display
    session.commit()


def _link_situations(session: Session, tid: str, now: datetime) -> None:
    """Suspended and cancelled Balady licenses open their cases, each served by a mock
    robot (created like the adapter's demo robots when missing). Through the admin services,
    so audit_log has robot_definition.create and case_trigger.update. Commits."""
    rows = {(r.asset_kind, r.trigger): r for r in case_triggers.ensure_defaults(session, tid)}
    robots = {d.key: d for d in robot_registry.list_definitions(session, tid)}
    for trigger, template, key, name, step in SITUATION_LINKS:
        robot = robots.get(key) or robot_registry.create_definition(
            session, tid, audit.CLI, key=key, display_name_ar=name, process_name=DEMO_PROCESS,
            step_key=step, account_key="balady_main", action=step, provider="mock")
        session.commit()
        case_triggers.update(session, tid, audit.CLI, rows[("balady", trigger)].id,
                             template_key=template, robot_definition_id=robot.id,
                             enabled=True, now=now)


def _bring(session: Session, tid: str, case: Case, stage: str, now: datetime) -> None:
    def check(s: Session, task_id: int) -> None:
        from agents.renewal import run_check
        from agents.renewal.scripted import scripted_model
        run_check(s, task_id, model=scripted_model(), tenant_id=tid)

    if stage == "new":
        return
    if stage == "awaiting_payment":
        drive(session, tid, case.id, check, until=lambda t: _at(t, "pay_sadad"), at=now)
    elif stage == "awaiting_robot":
        drive(session, tid, case.id, check, until=lambda t: _at(t, "submit_renewal"), at=now)
    elif stage == "escalated":
        past = now - timedelta(days=ESCALATED_DAYS_AGO)
        drive(session, tid, case.id, check, until=lambda t: _at(t, "approve_fees"), at=past)
        engine.step_case(session, tid, case.id, now)       # the SLA stages catch up
    elif stage == "closed":
        drive(session, tid, case.id, check, at=now)
    else:                       # "handoff" and every other case: the agent only, no people
        drive(session, tid, case.id, check, people=False, at=now)


def _at(task: Task | None, key: str) -> bool:
    return task is not None and task.step.key == key


def demo_seed(session: Session, today: date | None = None, now: datetime | None = None,
              tenant_id: str | None = None) -> dict[str, int]:
    """Rebuild the database with the demo. Returns {branch code: case id} of the staged
    Balady cases. Commits."""
    tid = tenant_id or DEFAULT_TENANT_ID
    _refuse(session, tid)
    bind = session.get_bind()
    session.close()
    reset_schema(bind)
    at = now or utc_now()
    t = today or riyadh_today(at)
    seed_base(session, tid, t)
    _people(session, tid, t)
    cases = open_due_cases(session, today=t, tenant_id=tid, now=at, actor=audit.CLI)
    staged: dict[str, int] = {}
    for case in sorted(cases, key=lambda c: c.id):
        code = case.asset.branch.code
        stage = STAGES.get(code, "others") if case.asset.kind == "balady" else "others"
        _bring(session, tid, case, stage, at)
        if stage != "others":
            staged[code] = case.id
    _link_situations(session, tid, at)
    # The rebuild dropped the old audit_log with every other table: the new one starts here.
    audit.record(session, tid, audit.CLI, "demo.seed", "database",
                 after={"database": demo_target(session), "staged_cases": staged})
    session.commit()
    return staged
