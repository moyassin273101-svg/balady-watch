"""Daily cleanup of license-intake leftovers (`python cli.py intake-cleanup`).

An uploaded certificate that nobody confirmed and an Excel preview that nobody committed
are working data. Once they expired more than INTAKE_CLEANUP_DAYS ago (default 7):
- a draft's file is deleted from storage and the row is marked (`file_deleted_at`);
- an import's parsed cells are emptied and the row is marked (`purged_at`).
The rows stay (who uploaded what, and when). A confirmed draft's file is the license's
certificate and is never touched: confirmed rows are not selected, and a key that a
document row points at is skipped whatever the draft says. A file the store refuses to
delete stays unmarked and is tried again on the next run.

It runs every day from the worker's daily job (`app/services/daily_job.py`, a Temporal
schedule) and stays a CLI command for a manual run. The old reason for a CLI only (the cleanup
must not depend on the worker) is answered in docs/DECISIONS.md (2026-12-24): a missed run is
caught up by the schedule and an alert is raised when the last success is older than 26 hours. Audited: one `license_intake.cleanup` row per tenant and run, counts only.
"""
import logging
import os
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, LicenseDraft, LicenseImport, Tenant
from app.services import audit
from app.services.storage import get_storage
from app.timeutil import utc_now

DEFAULT_DAYS = 7
log = logging.getLogger(__name__)


def cleanup_days() -> int:
    """INTAKE_CLEANUP_DAYS: whole days after expiry (1 to 365); anything else is the default.
    Never 0: a draft that expired a moment ago may still be in a confirm that started in time."""
    raw = os.getenv("INTAKE_CLEANUP_DAYS", "").strip()
    return int(raw) if raw.isdigit() and 1 <= int(raw) <= 365 else DEFAULT_DAYS


def _drafts(session: Session, tid: str, before: datetime, at: datetime) -> dict[str, int]:
    done = {"draft_files_deleted": 0, "draft_files_kept": 0, "draft_files_failed": 0}
    storage = get_storage()
    for draft in session.scalars(select(LicenseDraft).where(
            LicenseDraft.tenant_id == tid, LicenseDraft.confirmed_at.is_(None),
            LicenseDraft.file_deleted_at.is_(None), LicenseDraft.expires_at <= before)
            .with_for_update(skip_locked=True)):    # a draft being confirmed now is skipped
        in_use = session.scalars(select(Document.id).where(
            Document.tenant_id == tid, Document.s3_key == draft.s3_key)).first()
        if in_use is not None:
            done["draft_files_kept"] += 1
            continue
        try:
            storage.delete(draft.s3_key)
        except Exception:
            log.warning("intake cleanup: the store refused to delete a draft file",
                        extra={"draft_id": draft.id})
            done["draft_files_failed"] += 1
            continue
        draft.file_deleted_at = at
        done["draft_files_deleted"] += 1
    return done


def _imports(session: Session, tid: str, before: datetime, at: datetime) -> int:
    purged = 0
    for batch in session.scalars(select(LicenseImport).where(
            LicenseImport.tenant_id == tid, LicenseImport.committed_at.is_(None),
            LicenseImport.purged_at.is_(None), LicenseImport.expires_at <= before)):
        batch.rows, batch.plan, batch.purged_at = [], [], at
        purged += 1
    return purged


def cleanup(session: Session, now: datetime | None = None, days: int | None = None,
            actor: audit.Actor = audit.SYSTEM) -> dict[str, Any]:
    """One run over every tenant. Commits per tenant. Returns the total counts."""
    at = now or utc_now()
    keep = cleanup_days() if days is None else max(1, days)
    total: dict[str, Any] = {"days": keep, "draft_files_deleted": 0, "draft_files_kept": 0,
                             "draft_files_failed": 0, "imports_purged": 0}
    for tid in session.scalars(select(Tenant.id).order_by(Tenant.id)).all():
        for key, value in cleanup_tenant(session, tid, at, keep, actor).items():
            total[key] += value
    return total


def cleanup_tenant(session: Session, tid: str, at: datetime, keep: int,
                   actor: audit.Actor = audit.SYSTEM) -> dict[str, int]:
    """One tenant's cleanup (the daily job runs it per tenant). Commits."""
    before = at - timedelta(days=keep)
    counts = {**_drafts(session, tid, before, at),
              "imports_purged": _imports(session, tid, before, at)}
    audit.record(session, tid, actor, "license_intake.cleanup", "license_intake",
                 after={"days": keep, **counts},
                 outcome="failed" if counts["draft_files_failed"] else "success")
    session.commit()
    return counts
