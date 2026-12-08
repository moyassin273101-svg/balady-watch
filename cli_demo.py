"""The demo's CLI commands (P2.6, docs/DEMO_SCRIPT.md), registered on cli.py's app:

  python cli.py demo-seed                     # rebuild the local DB with the demo
  python cli.py demo-run [--branch RYD-003]   # play the people's parts beside the worker

Thin layers over app/services/demo.py and app/services/demo_driver.py. Both refuse
APP_ENV=production."""
import typer
from rich.console import Console

from app.migrations import SchemaStateError
from app.models import SessionLocal
from app.runtime import is_production
from app.services.demo import DemoError, demo_seed
from app.services.demo_driver import case_of_branch, run_live
from app.tenancy import current_tenant

PRODUCTION_AR = "أوامر العرض غير متاحة في بيئة الإنتاج (APP_ENV=production)"
OUTCOMES = {"closed": "[green]✔ أُغلقت الحالة[/]",
            "handoff": "[yellow]الحالة بانتظار قرار شخص (تحويل من الـ Agent)[/]",
            "timeout": "[yellow]انتهت المهلة قبل إغلاق الحالة — تأكد أن محرك الحالات يعمل[/]"}


def register(cli: typer.Typer, con: Console) -> None:
    def refuse_production() -> None:
        if is_production():
            con.print(f"[red]✘ {PRODUCTION_AR}[/]")
            raise typer.Exit(code=1)

    @cli.command("demo-seed")
    def demo_seed_cmd() -> None:
        """Rebuild the local database with the demo data (drops every table first)."""
        refuse_production()
        with SessionLocal() as s:
            try:
                staged = demo_seed(s)
            except (DemoError, SchemaStateError) as e:
                con.print(f"[red]✘ {e}[/]")
                raise typer.Exit(code=1) from None
        con.print("[green]✔ بيانات العرض جاهزة[/]")
        for code, case_id in staged.items():
            con.print(f"  {code}: الحالة {case_id}")

    @cli.command("demo-run")
    def demo_run_cmd(branch: str = typer.Option("RYD-003", help="Branch code of the case"),
                     timeout: int = typer.Option(900, help="Seconds before giving up")) -> None:
        """Play the officer, finance approver, accountant and robot operator on the case
        while the worker runs the engine and the agent (python cli.py worker)."""
        refuse_production()
        tid = current_tenant()
        with SessionLocal() as s:
            case_id = case_of_branch(s, tid, branch)
        if case_id is None:
            con.print(f"[red]✘ لا توجد حالة بلدي للفرع {branch} — شغّل demo-seed أولًا[/]")
            raise typer.Exit(code=1)
        con.print(f"الحالة {case_id} ({branch}): تنفيذ خطوات الأشخاص...")
        outcome = run_live(SessionLocal, tid, case_id, timeout=timeout,
                           report=lambda text: con.print(f"  • {text}"))
        con.print(OUTCOMES[outcome])
