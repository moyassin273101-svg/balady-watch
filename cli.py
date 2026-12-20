"""Balady Watch CLI.

  python cli.py init
  python cli.py seed [--reset]       # demo data (20 branches)
  python cli.py demo-seed / demo-run # the management demo (cli_demo.py, docs/DEMO_SCRIPT.md)
  python cli.py import FILE.xlsx     # bulk import branches + licenses
  python cli.py create-admin EMAIL   # first admin (roles live in the platform DB)
  python cli.py set-robot-operator EMAIL [--account balady_main] [--no-nafath-owner]
  python cli.py worker               # case engine: Temporal workflows + the event relay
  python cli.py add-license FILE --branch CODE
  python cli.py status | check       # robot-client create/rotate/revoke/list: cli_robot_clients.py
  python cli.py export-openapi [--check]   # openapi.json (API contract for web/)
"""
import logging

import typer
from rich.console import Console
from rich.table import Table

from app.logging_setup import ContextFilter, TextFormatter, configure_logging
from app.migrations import SchemaStateError
from app.models import Branch, License, RenewalJob, SessionLocal, init_db
from app.services import audit
from app.services.checks import run_daily
from app.services.import_cli import ImportFileError, import_excel
from app.services.licenses import ExtractionError, create_from_extraction
from app.services.seed import SeedError, seed_demo
from app.services.supersede import SupersedeError
from app.services.tenants import UnknownTenantError
from app.services.users import UserAdminError, create_admin
from app.tenancy import current_tenant
from cli_demo import register as register_demo
from cli_intake import register as register_intake
from cli_robot_clients import register as register_robot_clients

cli = typer.Typer(help="Balady Watch — مراقب التراخيص الذكي")
# Full technical logs (with tracebacks) go to a file so the terminal stays readable.
LOG_FILE = "balady_watch.log"


@cli.callback()
def _setup_logging() -> None:
    # No-op when logging is already configured (e.g. under pytest).
    logging.basicConfig(filename=LOG_FILE, encoding="utf-8", level=logging.INFO)
    for handler in logging.getLogger().handlers:       # the CLI's file log: redacted too
        if isinstance(handler, logging.FileHandler):
            handler.setFormatter(TextFormatter())
            handler.addFilter(ContextFilter())


def _print_detail(detail: str) -> None:
    if detail:
        con.print("[dim]تفاصيل تقنية:[/]")
        con.print(detail, style="dim", markup=False, highlight=False, soft_wrap=True)
    con.print(f"[dim]السجل الكامل في {LOG_FILE}[/]")
con = Console()
COLORS = {"critical": "red", "escalate": "magenta", "warn": "yellow", "info": "cyan"}

register_demo(cli, con)
register_intake(cli, con)
register_robot_clients(cli, con)


def _init_db_or_exit() -> None:
    """Upgrade the schema; on a database migrations refuse, print why (Arabic) and exit."""
    try:
        init_db()
    except SchemaStateError as e:
        con.print(f"[red]✘ {e}[/]")
        raise typer.Exit(code=1) from None


@cli.command()
def init() -> None:
    _init_db_or_exit()
    con.print("[green]✔ Database ready[/]")


@cli.command()
def seed(reset: bool = typer.Option(
        False, "--reset",
        help="Drop ALL tables (every tenant) in DATABASE_URL and rebuild them first")) -> None:
    if not reset:  # --reset rebuilds the schema itself, even when migrations would refuse it
        _init_db_or_exit()
    s = SessionLocal()
    try:
        n = seed_demo(s, reset=reset)
    except SeedError as e:
        con.print(f"[yellow]{e}[/]")
        raise typer.Exit(code=1) from None
    except (UnknownTenantError, SchemaStateError) as e:
        con.print(f"[red]✘ {e}[/]")
        raise typer.Exit(code=1) from None
    con.print(f"[green]✔ تمت إضافة {n} فرع تجريبي[/]")


