"""The scheduled daily job: every tenant, one failure not stopping the others, idempotent in
a day, its last success and the late-job alert, the schedule's definition."""
import asyncio
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker
from temporalio.client import ScheduleAlreadyRunningError, ScheduleOverlapPolicy

from app.models import Alert, Asset, Branch, Case, JobRun, Tenant
from app.services import daily_job
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now
from tests.conftest import auth
from workflows import daily

TODAY = date(2026, 12, 24)
NOW = datetime(2026, 12, 24, 3, 0)          # 06:00 Riyadh


@pytest.fixture
def due(session: Session, branch: Branch) -> Asset:
    asset = Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="B-1",
                  expiry_date=TODAY + timedelta(days=20))
    session.add(asset)
    session.commit()
    return asset


def test_twice_in_a_day_adds_no_alert_or_case(session_factory: sessionmaker, session: Session,
                                              due: Asset, memory_storage) -> None:  # noqa: ANN001
    first = daily_job.run_all(session_factory, today=TODAY, now=NOW)
    session.expire_all()
    alerts, cases = session.query(Alert).count(), session.query(Case).count()
    assert first["succeeded"] == [T] and cases == 1 and alerts >= 1
    daily_job.run_all(session_factory, today=TODAY, now=NOW + timedelta(hours=2))
    session.expire_all()
    assert (session.query(Alert).count(), session.query(Case).count()) == (alerts, cases)
    row = session.query(JobRun).one()
    assert row.last_success_at == NOW + timedelta(hours=2) and row.last_error is None


def test_one_tenants_failure_does_not_stop_the_others(
        session_factory: sessionmaker, session: Session, monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture, memory_storage) -> None:  # noqa: ANN001
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.commit()
    real = daily_job.run_tenant

    def broken(s: Session, tid: str, today: date, at: datetime) -> None:
        if tid == T:
            raise RuntimeError("secret value in the message")
        real(s, tid, today, at)
    monkeypatch.setattr(daily_job, "run_tenant", broken)
    out = daily_job.run_all(session_factory, today=TODAY, now=NOW)
    assert out == {"succeeded": ["other-co"], "failed": [T]}
    session.expire_all()
    mine = session.query(JobRun).filter_by(tenant_id=T).one()
    assert mine.last_error == "RuntimeError" and mine.last_success_at is None
    assert "secret value" not in caplog.text


def test_a_late_job_alerts_once_a_day_per_tenant(session: Session) -> None:
    session.query(Tenant).update({"created_at": NOW - timedelta(days=3)})
    session.commit()
    assert daily_job.check_stale(session, NOW) == [T]
    assert daily_job.check_stale(session, NOW + timedelta(hours=1)) == []   # same day
    assert session.query(Alert).filter_by(kind="daily_job").count() == 1
    assert daily_job.check_stale(session, NOW + timedelta(days=1)) == [T]   # next day


def test_a_recent_success_or_a_new_tenant_is_not_late(session: Session) -> None:
    session.query(Tenant).update({"created_at": NOW - timedelta(hours=2)})
    session.commit()
    assert not daily_job.is_stale(session, T, NOW)
    session.add(JobRun(tenant_id=T, job="daily", last_success_at=NOW - timedelta(hours=25)))
    session.query(Tenant).update({"created_at": NOW - timedelta(days=30)})
    session.commit()
    assert not daily_job.is_stale(session, T, NOW)
    assert daily_job.is_stale(session, T, NOW + timedelta(hours=2))


def test_the_check_button_raises_only_its_tenants_alert(session: Session) -> None:
    session.add(Tenant(id="other-co", name="شركة أخرى", created_at=NOW - timedelta(days=3)))
    session.query(Tenant).update({"created_at": NOW - timedelta(days=3)})
    session.commit()
    assert daily_job.check_stale(session, NOW, tenant_id=T) == [T]
    assert session.query(Alert).filter_by(tenant_id="other-co").count() == 0


def test_status_route(api_client, session: Session, grant) -> None:  # noqa: ANN001
    grant("admin@d.test", "admin")
    grant("viewer@d.test", "viewer")
    assert api_client.get("/api/v1/system/daily-job").status_code == 401
    assert api_client.get("/api/v1/system/daily-job",
                          headers=auth("viewer@d.test")).status_code == 403
    r = api_client.get("/api/v1/system/daily-job", headers=auth("admin@d.test"))
    assert r.status_code == 200, r.text
    assert r.json()["last_success_at"] is None and r.json()["stale_after_hours"] == 26
    session.add(JobRun(tenant_id=T, job="daily", last_success_at=utc_now()))
    session.commit()
    r = api_client.get("/api/v1/system/daily-job", headers=auth("admin@d.test"))
    assert r.json()["stale"] is False


