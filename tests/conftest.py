"""Shared fixtures: isolated in-memory SQLite per test, fixed 'today', a clean environment.

The machine's .env is never read (BALADY_DOTENV=0, set before `app` is imported), and every
variable documented in .env.example is removed for each test (clean_env), so a test passes
or fails the same here and in CI. Integration tests keep what CI passes them on purpose
(KEPT)."""
import os

os.environ["BALADY_DOTENV"] = "0"       # before any `app` import: never load the real .env
import uuid
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, Branch, Company, License, Tenant, UserRole
from app.tenancy import DEFAULT_TENANT_ID

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

    from app.services.storage import MemoryStorage

TODAY = date(2026, 1, 1)


@pytest.fixture
def engine():
    # One shared connection (StaticPool), so no fix_sqlite_transactions here: sessions on a
    # single connection cannot each BEGIN. Savepoint safety is tested on a file DB.
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False},
                        poolclass=StaticPool)
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        s.add(Tenant(id=DEFAULT_TENANT_ID, name="Deraah"))
        s.commit()
    yield eng
    eng.dispose()


@pytest.fixture
def pg_engine() -> Iterator[Engine]:
    """A throwaway Postgres database (integration): DATABASE_URL must point at a server whose
    user may CREATE DATABASE. Skips when DATABASE_URL is not Postgres."""
    url = os.getenv("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL is not a Postgres URL")
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    name = f"migtest_{uuid.uuid4().hex[:10]}"
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    eng = create_engine(make_url(url).set(database=name))
    try:
        yield eng
    finally:
        eng.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def session_factory(engine) -> sessionmaker:
    return sessionmaker(bind=engine)


@pytest.fixture
def session(session_factory) -> Iterator[Session]:
    s = session_factory()
    yield s
    s.close()


@pytest.fixture
def branch(session: Session) -> Branch:
    co = Company(tenant_id=DEFAULT_TENANT_ID, name="Test Retail")
    session.add(co)
    session.flush()
    b = Branch(tenant_id=DEFAULT_TENANT_ID, company_id=co.id, code="RYD-001",
               name="فرع العليا", city="الرياض")
    session.add(b)
    session.commit()
    return b


@pytest.fixture
def add_license(session: Session, branch: Branch) -> Callable[..., License]:
    """Create a license on `branch` expiring `days` after TODAY."""
    def _add(type_: str, days: int, status: str = "active") -> License:
        lic = License(tenant_id=DEFAULT_TENANT_ID, branch_id=branch.id, type=type_,
                      number=f"N-{type_}-{days}",
                      expiry_date=TODAY + timedelta(days=days), status=status)
        session.add(lic)
        session.commit()
        session.refresh(branch)
        return lic
    return _add


# --- Auth helpers (no Keycloak, no network) -------------------------------------------

class FakeVerifier:
    """Stands in for api.deps.TokenVerifier: token "t:<email>" is a verified identity."""

    def verify(self, token: str) -> dict[str, object]:
        from api.deps import INVALID_TOKEN, TokenError
        if not token.startswith("t:"):
            raise TokenError(INVALID_TOKEN)
        email = token[2:]
        return {"sub": f"kc-{email}", "email": email, "email_verified": True,
                "name": email.split("@")[0]}


def auth(email: str) -> dict[str, str]:
    """Request headers for a signed-in user (see FakeVerifier)."""
    return {"Authorization": f"Bearer t:{email}"}


@pytest.fixture
def grant(session: Session) -> Callable[..., UserRole]:
    """grant(email, role, scope_type="global", scope_code=None): user (created if needed)
    gets the role. Returns the UserRole."""
    from app.models import User
    from app.services import audit
    from app.services.users import create_user, ensure_roles, grant_role

    def _grant(email: str, role: str, scope_type: str = "global",
               scope_code: str | None = None) -> UserRole:
        ensure_roles(session, DEFAULT_TENANT_ID)
        user = session.query(User).filter_by(tenant_id=DEFAULT_TENANT_ID, email=email).first()
        if user is None:
            user = create_user(session, DEFAULT_TENANT_ID, email, None, audit.CLI)
        g = grant_role(session, DEFAULT_TENANT_ID, user.id, role, scope_type, scope_code,
                       audit.CLI)
        session.commit()
        return g
    return _grant


@pytest.fixture
def api_client(session_factory: sessionmaker, monkeypatch: pytest.MonkeyPatch,
               tmp_path: Path) -> Iterator["TestClient"]:
    """TestClient on the in-memory DB with FakeVerifier; send headers=auth(email)."""
    from fastapi.testclient import TestClient

    import api.main as api_main
    import api.routes_core as routes_core
    from api.deps import get_db, get_verifier

    def _db() -> Iterator[Session]:
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    api_main.app.dependency_overrides[get_db] = _db
    api_main.app.dependency_overrides[get_verifier] = FakeVerifier
    monkeypatch.setattr(routes_core, "UPLOAD_DIR", tmp_path / "uploads")
    yield TestClient(api_main.app)
    api_main.app.dependency_overrides.clear()


ENV_EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"
KEPT = {"DATABASE_URL", "TEMPORAL_TEST_ADDRESS", "TEMPORAL_NAMESPACE"}   # integration, from CI
DOCUMENTED = sorted({line.split("=", 1)[0].strip()
                     for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
                     if "=" in line and not line.lstrip().startswith("#")} - KEPT)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test sees the machine's settings or secrets (S3_*, LLM keys, SMTP...): a test
    that needs one sets it with monkeypatch."""
    for var in DOCUMENTED:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def memory_storage() -> Iterator["MemoryStorage"]:
    """Documents and screenshots in memory (no S3, no S3_* variables)."""
    from app.services.storage import MemoryStorage, set_storage
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


@pytest.fixture(autouse=True)
def no_model_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may reach a real LLM through Pydantic AI (agents/): only TestModel and
    FunctionModel run. Langfuse stays off too."""
    import pydantic_ai.models
    monkeypatch.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", False)
    for var in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "AGENT_MIN_CONFIDENCE",
                "AGENT_LLM_OUTAGE_HOURS", "AGENT_CHECK_LEASE_MINUTES"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture(autouse=True)
def fresh_rate_limits() -> Iterator[None]:
    """Every test starts with empty rate-limit counters and the default limits (a test that
    changes RATE_LIMIT_* clears settings' cache itself)."""
    from api.ratelimit import limiter, settings
    settings.cache_clear()
    limiter().reset()
    yield
    settings.cache_clear()


@pytest.fixture
def renewal_v2() -> Iterator[None]:
    """The Balady renewal on its v2 template (tests/renewal_v2.py): a case opened before
    v3. Modules whose tests live on v2's steps use it with
    `pytestmark = pytest.mark.usefixtures("renewal_v2")`."""
    from app.portals import registry

    from .renewal_v2 import v2_adapter
    registry.register(v2_adapter())
    yield
    registry.unregister("balady")
