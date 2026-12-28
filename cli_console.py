"""CLI commands for the robot PC's console (docs/features/robot-console-test.md):

  python cli.py set-console-operator EMAIL [--tenant deraah]
  python cli.py console-test-run --process Balady_License [--branch HAS-002] [--switch-provider]

Thin layers over app/services/console_harness.py. console-test-run is a development
harness: it refuses anything but a local development database.
"""
import typer
from rich.console import Console

from app.migrations import SchemaStateError
from app.models import SessionLocal, init_db
from app.services.console_harness import (
    ConsoleHarnessError,
    create_test_run,
    local_only,
    set_console_operator,
)
from app.services.tenants import UnknownTenantError
from app.services.users import UserAdminError

TENANT_HELP = "Tenant id (default: DEFAULT_TENANT)"


def register(cli: typer.Typer, con: Console) -> None:
    def fail(error: Exception) -> typer.Exit:
        con.print(f"[red]✘ {error}[/]", soft_wrap=True)
        return typer.Exit(code=1)

    @cli.command("set-console-operator")
    def set_console_operator_cmd(
            email: str, tenant: str = typer.Option(None, "--tenant", help=TENANT_HELP)) -> None:
        """Give EMAIL the robot_console role: the robot PC's device user, which may only
        listen for ready runs, reserve one and report its heartbeat. Audited as the CLI;
        creates the user if needed."""
        with SessionLocal() as s:
            try:
                init_db(s.get_bind())
                _, granted = set_console_operator(s, email, tenant)
                s.commit()
            except (UnknownTenantError, UserAdminError, SchemaStateError) as e:
                s.rollback()
                raise fail(e) from None
        if granted:
            con.print(f"[green]✔ {email} أصبح مستخدم جهاز الروبوت (robot_console)[/]")
        else:
            con.print(f"[yellow]{email} مستخدم جهاز الروبوت بالفعل — لا تغيير[/]")

    @cli.command("console-test-run")
    def console_test_run_cmd(
            process: str = typer.Option(..., "--process", help="UiPath process name"),
            tenant: str = typer.Option(None, "--tenant", help=TENANT_HELP),
            branch: str = typer.Option(None, "--branch", help="Only a case of this branch code"),
            switch_provider: bool = typer.Option(
                False, "--switch-provider",
                help="Move the step's robot definition from mock to uipath (audited)"),
    ) -> None:
        """Development only: make ONE ready robot run of PROCESS, as the run button does,
        for a listening console to pick up. Refused unless the database is local."""
        with SessionLocal() as s:
            try:
                local_only(s)               # before the schema upgrade: never a remote one
                init_db(s.get_bind())
                made = create_test_run(s, process, tenant_id=tenant, branch=branch,
                                       switch_provider=switch_provider)
            except (ConsoleHarnessError, UnknownTenantError, SchemaStateError) as e:
                s.rollback()
                raise fail(e) from None
        if made.switched:
            con.print("[yellow]حُوِّل روبوت هذه الخطوة إلى المزوّد uipath في القاعدة المحلية[/]")
        if made.status == "ready":
            con.print(f"[green]✔ التشغيل رقم {made.run_id} جاهز لجهاز الروبوت[/] "
                      f"(الفرع {made.branch}، الإجراء {made.action})")
        else:
            con.print(f"[yellow]التشغيل رقم {made.run_id} في الانتظار: حساب البوابة مشغول "
                      f"بتشغيل آخر، وسيصبح جاهزًا عند انتهائه[/]")
        con.print(f"العملية في .env: RPA_CONSOLE_PROCESSES={made.process}", markup=False,
                  highlight=False)