def test_the_schedule_definition(monkeypatch: pytest.MonkeyPatch) -> None:
    s = daily.schedule()
    assert s.spec.cron_expressions == ["0 6 * * *"] and s.spec.time_zone_name == "Asia/Riyadh"
    assert s.policy.overlap == ScheduleOverlapPolicy.SKIP
    assert s.policy.catchup_window == timedelta(hours=24)
    monkeypatch.setenv("DAILY_JOB_CRON", "30 5 * * *")
    monkeypatch.setenv("DAILY_JOB_TZ", "UTC")
    s = daily.schedule()
    assert s.spec.cron_expressions == ["30 5 * * *"] and s.spec.time_zone_name == "UTC"


def test_an_existing_schedule_is_updated_not_duplicated() -> None:
    calls: list[str] = []

    class Handle:
        async def update(self, fn) -> None:  # noqa: ANN001
            calls.append("update")

    class Client:
        async def create_schedule(self, sid: str, schedule: object) -> None:
            calls.append("create")
            raise ScheduleAlreadyRunningError()

        def get_schedule_handle(self, sid: str) -> Handle:
            assert sid == daily.SCHEDULE_ID
            return Handle()
    asyncio.run(daily.ensure_schedule(Client()))  # type: ignore[arg-type]
    assert calls == ["create", "update"]


def test_a_cleanup_that_could_not_delete_is_a_failed_run(
        session_factory: sessionmaker, session: Session,
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(daily_job.intake_cleanup, "cleanup_tenant",
                        lambda *a, **k: {"draft_files_failed": 2})
    out = daily_job.run_all(session_factory, today=TODAY, now=NOW)
    assert out["failed"] == [T]
    session.expire_all()
    row = session.query(JobRun).one()
    assert row.last_error == "CleanupIncomplete" and row.last_success_at is None


def test_updating_the_schedule_keeps_an_operators_pause() -> None:
    from types import SimpleNamespace

    from temporalio.client import ScheduleState
    paused = ScheduleState(paused=True, note="paused by the operator")
    seen: list[object] = []

    class Handle:
        async def update(self, fn) -> None:  # noqa: ANN001
            current = SimpleNamespace(description=SimpleNamespace(
                schedule=SimpleNamespace(state=paused)))
            seen.append(fn(current).schedule.state)

    class Client:
        async def create_schedule(self, sid: str, schedule: object) -> None:
            raise ScheduleAlreadyRunningError()

        def get_schedule_handle(self, sid: str) -> Handle:
            return Handle()
    asyncio.run(daily.ensure_schedule(Client()))  # type: ignore[arg-type]
    assert seen == [paused]


def test_a_failure_to_save_one_result_does_not_stop_the_others(
        session_factory: sessionmaker, session: Session,
        monkeypatch: pytest.MonkeyPatch) -> None:
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.commit()
    monkeypatch.setattr(daily_job, "run_tenant", lambda *a: None)
    real = daily_job._row

    def broken(s: Session, tid: str) -> JobRun:
        if tid == T:
            raise RuntimeError("db down")
        return real(s, tid)
    monkeypatch.setattr(daily_job, "_row", broken)
    out = daily_job.run_all(session_factory, today=TODAY, now=NOW)
    assert out["succeeded"] == [T, "other-co"]
    session.expire_all()
    assert [r.tenant_id for r in session.query(JobRun)] == ["other-co"]


def test_the_activity_runs_once_never_retried() -> None:
    import inspect
    assert "maximum_attempts=1" in inspect.getsource(daily.DailyJobWorkflow.run)


def test_the_schedule_is_retried_until_it_works() -> None:
    tries: list[int] = []

    class Client:
        async def create_schedule(self, sid: str, schedule: object) -> None:
            tries.append(1)
            if len(tries) < 3:
                raise ConnectionError()

    async def go() -> None:
        await asyncio.wait_for(daily.schedule_loop(Client(), asyncio.Event(), first=0),  # type: ignore[arg-type]
                               timeout=5)
    asyncio.run(go())
    assert len(tries) == 3
