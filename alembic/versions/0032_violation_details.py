"""violations: invoice number, establishment, license type, notes, raw status; a company's CR

Revision ID: 0032_violation_details
Revises: 0031_renewal_stages
Create Date: 2026-12-31

- `violations.invoice_no`, `establishment_name`, `license_type`, `notes`, `raw_status`: the
  rest of what the snapshot robot reads for a violation (SNAPSHOT_CONTRACT.md §3).
- `companies.cr_number`: the Commercial Register number. One CR covers several branches, so
  it belongs to the company and is never a key of a branch or of a violation.

Downgrade refuses while one of these columns holds a value (it never deletes silently): it
stops with the counts.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032_violation_details"
down_revision: str | None = "0031_renewal_stages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VIOLATION_COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("invoice_no", sa.String(64)), ("establishment_name", sa.String(200)),
    ("license_type", sa.String(100)), ("notes", sa.Text()), ("raw_status", sa.String(100)))


def upgrade() -> None:
    with op.batch_alter_table("violations") as batch:
        for name, kind in VIOLATION_COLUMNS:
            batch.add_column(sa.Column(name, kind, nullable=True))
    with op.batch_alter_table("companies") as batch:
        batch.add_column(sa.Column("cr_number", sa.String(10), nullable=True))


def _count(table: sa.TableClause, condition: sa.ColumnElement[bool]) -> int:
    return op.get_bind().execute(
        sa.select(sa.func.count()).select_from(table).where(condition)).scalar() or 0


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # No snapshot may write a value between the counts and the dropped columns. The
        # order is the writer's (a violation, then its company), so the two never deadlock.
        op.execute("LOCK TABLE violations, companies IN ACCESS EXCLUSIVE MODE")
    names = [name for name, _ in VIOLATION_COLUMNS]
    violations = sa.table("violations", *(sa.column(n) for n in names))
    companies = sa.table("companies", sa.column("cr_number"))
    detailed = _count(violations, sa.or_(*(violations.c[n].is_not(None) for n in names)))
    registered = _count(companies, companies.c.cr_number.is_not(None))
    if detailed or registered:
        raise RuntimeError(
            f"cannot downgrade: {detailed} violation(s) hold a value in "
            f"{', '.join(names)} and {registered} company row(s) hold a CR number "
            "(SELECT id FROM companies WHERE cr_number IS NOT NULL); clear them first. "
            "Nothing was changed.")
    with op.batch_alter_table("companies") as batch:
        batch.drop_column("cr_number")
    with op.batch_alter_table("violations") as batch:
        for name in reversed(names):
            batch.drop_column(name)