@cli.command("import")
def import_cmd(file: str,
               company: str = typer.Option("Demo Retail", help="Company name")) -> None:
    """Import branches and licenses from an Excel file."""
    _init_db_or_exit()
    s = SessionLocal()
    try:
        r = import_excel(s, file, company_name=company, actor=audit.CLI)
    except (ImportFileError, UnknownTenantError) as e:
        con.print(f"[red]✘ {e}[/]")
        raise typer.Exit(code=1) from None
    con.print(f"[green]✔ فروع جديدة: {r.branches_created} • تراخيص جديدة: "
              f"{r.licenses_created} • منها بدل تراخيص سابقة: {r.licenses_superseded}[/]")
    for err in r.errors:
        con.print(f"[yellow]⚠ صف {err.row}: {err.message}[/]")
    if r.errors:
        raise typer.Exit(code=2)


@cli.command("create-admin")
def create_admin_cmd(email: str,
                     name: str = typer.Option(None, "--name", help="Display name")) -> None:
    """Make EMAIL a tenant-wide admin (creates the platform user if needed).

    The person signs in with the Keycloak account that has the same verified email.
    """
    _init_db_or_exit()
    s = SessionLocal()
    try:
        user, granted = create_admin(s, email, display_name=name)
        s.commit()
    except (UnknownTenantError, UserAdminError) as e:
        s.rollback()
        con.print(f"[red]✘ {e}[/]")
        raise typer.Exit(code=1) from None
    finally:
        s.close()
    if granted:
        con.print(f"[green]✔ {email} أصبح مدير النظام[/]")
    else:
        con.print(f"[yellow]{email} مدير النظام بالفعل — لا تغيير[/]")


@cli.command("set-robot-operator")
def set_robot_operator_cmd(
        email: str,
        account: str = typer.Option("balady_main", "--account", help="Portal account key"),
        nafath_owner: bool = typer.Option(True, "--nafath-owner/--no-nafath-owner",
                                          help="Also make EMAIL the account's Nafath owner"),
) -> None:
    """Give EMAIL the robot_operator role and make them the account's robot operator
    (and Nafath owner by default). Audited as the CLI; creates the user if needed."""
    from app.services.robot_errors import RobotError
    from app.services.robot_registry import set_robot_operator
    _init_db_or_exit()
    s = SessionLocal()
    try:
        set_robot_operator(s, email, account, nafath_owner=nafath_owner)
    except (UnknownTenantError, UserAdminError, RobotError) as e:
        s.rollback()
        con.print(f"[red]✘ {e}[/]")
        raise typer.Exit(code=1) from None
    finally:
        s.close()
    owner = " وصاحب نفاذ" if nafath_owner else ""
    con.print(f"[green]✔ {email} أصبح مشغّل الروبوت{owner} لحساب {account}[/]")


@cli.command("worker")
def worker_cmd() -> None:
    """Run the case engine: one Temporal workflow per running case, its activities, and
    the relay that wakes them from case_events. Needs Temporal (infra.ps1 up)."""
    import asyncio

    from app.db import engine
    from app.runtime import SqliteRefusedError, refuse_sqlite
    from workflows.worker import TemporalUnavailable, run
    try:
        refuse_sqlite(engine.dialect.name)
    except SqliteRefusedError as e:
        con.print(f"[red]✘ {e}[/]")
        raise typer.Exit(code=1) from None
    _init_db_or_exit()
    configure_logging()             # LOG_FORMAT=json|text on stderr, request ids from the API
    con.print("[green]محرك الحالات يعمل (Ctrl+C للإيقاف)[/]")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        con.print("[yellow]توقف محرك الحالات[/]")
    except (TemporalUnavailable, OSError) as e:
        con.print(f"[red]✘ تعذّر الاتصال بـ Temporal: {e}[/]")
        raise typer.Exit(code=1) from None


@cli.command("add-license")
def add_license(file: str, branch: str = typer.Option(..., help="Branch code")) -> None:
    from app.extractor import ExtractorError, extract
    s = SessionLocal()
    b = s.query(Branch).filter_by(tenant_id=current_tenant(), code=branch).first()
    if not b:
        raise typer.BadParameter(f"Branch {branch} not found")
    with con.status("جاري قراءة الشهادة..."):
        try:
            d = extract(file)
        except ExtractorError as e:
            con.print(f"[red]✘ {e}[/]")
            _print_detail(e.detail)
            raise typer.Exit(code=1) from None
    con.print_json(data=d)
    try:
        lic = create_from_extraction(s, b, d, source_file=file, actor=audit.CLI)
    except (ExtractionError, SupersedeError) as e:
        con.print(f"[red]✘ {e}[/]")
        raise typer.Exit(code=1) from None
    con.print(f"[green]✔ Saved license #{lic.id} ({lic.days_left()} days left)[/]")


