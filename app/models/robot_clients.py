"""Robot clients: the machine callers of the batch robot routes (renewal v4 design §g).

A daily batch robot (Masar) is not a user and has no Keycloak session: it calls
`/api/v1/rpa/batch/{action}/...` with a long-lived token of its own. Only the token's
SHA-256 is stored; the token is shown once, when it is made or rotated. One row reaches one
tenant and a closed list of actions (BATCH_ACTIONS), and expires within a year.
"""
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from app.db import Base
from app.models.tenancy import TenantScoped
from app.timeutil import utc_now

# The batch actions a robot client may be given (the design's pull contract, §c).
BATCH_ACTIONS: tuple[str, ...] = ("masar_open_request", "masar_read_reply", "balady_violations")


class RobotClient(TenantScoped, Base):
    __tablename__ = "robot_clients"
    __table_args__ = (
        UniqueConstraint("tenant_id", "key", name="uq_robot_clients_tenant_id_key"),
    )
    id = Column(Integer, primary_key=True)
    key = Column(String(64), nullable=False)               # "masar_daily"
    display_name_ar = Column(String(200), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True)   # SHA-256 hex
    actions = Column(JSON, nullable=False)                 # list[str] from BATCH_ACTIONS
    is_active = Column(Boolean, nullable=False, default=True)
    expires_at = Column(DateTime, nullable=False)          # at most a year after issue
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, nullable=False, default=utc_now)
    rotated_at = Column(DateTime)
    revoked_at = Column(DateTime)
    last_used_at = Column(DateTime)
