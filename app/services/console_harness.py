"""The robot console's local test harness (docs/features/robot-console-test.md).

- set_console_operator: the robot PC's device user gets the `robot_console` role (the
  console's only permissions, rpa_console listen and report). Audited as the CLI.
- create_test_run: ONE ready run for a console to pick up, made by the run button's own code
  (robots.request_run as the account's robot operator). Development only: refused unless
  APP_ENV is local and the database is on this machine. It never changes the console's
  allow-list (RPA_CONSOLE_PROCESSES) or its permissions: a process that is not allowed is
  refused here as it is by the console's reserve.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ACTIVE_RUN_STATUSES,
    OPEN_TASK_STATES,
    RobotDefinition,
    RobotRun,
    Role,
    Task,
    User,
    UserRole,
)
from app.runtime import is_local
from app.services import audit, robot_console, robots
from app.services.access import Principal, load_principal
from app.services.demo import database_target
from app.services.masar_work import set_fields
from app.services.robot_definitions import case_definitions
from app.services.robot_errors import RobotError
from app.services.robot_guards import next_definition
from app.services.tenants import ensure_tenant
from app.services.users import create_user, ensure_roles, grant_role, normalize_email
from app.timeutil import utc_now

CONSOLE_ROLE = "robot_console"
ENV_AR = ("تشغيل اختبار جهاز الروبوت متاح في بيئة التطوير المحلية فقط "
          "(APP_ENV يساوي development أو local أو test)")
REMOTE_AR = ("تشغيل اختبار جهاز الروبوت يعمل على قاعدة بيانات محلية فقط (ملف SQLite، أو خادم "
             "على 127.0.0.1 أو localhost)، والقاعدة الحالية {db} — لم يتغير شيء")
NOT_LISTED_AR = ("العملية {name} ليست ضمن RPA_CONSOLE_PROCESSES، فلن يلتقطها جهاز الروبوت. "
                 "أضفها إلى قيمة المتغير في ملف .env ثم أعد تشغيل الواجهة البرمجية، مثال: "
                 "RPA_CONSOLE_PROCESSES={name}")
NO_TASK_AR = ("لا توجد خطوة روبوت مفتوحة يخدمها روبوت يدوي (attended) عمليته {name}"
              "{where}. حمّل بيانات العرض (python cli.py demo-seed --yes) أو اختر فرعًا آخر")
BUSY_AR = ("خطوة الروبوت المفتوحة لعملية {name}{where} لها تشغيل جارٍ بالفعل (رقم {run})؛ "
           "انتظر انتهاءه أو ألغِه من صفحة الحالة، أو اختر فرعًا آخر")
MOCK_AR = ("الروبوت {key} معرَّف على المزوّد التجريبي (mock)، وجهاز الروبوت يشغّل عمليات "
           "UiPath فقط. أعد الأمر مع --switch-provider لتحويله إلى uipath في القاعدة المحلية")
NO_OPERATOR_AR = ("لا يوجد مشغّل روبوت معيَّن على الحساب {account}. نفّذ أولًا: "
                  "python cli.py set-robot-operator EMAIL --account {account}")


class ConsoleHarnessError(RuntimeError):
    """The harness refused (Arabic message); nothing was changed."""


@dataclass(frozen=True)
class HarnessRun:
    run_id: int
    status: str                      # ready, or queued behind another run of the account
    process: str
    action: str
    branch: str
    switched: bool                   # the robot definition was moved to the uipath provider


def set_console_operator(session: Session, email: str,
                         tenant_id: str | None = None) -> tuple[User, bool]:
    """CLI: give `email` the robot_console role, tenant-wide (creating the user if needed).
    Returns (user, granted); granted is False when they already hold it. Audited as the
    CLI (user.create, user_role.grant). Flushes."""
    tid = str(ensure_tenant(session, tenant_id).id)
    ensure_roles(session, tid)
    email = normalize_email(email)
    user = session.scalars(select(User).where(User.tenant_id == tid,
                                              User.email == email)).first()
    if user is None:
        user = create_user(session, tid, email, None, audit.CLI)
    held = session.scalars(select(UserRole.id).join(Role, UserRole.role_id == Role.id).where(
        UserRole.tenant_id == tid, Role.tenant_id == tid, UserRole.user_id == user.id,
        Role.key == CONSOLE_ROLE, UserRole.scope_type == "global")).first()
    if held is not None:
        return user, False
    grant_role(session, tid, int(user.id), CONSOLE_ROLE, "global", None, audit.CLI)
    return user, True


def local_only(session: Session) -> str:
    """The session's database (no password) when this is a local development setup;
    ConsoleHarnessError otherwise. Called before anything is read or written."""
    if not is_local():
        raise ConsoleHarnessError(ENV_AR)
    shown, local = database_target(session)
    if not local:
        raise ConsoleHarnessError(REMOTE_AR.format(db=shown))
    return shown


def _pick(session: Session, tid: str, process: str,
          branch: str | None) -> tuple[Task, RobotDefinition]:
    """The oldest open robot step whose next run is an attended robot of `process` and
    that has no run in flight. The refusal says which of the two is missing."""
    tasks = session.scalars(select(Task).where(
        Task.tenant_id == tid, Task.state.in_(OPEN_TASK_STATES)).order_by(Task.id)).all()
    busy: object = None
    for task in tasks:
        if task.step.type != "robot":
            continue
        if branch and task.case.asset.branch.code != branch:
            continue
        try:
            definition = next_definition(session, task, case_definitions(session, task.case))
        except RobotError:
            continue                 # handed to a person, or the dependency guard refuses
        if (definition is None or definition.mode != "attended"
                or definition.uipath_process_name != process):
            continue
        active = session.scalars(select(RobotRun.id).where(
            RobotRun.tenant_id == tid, RobotRun.task_id == task.id,
            RobotRun.status.in_(ACTIVE_RUN_STATUSES))).first()
        if active is None:
            return task, definition
        busy = busy or active
    where = f" في الفرع {branch}" if branch else ""
    if busy is not None:             # a step fits but has its run: not a reason to re-seed
        raise ConsoleHarnessError(BUSY_AR.format(name=process, where=where, run=busy))
    raise ConsoleHarnessError(NO_TASK_AR.format(name=process, where=where))


def _operator(session: Session, tid: str, definition: RobotDefinition) -> Principal:
    key = str(definition.account_key)
    account = robots.accounts_by_key(session, tid).get(key)
    user = account.robot_operator if account is not None else None
    if user is None:
        raise ConsoleHarnessError(NO_OPERATOR_AR.format(account=key))
    return load_principal(session, user)


def _use_uipath(session: Session, tid: str, definition: RobotDefinition) -> None:
    before = str(definition.provider)
    set_fields(definition, provider="uipath")
    session.flush()
    audit.record(session, tid, audit.CLI, "robot_definition.update", "robot_definition",
                 definition.key, before={"provider": before}, after={"provider": "uipath"})


def create_test_run(session: Session, process: str, *, tenant_id: str | None = None,
                    branch: str | None = None, switch_provider: bool = False,
                    now: datetime | None = None) -> HarnessRun:
    """One ready run of `process` for a listening console, made as the run button makes it.
    Refused outside a local development database, for a process the console is not allowed
    to start, and when no open robot step fits. Audited (`robot_run.start` as the operator,
    `robot_run.console_test` as the CLI). Commits."""
    local_only(session)
    tid = str(ensure_tenant(session, tenant_id).id)
    name = process.strip()
    if name not in robot_console.settings().processes:
        raise ConsoleHarnessError(NOT_LISTED_AR.format(name=name))
    task, definition = _pick(session, tid, name, branch)
    operator = _operator(session, tid, definition)
    switched = str(definition.provider) != "uipath"
    if switched and not switch_provider:
        raise ConsoleHarnessError(MOCK_AR.format(key=definition.key))
    try:
        if switched:
            _use_uipath(session, tid, definition)
        run, _ = robots.request_run(session, operator, int(task.id), now or utc_now())
    except RobotError as e:
        session.rollback()
        raise ConsoleHarnessError(e.message) from e
    code = str(task.case.asset.branch.code)
    audit.record(session, tid, audit.CLI, "robot_run.console_test", "robot_run", run.id,
                 after={"process": name, "action": run.action, "case_id": run.case_id,
                        "task_id": task.id, "status": run.status, "provider_switched": switched})
    session.commit()
    return HarnessRun(int(run.id), str(run.status), name, str(run.action), code, switched)
