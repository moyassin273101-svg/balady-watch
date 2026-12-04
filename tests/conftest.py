"""Shared fixtures: isolated in-memory SQLite per test, fixed 'today'."""
from collections.abc import Callable, Iterator
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, Branch, Company, License

TODAY = date(2026, 1, 1)


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False},
                        poolclass=StaticPool)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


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
    co = Company(name="Test Retail")
    session.add(co)
    session.flush()
    b = Branch(company_id=co.id, code="RYD-001", name="فرع العليا", city="الرياض")
    session.add(b)
    session.commit()
    return b


@pytest.fixture
def add_license(session: Session, branch: Branch) -> Callable[..., License]:
    """Create a license on `branch` expiring `days` after TODAY."""
    def _add(type_: str, days: int, status: str = "active") -> License:
        lic = License(branch_id=branch.id, type=type_, number=f"N-{type_}-{days}",
                      expiry_date=TODAY + timedelta(days=days), status=status)
        session.add(lic)
        session.commit()
        session.refresh(branch)
        return lic
    return _add
