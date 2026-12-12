"""The demo's CLI commands (P2.6, docs/DEMO_SCRIPT.md), registered on cli.py's app:

  python cli.py demo-users --yes              # the demo's people in the local Keycloak
  python cli.py demo-seed --yes               # rebuild the local DB with the demo
  python cli.py demo-run [--branch RYD-003]   # play the people's parts beside the worker

Thin layers over app/services/demo.py and app/services/demo_driver.py. Both refuse
APP_ENV=production (app.runtime.refuse_production)."""
import typer
from rich.console import Console

from app.migrations import SchemaStateError
from app.models import SessionLocal
from app.runtime import ProductionRefusedError, refuse_production
from app.services.demo import DemoError, check_seed, demo_seed, demo_target, old_workflow_ids
from app.services.demo_driver import case_of_branch, run_live
from app.services.demo_keycloak import (
    DemoUsersError,
    demo_people,
    ensure_demo_users,
    record_demo_users,
)
from app.services.storage import StorageConfigError
from app.tenancy import current_tenant
from workflows.cleanup import stop_case_workflows

OUTCOMES = {"closed": "[green]✔ أُغلقت الحالة[/]",
            "handoff": "[yellow]الحالة بانتظار قرار شخص (تحويل من الوكيل)[/]",
            "timeout": "[yellow]انتهت المهلة قبل إغلاق الحالة — تأكد أن محرك الحالات يعمل[/]"}
REFUSED = (DemoError, ProductionRefusedError, SchemaStateError, StorageConfigError)


def _register_users(cli: typer.Typer, con: Console) -> None:
    def fail(error: Exception) -> typer.Exit:
        con.print(f"[red]✘ {error}[/]")
        return typer.Exit(code=1)

    @cli.command("demo-users")
    def demo_users_cmd(yes: bool = typer.Option(
            False, "--yes", help="Confirm: the demo users' passwords become KC_DEMO_PASSWORD")
                       ) -> None:
        """Make every @deraah.test user of the realm import exist in the local Keycloak and
        sign in with KC_DEMO_PASSWORD (never printed)."""
        con.print("مستخدمو العرض: " + "، ".join(p["username"] for p in demo_people()))
        if not yes:
            con.print("[yellow]لم يتغير شيء — أعد التشغيل مع --yes للتأكيد[/]")
            raise typer.Exit(code=1)
        try:
            result = ensure_demo_users()
        except (DemoUsersError, ProductionRefusedError) as e:
            raise fail(e) from None
        with SessionLocal() as s:
            record_demo_users(s, result)
        con.print(f"[green]✔ مستخدمو العرض جاهزون[/] (أُنشئ {len(result.created)}، "
                  f"وحُدّث {len(result.updated)}؛ كلمة المرور من KC_DEMO_PASSWORD)")


def register(cli: typer.Typer, con: Console) -> None:
    _register_users(cli, con)

    def fail(error: Exception) -> typer.Exit:
        con.print(f"[red]✘ {error}[/]")
        return typer.Exit(code=1)

    @cli.command("demo-seed")
    def demo_seed_cmd(yes: bool = typer.Option(
            False, "--yes", help="Confirm: every table of the printed database is dropped")
                      ) -> None:
        """Rebuild the local database with the demo data (drops every table first)."""
        with SessionLocal() as s:
            try:
                refuse_production()
                con.print(f"قاعدة البيانات التي ستُحذف بياناتها: {demo_target(s)}")
                if not yes:
                    con.print("[yellow]لم يُحذف شيء — أعد التشغيل مع --yes للتأكيد[/]")
                    raise typer.Exit(code=1)
                check_seed(s)
                _stop_old_workflows(old_workflow_ids(s))
                staged = demo_seed(s)
            except REFUSED as e:
                raise fail(e) from None
        con.print("[green]✔ بيانات العرض جاهزة[/]")
        for code, case_id in staged.items():
            con.print(f"  {code}: الحالة {case_id}")

    def _stop_old_workflows(ids: list[str]) -> None:
        """The old cases' workflows stop before their ids meet new cases (Temporal)."""
        stopped = stop_case_workflows(ids)
        if stopped is None:
            con.print("[yellow]تعذّر الاتصال بـ Temporal لإيقاف مسارات الحالات القديمة — "
                      "لن تؤثر في الحالات الجديدة، فلكل قاعدة معرّفات مسارات خاصة بها[/]")
        elif stopped:
            con.print(f"أُوقف {stopped} من مسارات الحالات القديمة في Temporal")

    @cli.command("demo-run")
    def demo_run_cmd(branch: str = typer.Option("RYD-003", help="Branch code of the case"),
                     timeout: int = typer.Option(900, help="Seconds before giving up")) -> None:
        """Play the officer, finance approver, accountant and robot operator on the case
        while the worker runs the engine and the agent (python cli.py worker)."""
        try:
            refuse_production()
        except ProductionRefusedError as e:
            raise fail(e) from None
        tid = current_tenant()
        with SessionLocal() as s:
            case_id = case_of_branch(s, tid, branch)
        if case_id is None:
            con.print(f"[red]✘ لا توجد حالة بلدي للفرع {branch} — شغّل demo-seed أولًا[/]")
            raise typer.Exit(code=1)
        con.print(f"الحالة {case_id} ({branch}): تنفيذ خطوات الأشخاص...")
        try:
            outcome = run_live(SessionLocal, tid, case_id, timeout=timeout,
                               report=lambda text: con.print(f"  • {text}"))
        except StorageConfigError as e:
            raise fail(e) from None
        con.print(OUTCOMES[outcome])