@cli.command("agent-check")
def agent_check(task_id: int) -> None:
    """Run the Renewal Agent on one task that waits for a check (calls the configured LLM)."""
    from agents.renewal import run_check
    from app.services.agent_checks import CheckError

    _init_db_or_exit()
    with SessionLocal() as s, con.status("الوكيل يتحقق من المهمة..."):
        try:
            out = run_check(s, task_id)
        except CheckError as e:
            con.print(f"[red]✘ {e.message}[/]")
            raise typer.Exit(code=1) from e
    if out is None:
        con.print("[yellow]يوجد تحقق آخر قيد التشغيل على المهمة نفسها الآن[/]")
        return
    con.print(f"[green]{out.decision}[/] ({out.confidence:.0%}) — {out.summary_ar}")


@cli.command("test-llm")
def test_llm() -> None:
    """Send a tiny request to the configured LLM provider and report the result."""
    from app.llm_probe import check_provider

    with con.status("جاري اختبار الاتصال بالمزوّد..."):
        r = check_provider()
    if r.ok:
        con.print(f"[green]✔ {r.message} — الرد خلال {r.seconds:.1f} ثانية[/]")
        return
    con.print(f"[red]✘ {r.provider} ({r.model}) لا يعمل[/]")
    con.print(f"[red]السبب: {r.message}[/]")
    _print_detail(r.detail)
    raise typer.Exit(code=1)


@cli.command("export-openapi")
def export_openapi_cmd(
    path: str = typer.Option("", help="Output file (default: openapi.json at the repo root)"),
    check_only: bool = typer.Option(False, "--check",
                                    help="Fail if the file is out of date; do not write"),
) -> None:
    """Write the API's OpenAPI schema (the contract consumed by web/)."""
    from pathlib import Path

    from api.openapi_export import DEFAULT_PATH, export_openapi, is_up_to_date

    target = Path(path) if path else DEFAULT_PATH
    if check_only:
        if not is_up_to_date(target):
            con.print(f"[red]✘ {target} is out of date — run: python cli.py export-openapi[/]")
            raise typer.Exit(code=1)
        con.print(f"[green]✔ {target} is up to date[/]")
        return
    changed = export_openapi(target)
    con.print(f"[green]✔ {target} {'updated' if changed else 'already up to date'}[/]")


@cli.command()
def status() -> None:
    s = SessionLocal()
    t = Table(title="حالة التراخيص")
    for c in ["الفرع", "المدينة", "النوع", "ينتهي", "متبقي", "الحالة"]:
        t.add_column(c)
    lics = s.query(License).filter(License.tenant_id == current_tenant(),
                                   License.superseded_at.is_(None)).all()
    for l in sorted(lics, key=lambda x: x.expiry_date):
        d = l.days_left()
        color = "red" if d < 8 else "yellow" if d <= 60 else "green"
        t.add_row(l.branch.name, l.branch.city or "", l.type, str(l.expiry_date),
                  f"[{color}]{d}[/]", l.status)
    con.print(t)


@cli.command()
def check() -> None:
    s = SessionLocal()
    alerts, opened = run_daily(s, actor=audit.CLI)
    for a in alerts:
        con.print(f"[{COLORS[a.level]}]● {a.level.upper():9}[/] "
                  f"{a.license.branch.name} / {a.license.type}: {a.message}")
    jobs = s.query(RenewalJob).filter_by(tenant_id=current_tenant(), status="queued").count()
    con.print(f"\n[bold]{len(alerts)} alerts • {jobs} renewal jobs queued • "
              f"{len(opened)} renewal cases opened[/]")


if __name__ == "__main__":
    cli()
