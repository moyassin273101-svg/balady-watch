"""CLI commands of the license intake that the host's scheduler runs."""
import typer
from rich.console import Console

from app.models import SessionLocal
from app.services import audit
from app.services.intake_cleanup import cleanup


def register(cli: typer.Typer, con: Console) -> None:
    @cli.command("intake-cleanup")
    def intake_cleanup(days: int | None = typer.Option(
            None, min=1, max=365, help="Days after expiry (default: INTAKE_CLEANUP_DAYS, 7)"),
    ) -> None:
        """Delete the files of unconfirmed uploads and the cells of uncommitted imports that
        expired more than N days ago. Run it daily. Confirmed files are never touched."""
        with SessionLocal() as s:
            done = cleanup(s, days=days, actor=audit.CLI)
        con.print(f"[green]✔ ملفات مسودات محذوفة: {done['draft_files_deleted']} • معاينات "
                  f"استيراد مفرَّغة: {done['imports_purged']}[/]")
        if done["draft_files_failed"]:
            con.print(f"[red]✘ ملفات تعذّر حذفها: {done['draft_files_failed']}[/]")
            raise typer.Exit(code=1)
