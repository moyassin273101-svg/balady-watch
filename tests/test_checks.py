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
