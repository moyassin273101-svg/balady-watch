"""Masar batch claims on a real Postgres (integration): two work calls at the same moment
never return the same work_id (FOR UPDATE SKIP LOCKED on the candidate rows)."""
import threading

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.migrations import upgrade_to_head
from app.models import Branch, Company, RobotClient
from app.services import audit
from app.services import robot_clients as clients
from app.services.masar_work import claim
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.test_masar_batch import OPEN, READ, _case, _setup_tenant

pytestmark = pytest.mark.integration
CASES = 20


def test_two_claims_at_once_never_share_a_work_id(pg_engine: Engine) -> None:
    upgrade_to_head(pg_engine)
    with Session(pg_engine) as s:
        company = Company(tenant_id=T, name="Test Retail")
        s.add(company)
        s.flush()
        branch = Branch(tenant_id=T, company_id=company.id, code="RYD-001", name="فرع العليا")
        s.add(branch)
        s.commit()
        _setup_tenant(s, T)
        for n in range(CASES):
            _case(s, branch.id, number=f"LIC-{n}")
        client_id = clients.create(s, T, audit.CLI, key="masar_daily", display_name_ar="مسار",
                                   actions=[OPEN, READ]).client.id
        s.commit()

    claimed: list[list[int]] = [[], []]
    errors: list[BaseException] = []
    start = threading.Barrier(2)

    def work(n: int) -> None:
        try:
            with Session(pg_engine) as s:
                client = s.get(RobotClient, client_id)
                start.wait(timeout=10)
                out = claim(s, client, OPEN, CASES, None)
                claimed[n] = [i["work_id"] for i in out["items"]]
        except BaseException as e:      # noqa: BLE001 - reported by the assertion below
            errors.append(e)

    threads = [threading.Thread(target=work, args=(n,), daemon=True) for n in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == [] and not any(t.is_alive() for t in threads)
    assert not set(claimed[0]) & set(claimed[1])
    assert len(claimed[0]) + len(claimed[1]) == CASES
