"""Tests for run_checks(): alerts, dependency warnings, renewal queue."""
from app.models import Alert, RenewalJob
from app.services.checks import run_checks
from tests.conftest import TODAY


def test_no_alert_far_from_expiry(session, add_license):
    add_license("commercial_register", 200)
    assert run_checks(session, TODAY) == []
    assert session.query(RenewalJob).count() == 0


def test_info_alert_does_not_queue_renewal(session, add_license):
    lic = add_license("commercial_register", 80)
    alerts = run_checks(session, TODAY)
    assert [a.level for a in alerts] == ["info"]
    assert session.query(RenewalJob).count() == 0
    assert lic.status == "active"


def test_warn_alert_queues_renewal_and_marks_renewing(session, add_license):
    lic = add_license("commercial_register", 50)
    run_checks(session, TODAY)
    jobs = session.query(RenewalJob).all()
    assert len(jobs) == 1
    assert jobs[0].license_id == lic.id
    assert jobs[0].status == "queued"
    assert lic.status == "renewing"


def test_renewal_job_not_duplicated(session, add_license):
    add_license("commercial_register", 5)
    run_checks(session, TODAY)
    run_checks(session, TODAY)
    assert session.query(RenewalJob).count() == 1


def test_dependency_issue_appended_to_alert(session, add_license):
    add_license("balady", 20)
    alerts = run_checks(session, TODAY)
    assert len(alerts) == 1
    assert "لا توجد شهادة دفاع مدني" in alerts[0].message
    assert session.query(Alert).count() == 1


def test_after_midnight_in_riyadh_the_alert_is_stamped_now_and_not_repeated(
        session, add_license, monkeypatch) -> None:
    """01:30 in Riyadh is 22:30 UTC the day before: "today" is the Riyadh date, the alert keeps
    the real time and a second run the same Riyadh day adds nothing."""
    from datetime import datetime, time, timedelta

    import app.services.checks as checks
    now = datetime.combine(TODAY - timedelta(days=1), time(22, 30))
    monkeypatch.setattr(checks, "utc_now", lambda: now)
    add_license("commercial_register", 50)
    first = run_checks(session, TODAY)
    assert [a.created_at for a in first] == [now]
    assert run_checks(session, TODAY) == []
