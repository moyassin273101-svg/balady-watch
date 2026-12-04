"""Balady Watch CLI.

  python cli.py init
  python cli.py seed                 # demo data
  python cli.py add-license FILE --branch CODE
  python cli.py status
  python cli.py check
"""
from datetime import date, timedelta

import typer
from rich.console import Console
from rich.table import Table

from app.models import Branch, Company, License, RenewalJob, SessionLocal, init_db
from app import rules

cli = typer.Typer(help="Balady Watch — مراقب التراخيص الذكي")
con = Console()
COLORS = {"critical": "red", "escalate": "magenta", "warn": "yellow", "info": "cyan"}


@cli.command()
def init():
    init_db()
    con.print("[green]✔ Database ready[/]")


@cli.command()
def seed():
    init_db()
    s = SessionLocal()
    co = Company(name="Demo Retail")
    s.add(co); s.flush()
    t = date.today()
    data = [
        ("RYD-001", "فرع العليا", "الرياض", [("balady", 5), ("civil_defense", 200)]),
        ("JED-014", "فرع التحلية", "جدة", [("balady", 45), ("civil_defense", 20)]),
        ("DMM-007", "فرع الشاطئ", "الدمام", [("balady", 85), ("commercial_register", 25)]),
        ("HAS-002", "فرع المبرز", "الأحساء", [("balady", -3), ("civil_defense", 300)]),
        ("ABH-003", "فرع المنسك", "أبها", [("balady", 400), ("civil_defense", 400)]),
    ]
    for code, name, city, lics in data:
        b = Branch(company_id=co.id, code=code, name=name, city=city)
        s.add(b); s.flush()
        for typ, days in lics:
            s.add(License(branch_id=b.id, type=typ, number=f"{code}-{typ[:3].upper()}",
                          expiry_date=t + timedelta(days=days)))
    s.commit()
    con.print("[green]✔ Seeded 5 branches[/]")


@cli.command("add-license")
def add_license(file: str, branch: str = typer.Option(..., help="Branch code")):
    from app.extractor import extract
    s = SessionLocal()
    b = s.query(Branch).filter_by(code=branch).first()
    if not b:
        raise typer.BadParameter(f"Branch {branch} not found")
    with con.status("Claude is reading the certificate..."):
        d = extract(file)
    con.print_json(data=d)
    lic = License(branch_id=b.id, type=d.get("type") or "other", number=d.get("number"),
                  issue_date=date.fromisoformat(d["issue_date"]) if d.get("issue_date") else None,
                  expiry_date=date.fromisoformat(d["expiry_date"]), source_file=file)
    s.add(lic); s.commit()
    con.print(f"[green]✔ Saved license #{lic.id} ({lic.days_left()} days left)[/]")


@cli.command()
def status():
    s = SessionLocal()
    t = Table(title="حالة التراخيص")
    for c in ["الفرع", "المدينة", "النوع", "ينتهي", "متبقي", "الحالة"]:
        t.add_column(c)
    for l in sorted(s.query(License).all(), key=lambda x: x.expiry_date):
        d = l.days_left()
        color = "red" if d < 8 else "yellow" if d <= 60 else "green"
        t.add_row(l.branch.name, l.branch.city or "", l.type, str(l.expiry_date),
                  f"[{color}]{d}[/]", l.status)
    con.print(t)


@cli.command()
def check():
    s = SessionLocal()
    alerts = rules.run(s)
    for a in alerts:
        con.print(f"[{COLORS[a.level]}]● {a.level.upper():9}[/] "
                  f"{a.license.branch.name} / {a.license.type}: {a.message}")
    jobs = s.query(RenewalJob).filter_by(status="queued").count()
    con.print(f"\n[bold]{len(alerts)} alerts • {jobs} renewal jobs queued[/]")


if __name__ == "__main__":
    cli()
