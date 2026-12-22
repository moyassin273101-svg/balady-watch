"""CLI: the renewal template version a tenant's new cases use (renewal v4 design §a).

    python cli.py renewal-version                      # every kind with versions, and the choice
    python cli.py renewal-version balady_renewal 4     # new cases on v4 (refused without Masar)

Audited as the CLI's. Open cases keep their version. Registered by cli_robot_clients.register
(cli.py is at its size limit).
"""
import typer
from rich.console import Console

from app.models import SessionLocal
from app.services import audit
from app.services import renewal_version as svc
from app.tenancy import current_tenant


def register(cli: typer.Typer, con: Console) -> None:
    @cli.command("renewal-version")
    def renewal_version(kind: str | None = typer.Argument(None),
                        version: int | None = typer.Argument(None)) -> None:
        """Show, or set, the renewal template version for new cases."""
        with SessionLocal() as s:
            tid = current_tenant()
            if kind is not None and version is not None:
                try:
                    svc.set_version(s, tid, kind, version, audit.CLI)
                except svc.VersionError as e:
                    s.rollback()
                    con.print(f"[red]✘ {e.message}[/]")
                    raise typer.Exit(code=1) from None
                con.print(f"[green]✔ الحالات الجديدة من {kind} تعمل بالإصدار {version}[/]")
            for c in svc.choices(s, tid):
                con.print(f"{c.template_kind}: {c.version} (المتاح: "
                          f"{', '.join(map(str, c.versions))}؛ الافتراضي {c.default})")
