"""a case about a municipal violation; the CR number on the violation, not the company

Revision ID: 0033_violation_cases
Revises: 0032_violation_details
Create Date: 2026-12-31

- `cases.violation_id`: the violation a pay-fine or objection case is about. `asset_id` stays
  NOT NULL: such a case opens on the violation's license, which gives it its branch.
- Two situations, `unpaid_fine` and `objection`, join the checks on `cases.trigger` and
  `case_triggers.trigger`. A case has a violation exactly when its situation is one of them.
- One running case per license and situation (now license situations only), and one per
  violation and situation.
- `violations.cr_number` replaces `companies.cr_number`: a company has several registers. A
  number already stored on a company goes to the violation it was read from (named by the
  `company.cr_number` audit row, which stays).

Downgrade refuses while a case about a violation, a link an admin changed, or a violation
with a CR number exists. The untouched default links are deleted (created again on use).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033_violation_cases"
down_revision: str | None = "0032_violation_details"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copies (a migration never imports the models' lists).
LICENSE_TRIGGERS = ("expiring", "suspended", "cancelled")
VIOLATION_TRIGGERS = ("unpaid_fine", "objection")
ACTIVE = ("open", "in_progress", "waiting_human", "escalated")
FK = "fk_cases_violation_id_violations"


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _index(name: str, column: str, where: str) -> None:
    op.create_index(name, "cases", ["tenant_id", column, "trigger"], unique=True,
                    sqlite_where=sa.text(where), postgresql_where=sa.text(where))


def _trigger_check(table: str, values: tuple[str, ...]) -> None:
    with op.batch_alter_table(table) as batch:
        batch.drop_constraint(op.f(f"ck_{table}_trigger"), type_="check")
        batch.create_check_constraint(op.f(f"ck_{table}_trigger"), _in("trigger", values))


def _move_cr_numbers() -> None:
    """companies.cr_number → the violation it was read from (its audit row names it)."""
    bind = op.get_bind()
    companies = sa.table("companies", sa.column("id"), sa.column("tenant_id"),
                         sa.column("cr_number"))
    log = sa.table("audit_log", sa.column("tenant_id"), sa.column("action"),
                   sa.column("entity_id"), sa.column("after", sa.JSON()))
    violations = sa.table("violations", sa.column("id"), sa.column("tenant_id"),
                          sa.column("cr_number"))
    stored = {(c.tenant_id, str(c.id)): c.cr_number for c in bind.execute(
        sa.select(companies).where(companies.c.cr_number.is_not(None)))}
    if not stored:
        return
    for row in bind.execute(sa.select(log).where(log.c.action == "company.cr_number")).all():
        number = stored.get((row.tenant_id, str(row.entity_id)))
        source = (row.after or {}).get("violation_id")
        if number is not None and source is not None:
            bind.execute(sa.update(violations).where(
                violations.c.id == source, violations.c.tenant_id == row.tenant_id)
                .values(cr_number=number))


def upgrade() -> None:
    op.drop_index("uq_cases_active_asset_trigger", table_name="cases")
    with op.batch_alter_table("cases") as batch:
        batch.add_column(sa.Column("violation_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(op.f(FK), "violations", ["violation_id"], ["id"])
        batch.create_check_constraint(
            op.f("ck_cases_violation"),
            f"(violation_id IS NOT NULL) = ({_in('trigger', VIOLATION_TRIGGERS)})")
    _trigger_check("cases", LICENSE_TRIGGERS + VIOLATION_TRIGGERS)
    _trigger_check("case_triggers", LICENSE_TRIGGERS + VIOLATION_TRIGGERS)
    op.create_index(op.f("ix_cases_violation_id"), "cases", ["violation_id"])
    _index("uq_cases_active_asset_trigger", "asset_id",
           f"violation_id IS NULL AND {_in('state', ACTIVE)}")
    _index("uq_cases_active_violation_trigger", "violation_id",
           f"violation_id IS NOT NULL AND {_in('state', ACTIVE)}")
    with op.batch_alter_table("violations") as batch:
        batch.add_column(sa.Column("cr_number", sa.String(10), nullable=True))
    _move_cr_numbers()
    with op.batch_alter_table("companies") as batch:
        batch.drop_column("cr_number")


def _count(table: sa.TableClause, condition: sa.ColumnElement[bool]) -> int:
    return op.get_bind().execute(
        sa.select(sa.func.count()).select_from(table).where(condition)).scalar() or 0


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # Nothing may be written between the counts and the dropped columns.
        op.execute("LOCK TABLE violations, cases, case_triggers IN ACCESS EXCLUSIVE MODE")
    cases = sa.table("cases", sa.column("violation_id"))
    links = sa.table("case_triggers", sa.column("trigger"), sa.column("updated_by"))
    violations = sa.table("violations", sa.column("cr_number"))
    ours = links.c.trigger.in_(VIOLATION_TRIGGERS)
    about = _count(cases, cases.c.violation_id.is_not(None))
    changed = _count(links, sa.and_(ours, links.c.updated_by.is_not(None)))
    registered = _count(violations, violations.c.cr_number.is_not(None))
    if about or changed or registered:
        raise RuntimeError(
            f"cannot downgrade: {about} case(s) about a violation, {changed} case trigger(s) "
            f"of a violation changed by an admin and {registered} violation(s) with a CR "
            "number exist; remove or clear them first. Nothing was changed.")
    op.execute(sa.delete(links).where(ours))
    with op.batch_alter_table("companies") as batch:
        batch.add_column(sa.Column("cr_number", sa.String(10), nullable=True))
    with op.batch_alter_table("violations") as batch:
        batch.drop_column("cr_number")
    op.drop_index("uq_cases_active_violation_trigger", table_name="cases")
    op.drop_index("uq_cases_active_asset_trigger", table_name="cases")
    op.drop_index(op.f("ix_cases_violation_id"), table_name="cases")
    _trigger_check("case_triggers", LICENSE_TRIGGERS)
    _trigger_check("cases", LICENSE_TRIGGERS)
    with op.batch_alter_table("cases") as batch:
        batch.drop_constraint(op.f("ck_cases_violation"), type_="check")
        batch.drop_constraint(op.f(FK), type_="foreignkey")
        batch.drop_column("violation_id")
    _index("uq_cases_active_asset_trigger", "asset_id", _in("state", ACTIVE))
