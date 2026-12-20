"""Masar requests (renewal v4 design §d): the number the Masar robot opened for a case, and
the evictions officer's reply that the reply robot read. One request per case and one case
per number, per tenant."""
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db import Base
from app.models.cases import _in
from app.models.tenancy import TenantScoped
from app.timeutil import utc_now

MASAR_STATES: tuple[str, ...] = ("opened", "replied")


class MasarRequest(TenantScoped, Base):
    __tablename__ = "masar_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_no", name="uq_masar_requests_tenant_id_request_no"),
        UniqueConstraint("tenant_id", "case_id", name="uq_masar_requests_tenant_id_case_id"),
        CheckConstraint(_in("state", MASAR_STATES), name="state"),
    )
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)    # step 1
    request_no = Column(String(64), nullable=False)
    state = Column(String(16), nullable=False, default="opened")
    closure = Column(Boolean)                                 # NULL until the reply
    reply_text = Column(Text)
    replied_at = Column(DateTime)                             # naive UTC
    opened_at = Column(DateTime, nullable=False, default=utc_now)
    opened_run_id = Column(Integer, ForeignKey("robot_runs.id"))
    reply_run_id = Column(Integer, ForeignKey("robot_runs.id"))
    note = Column(Text)                                       # «وصلت الإفادة بعد إغلاق الحالة»
    case = relationship("Case")
