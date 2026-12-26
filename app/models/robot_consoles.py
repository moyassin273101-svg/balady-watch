"""A robot PC's console (docs/rpa/OPERATOR_CONSOLE.md, MVP): one row per device user.

The device signs in as a Keycloak user holding the `robot_console` role; its row is made on
its first call and keeps when it was last heard from. `state`: idle / busy / offline."""
from sqlalchemy import (
    CheckConstraint,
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

CONSOLE_STATES: tuple[str, ...] = ("idle", "busy", "offline")


class RobotConsole(TenantScoped, Base):
    __tablename__ = "robot_consoles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_robot_consoles_tenant_id_user_id"),
        CheckConstraint("state IN ('idle', 'busy', 'offline')", name="state"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    state = Column(String(16), nullable=False, default="idle")
    created_at = Column(DateTime, nullable=False, default=utc_now)
    last_seen_at = Column(DateTime)
