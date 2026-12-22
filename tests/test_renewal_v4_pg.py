"""Renewal v4 on a real Postgres (integration): migrations to head, the switch, a v4 case
opened, the Masar request and a no-closure reply recorded by the batch services, and the
engine going on with v3's submission step."""
from datetime import UTC, date, datetime

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.migrations import upgrade_to_head
from app.models import Asset, Branch, Case, Company, MasarRequest, RobotClient, Task
from app.services import audit, engine, renewal_version
from app.services import robot_clients as clients
from app.services.cases import open_due_cases
from app.services.masar_replies import reply_results
from app.services.masar_results import open_results
from app.services.masar_work import claim
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.test_renewal_switch import masar_ready

pytestmark = pytest.mark.integration
OPEN, READ = "masar_open_request", "masar_read_reply"
NOW = datetime(2026, 12, 21, 9, 0)


def _batch(s: Session, client_id: int, action: str, item: dict) -> list[dict]:
    client = s.get(RobotClient, client_id)
    work = claim(s, client, action, 5, None, NOW)
    [got] = work["items"]
    body = {"claim_id": work["claim_id"], "items": [{"work_id": got["work_id"], **item}]}
    done = open_results if action == OPEN else reply_results
    out = done(s, client, body, NOW)
    s.commit()
    return out


def test_a_v4_case_runs_its_masar_steps_on_postgres(pg_engine: Engine) -> None:
    upgrade_to_head(pg_engine)
    with Session(pg_engine) as s:
        company = Company(tenant_id=T, name="Test Retail")
        s.add(company)
        s.flush()
        branch = Branch(tenant_id=T, company_id=company.id, code="RYD-001", name="فرع العليا")
        s.add(branch)
        s.flush()
        s.add_all([Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="LIC-PG",
                         expiry_date=date(2027, 2, 1)),
                   Asset(tenant_id=T, branch_id=branch.id, kind="civil_defense",
                         number="CD-PG", expiry_date=date(2027, 9, 1))])
        s.commit()
        masar_ready(s)
        renewal_version.set_version(s, T, "balady_renewal", 4, audit.CLI)
        [case] = open_due_cases(s, today=date(2026, 12, 21))
        assert case.template.version == 4
        client_id = clients.create(s, T, audit.CLI, key="masar_daily", display_name_ar="مسار",
                                   actions=[OPEN, READ]).client.id
        s.commit()
        engine.step_case(s, T, case.id, NOW)
        opened = _batch(s, client_id, OPEN, {"status": "done", "masar_request_no": "MOCK-1",
                                             "masar_branch_name": "العليا",
                                             "match_score": 0.95})
        assert opened[0]["verdict"] == "recorded"
        engine.step_case(s, T, case.id, NOW)
        replied = _batch(s, client_id, READ, {
            "status": "done", "masar_request_no": "MOCK-1", "closure": "no",
            "replied_at": NOW.replace(tzinfo=UTC).isoformat()})
        assert replied[0]["verdict"] == "recorded"
        engine.step_case(s, T, case.id, NOW)
        s.expire_all()
        keys = {t.step.key: t.state for t in s.query(Task).filter_by(case_id=case.id)}
        assert keys["closure_decision"] == "skipped"
        assert keys["submit_renewal"] == "pending"
        assert s.query(MasarRequest).one().closure is False
        assert s.get(Case, case.id).state == "in_progress"
