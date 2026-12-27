"""CLI commands for robot clients, the tokens of the daily batch robots (renewal v4 §g).

The token is printed once, by create and rotate: copy it into the Orchestrator credential
asset. Only its SHA-256 is stored. Every change is audited as the CLI's.
"""
import typer
from rich.console import Console

from app.models import BATCH_ACTIONS, SessionLocal
from app.services import audit
from app.services import robot_clients as svc
from app.tenancy import current_tenant
from cli_console import register as register_console
from cli_renewal import register as register_renewal

ACTIONS_HELP = "Batch action, repeat for several: " + ", ".join(BATCH_ACTIONS)


def _show_token(con: Console, issued: svc.Issued) -> None:
    con.print(f"[green]✔ الروبوت {issued.client.key} صالح حتى "
              f"{issued.client.expires_at:%Y-%m-%d}[/]")
    con.print("[yellow]الرمز يظهر هذه المرة فقط؛ احفظه في أصل الاعتماد في Orchestrator:[/]")
    con.print(issued.token, markup=False, highlight=False, soft_wrap=True)


def _fail(con: Console, e: svc.RobotClientError) -> None:
    con.print(f"[red]✘ {e.message}[/]")
    raise typer.Exit(code=1)


def register(cli: typer.Typer, con: Console) -> None:
    register_renewal(cli, con)          # renewal-version (cli.py is at its size limit)
    register_console(cli, con)          # set-console-operator, console-test-run

    @cli.command("robot-client-create")
    def create(key: str, name: str = typer.Option(..., help="Arabic display name"),
               action: list[str] = typer.Option(..., help=ACTIONS_HELP),
               days: int = typer.Option(svc.MAX_DAYS, min=1, max=svc.MAX_DAYS)) -> None:
        """Make a batch robot's token (shown once)."""
        with SessionLocal() as s:
            try:
                issued = svc.create(s, current_tenant(), audit.CLI, key=key,
                                    display_name_ar=name, actions=action, days=days)
            except svc.RobotClientError as e:
                s.rollback()
                _fail(con, e)
            s.commit()
            _show_token(con, issued)

    @cli.command("robot-client-rotate")
    def rotate(key: str, days: int = typer.Option(svc.MAX_DAYS, min=1, max=svc.MAX_DAYS)
               ) -> None:
        """A new token for the robot; the old one stops working at once."""
        with SessionLocal() as s:
            try:
                issued = svc.rotate(s, current_tenant(), audit.CLI, key, days)
            except svc.RobotClientError as e:
                s.rollback()
                _fail(con, e)
            s.commit()
            _show_token(con, issued)

    @cli.command("robot-client-revoke")
    def revoke(key: str) -> None:
        """Stop the robot's token for good."""
        with SessionLocal() as s:
            try:
                svc.revoke(s, current_tenant(), audit.CLI, key)
            except svc.RobotClientError as e:
                s.rollback()
                _fail(con, e)
            s.commit()
        con.print(f"[green]✔ أُلغي رمز الروبوت {key}[/]")

    @cli.command("robot-client-list")
    def list_() -> None:
        """The tenant's robot clients (never their tokens)."""
        with SessionLocal() as s:
            for c in svc.list_clients(s, current_tenant()):
                state = "نشط" if c.is_active else "ملغى"
                con.print(f"{c.key} • {state} • حتى {c.expires_at:%Y-%m-%d} • "
                          f"{', '.join(c.actions)}", markup=False)
