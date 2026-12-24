"""The last run of a scheduled job per tenant (the daily job: `app/services/daily_job.py`).

One row per (tenant, job), updated in place: when it last succeeded and when it last failed
(the error's class only, never its text: it can quote data)."""
from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint

from app.db import Base
from app.models.tenancy import TenantScoped


class JobRun(TenantScoped, Base):
    __tablename__ = "job_runs"
    __table_args__ = (UniqueConstraint("tenant_id", "job", name="uq_job_runs_tenant_id_job"),)
    id = Column(Integer, primary_key=True)
    job = Column(String(64), nullable=False)
    last_success_at = Column(DateTime)
    last_failure_at = Column(DateTime)
    last_error = Column(String(200))
