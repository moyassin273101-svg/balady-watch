"""Cases about a municipal violation (docs/features/violations.md): a person opens "pay the
fine" or "object" from the violation or its alert. Fake data only."""
from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AgentStep,
    Asset,
    AuditLog,
    Branch,
    Case,
    CaseTrigger,
    Document,
    Notification,
    Task,
    Tenant,
    User,
    Violation,
)
from app.portals.adapters.balady import ADAPTER, BALADY_PAY_FINE
from app.services import audit, email_render, engine, supersede
from app.services.action_list import action_list
from app.services.cases import open_due_cases
from app.services.status_plan import plan_for_status
from app.templates import StepDef
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_date, utc_now
from tests.conftest import auth

from .test_violations_snapshot import (  # noqa: F401 - fixtures
    TODAY,
    iso,
    item,
    licensed,
    row,
    second_run,
    send,
    token,
)

MANAGER, ACCOUNTANT, VIEWER = "manager@v.test", "accountant@v.test", "viewer@v.test"


@pytest.fixture
def people(grant, session: Session, token: str) -> None:  # noqa: ANN001, F811
    for email, role in ((MANAGER, "licensing_manager"), (ACCOUNTANT, "accountant"),
                        (VIEWER, "viewer")):
        grant(email, role)


def open_(client: TestClient, violation_id: int, trigger: str = "unpaid_fine",
          who: str = ACCOUNTANT) -> Response:
    return client.post(f"/api/v1/violations/{violation_id}/cases", json={"trigger": trigger},
                       headers=auth(who))


def opened(client: TestClient, session: Session, trigger: str = "unpaid_fine",
           who: str = ACCOUNTANT, no: str = "V-1") -> Case:
    r = open_(client, row(session, no).id, trigger, who)
    assert r.status_code == 201, r.text
    return session.get(Case, r.json()["case_id"])


def alert(client: TestClient, topic: str, who: str = ACCOUNTANT) -> dict:
    r = client.get("/api/v1/violations/alerts", params={"topic": topic}, headers=auth(who))
    assert r.status_code == 200 and r.headers["X-Total-Count"] == "1", r.text
    return r.json()[0]


def email_of(session: Session, task: Task) -> str:
    return session.get(User, task.assignee_id).email


def complete(client: TestClient, task: Task, who: str, evidence: int | None = None) -> Response:
    return client.post(f"/api/v1/tasks/{task.id}/complete", headers=auth(who),
                       json={"note": "تم", "evidence_file_id": evidence})


def proof(session: Session, case: Case) -> int:
    doc = Document(tenant_id=T, case_id=case.id, filename="r.pdf", s3_key=f"k/{case.id}",
                   content_type="application/pdf", size=1, kind="evidence")
    session.add(doc)
    session.commit()
    return doc.id


# --- opened from the alert, to the right role, with evidence --------------------------------


def test_the_unpaid_fine_alert_opens_a_case_for_the_accountant(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        licensed: Asset) -> None:  # noqa: F811
    second_run(api_client, token)
    send(api_client, token, [item()])
    offer = alert(api_client, "unpaid_fine")
    [button] = offer["case_actions"]
    assert (button["trigger"], button["can_open"], button["running_case_id"]) == (
        "unpaid_fine", True, None)
    assert session.query(Case).count() == 0                       # never by itself
    r = open_(api_client, offer["violation_id"], button["trigger"])
    assert r.status_code == 201, r.text
    case = session.get(Case, r.json()["case_id"])
    assert (case.asset_id, case.violation_id, case.trigger, case.template.kind, case.state) == (
        licensed.id, offer["violation_id"], "unpaid_fine", "balady_pay_fine", "waiting_human")
    [task] = case.tasks
    assert (email_of(session, task), task.state) == (ACCOUNTANT, "assigned")
    assert [(n.kind, n.user_id) for n in session.query(Notification)] == [
        ("assigned", task.assignee_id)]
    log = session.query(AuditLog).filter_by(action="case.open", entity_id=str(case.id)).one()
    assert (log.actor, log.after["violation_id"], log.after["trigger"]) == (
        ACCOUNTANT, case.violation_id, "unpaid_fine")
    [button] = alert(api_client, "unpaid_fine")["case_actions"]
    assert (button["can_open"], button["running_case_id"]) == (False, case.id)
    again = open_(api_client, case.violation_id)
    assert (again.status_code, again.json()["code"]) == (409, "violation_case_running")


def test_evidence_is_required_and_the_case_then_closes(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        licensed: Asset) -> None:  # noqa: F811
    send(api_client, token, [item()])
    case = opened(api_client, session)
    [task] = case.tasks
    before = (licensed.expiry_date, licensed.status)
    assert engine.step_case(session, T, case.id).action == "wait"
    assert len(case.tasks) == 1                                   # not started twice
    assert complete(api_client, task, ACCOUNTANT).status_code == 422
    assert complete(api_client, task, VIEWER, proof(session, case)).status_code == 403
    assert complete(api_client, task, ACCOUNTANT, proof(session, case)).status_code == 200
    session.expire_all()
    assert engine.step_case(session, T, case.id).action == "closed"
    session.expire_all()
    assert (case.state, licensed.expiry_date, licensed.status) == ("closed", *before)
    assert licensed.expiry_update_due_at is None                  # not an unread renewal
    assert open_(api_client, case.violation_id).status_code == 201     # still unpaid: again


def test_the_deadline_alert_opens_an_objection_due_before_the_deadline(
        api_client: TestClient, session: Session, token: str, people: None) -> None:  # noqa: F811
    send(api_client, token, [item(objection_deadline=iso(1))])
    offer = alert(api_client, "deadline")
    assert [a["trigger"] for a in offer["case_actions"]] == ["objection"]
    case = opened(api_client, session, "objection")
    [task] = case.tasks
    assert (email_of(session, task), task.step.key) == (MANAGER, "file_objection")
    assert riyadh_date(task.due_at) == TODAY + timedelta(days=1)      # not three days
    assert task.step.requires_evidence


def test_a_far_deadline_keeps_the_steps_own_time(
        api_client: TestClient, session: Session, token: str, people: None) -> None:  # noqa: F811
    send(api_client, token, [item()])
    [task] = opened(api_client, session, "objection").tasks
    assert riyadh_date(task.due_at) == riyadh_date(task.assigned_at) + timedelta(days=3)


# --- a repeat goes to the licensing manager ------------------------------------------------


def test_a_repeat_is_escalated_to_the_manager_when_the_case_opens(
        api_client: TestClient, session: Session, token: str, people: None) -> None:  # noqa: F811
    send(api_client, token, [item(repeat_count=2)])
    case = opened(api_client, session)
    [task] = case.tasks
    assert (case.state, task.state, email_of(session, task)) == (
        "escalated", "escalated", ACCOUNTANT)
    told = {(n.kind, session.get(User, n.user_id).email) for n in session.query(Notification)}
    assert told == {("assigned", ACCOUNTANT), ("escalated", MANAGER)}
    assert complete(api_client, task, MANAGER, proof(session, case)).status_code == 200


def test_a_running_case_is_escalated_once_when_the_count_reaches_two(
        api_client: TestClient, session: Session, token: str, people: None) -> None:  # noqa: F811
    send(api_client, token, [item()])
    case = opened(api_client, session)
    assert case.state == "waiting_human"
    for count in (2, 3):
        send(api_client, token, [item(repeat_count=count)])
    session.expire_all()
    assert case.tasks[0].state == "escalated"
    assert session.query(Notification).filter_by(kind="escalated").count() == 1
    assert session.query(AgentStep).filter_by(case_id=case.id).count() == 1


# --- when there is no case ------------------------------------------------------------------


@pytest.mark.parametrize(("over", "trigger"), [
    ({"invoice_status": "paid"}, "unpaid_fine"),
    ({"fine_amount": "0"}, "unpaid_fine"),
    ({"license_no": "NOT-OURS"}, "unpaid_fine"),
    ({"status": "objected"}, "objection"),
    ({"objection_deadline": None}, "objection"),
    ({"detected_on": iso(-20), "objection_deadline": iso(-1)}, "objection"),
])
def test_a_case_that_does_not_apply_is_refused(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        over: dict, trigger: str) -> None:
    send(api_client, token, [item(**over)])
    r = open_(api_client, row(session).id, trigger, MANAGER)
    assert r.status_code == 409 and r.json()["detail"]
    listed = api_client.get("/api/v1/violations", headers=auth(MANAGER)).json()[0]
    assert trigger not in [a["trigger"] for a in listed["case_actions"]]
    assert session.query(Case).count() == 0


def test_a_disabled_link_offers_and_opens_nothing(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        grant) -> None:  # noqa: ANN001
    grant("admin@v.test", "admin")
    send(api_client, token, [item()])
    listed = api_client.get("/admin/case-triggers", headers=auth("admin@v.test")).json()
    link = next(r for r in listed if r["trigger"] == "unpaid_fine")
    assert link["enabled"] and link["templates"][0]["robot_step_key"] is None
    r = api_client.patch(f"/admin/case-triggers/{link['id']}", json={"enabled": False},
                         headers=auth("admin@v.test"))
    assert r.status_code == 200, r.text
    assert open_(api_client, row(session).id).status_code == 409
    got = api_client.get("/api/v1/violations", headers=auth(ACCOUNTANT)).json()[0]
    assert [a["trigger"] for a in got["case_actions"]] == ["objection"]


def test_the_daily_check_never_opens_one(api_client: TestClient, session: Session, token: str,  # noqa: F811
                                         people: None) -> None:
    send(api_client, token, [item(repeat_count=5, objection_deadline=iso(1))])
    assert open_due_cases(session, today=TODAY) == []


# --- who, where, which tenant ---------------------------------------------------------------


def test_roles_scope_and_tenant(api_client: TestClient, session: Session, token: str,  # noqa: F811
                                people: None, grant, branch: Branch) -> None:  # noqa: ANN001
    send(api_client, token, [item(), item("V-2", license_no="NOT-OURS")])
    vid = row(session).id
    assert open_(api_client, vid, who=VIEWER).status_code == 403
    other = Branch(tenant_id=T, company_id=branch.company_id, code="OTH-9", name="فرع آخر",
                   city="جدة")
    session.add(other)
    session.add(Tenant(id="other-co", name="شركة أخرى"))
    session.flush()
    theirs = Violation(tenant_id="other-co", violation_no="V-1", invoice_status="unpaid",
                       fine_amount=5, needs_review=False, first_seen_at=utc_now(),
                       last_seen_at=utc_now())
    session.add(theirs)
    session.commit()
    grant("away@v.test", "accountant", "branch", "OTH-9")
    assert open_(api_client, vid, who="away@v.test").status_code == 404
    assert open_(api_client, row(session, "V-2").id, who="away@v.test").status_code == 404
    assert open_(api_client, theirs.id, who=MANAGER).status_code == 404
    assert api_client.get("/api/v1/violations/alerts",
                          headers=auth("away@v.test")).json() == []
    grant("both@v.test", "viewer")                  # reads every branch, opens on OTH-9 only
    grant("both@v.test", "accountant", "branch", "OTH-9")
    assert open_(api_client, vid, who="both@v.test").status_code == 404
    seen = api_client.get("/api/v1/violations", headers=auth(VIEWER)).json()
    assert all(v["case_actions"] == [] for v in seen)
    assert session.query(Case).count() == 0


def test_a_license_moved_to_another_branch_is_opened_there_only(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        grant, licensed: Asset, branch: Branch) -> None:  # noqa: ANN001, F811
    send(api_client, token, [item()])
    other = Branch(tenant_id=T, company_id=branch.company_id, code="OTH-9", name="فرع آخر",
                   city="جدة")
    session.add(other)
    session.flush()
    licensed.branch_id = other.id                   # before the next snapshot
    session.commit()
    grant("here@v.test", "accountant", "branch", branch.code)
    assert open_(api_client, row(session).id, who="here@v.test").status_code == 404
    [seen] = api_client.get("/api/v1/violations", headers=auth("here@v.test")).json()
    assert seen["case_actions"] == []               # no button that would be refused
    assert session.query(Case).count() == 0
    opened(api_client, session)
    assert row(session).branch_id == other.id


# --- beside the license's own case ----------------------------------------------------------


def test_two_violations_of_one_license_both_run_and_the_renewal_is_untouched(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        licensed: Asset) -> None:  # noqa: F811
    send(api_client, token, [item(), item("V-2")])
    first, second = opened(api_client, session), opened(api_client, session, no="V-2")
    assert first.asset_id == second.asset_id
    assert plan_for_status(session, licensed, "suspended").running_case is None
    asset = api_client.get(f"/assets/{licensed.id}", headers=auth(MANAGER)).json()
    assert asset["open_case_id"] is None
    licensed.expiry_date = TODAY + timedelta(days=5)
    session.commit()
    found, _total = action_list(session, T, None, None)
    assert "expiring_no_case" in {x["reason"] for x in found}     # a fine is not a renewal
    assert [c.trigger for c in open_due_cases(session, today=TODAY)] == ["expiring"]
    listed = api_client.get("/cases", headers=auth(MANAGER)).json()
    assert {(c["trigger"], c["violation_no"]) for c in listed} == {
        ("unpaid_fine", "V-1"), ("unpaid_fine", "V-2"), ("expiring", None)}


def test_a_new_license_takes_the_violation_and_its_case(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        licensed: Asset) -> None:  # noqa: F811
    send(api_client, token, [item()])
    case = opened(api_client, session)
    new = Asset(tenant_id=T, branch_id=licensed.branch_id, kind="balady", number="B-200",
                expiry_date=licensed.expiry_date + timedelta(days=365))
    session.add(new)
    session.flush()
    supersede.supersede(session, new, audit.CLI, utc_now())
    session.commit()
    session.expire_all()
    assert (case.asset_id, case.state, row(session).asset_id) == (
        new.id, "waiting_human", new.id)
    assert session.query(AuditLog).filter_by(action="case.transfer").count() == 1
    send(api_client, token, [item()])              # the portal still lists the old number
    assert row(session).asset_id == new.id


def test_a_case_on_another_branch_is_not_shown_through_its_violation(
        api_client: TestClient, session: Session, token: str, people: None,  # noqa: F811
        grant, branch: Branch) -> None:  # noqa: ANN001
    send(api_client, token, [item()])
    opened(api_client, session)
    other = Branch(tenant_id=T, company_id=branch.company_id, code="OTH-9", name="فرع آخر",
                   city="جدة")
    session.add(other)
    session.flush()
    row(session).branch_id = other.id              # linked to another branch's license since
    session.commit()
    grant("there@v.test", "accountant", "branch", "OTH-9")
    [seen] = api_client.get("/api/v1/violations", headers=auth("there@v.test")).json()
    assert "unpaid_fine" not in [a["trigger"] for a in seen["case_actions"]]


def test_a_finished_task_is_not_reopened_by_a_repeat(
        api_client: TestClient, session: Session, token: str, people: None) -> None:  # noqa: F811
    send(api_client, token, [item()])
    case = opened(api_client, session)
    assert complete(api_client, case.tasks[0], ACCOUNTANT, proof(session, case)
                    ).status_code == 200
    send(api_client, token, [item(repeat_count=2)])
    session.expire_all()
    assert [t.state for t in case.tasks] == ["done"]


def test_the_database_ties_the_violation_to_the_situation(
        api_client: TestClient, session: Session, token: str, people: None) -> None:  # noqa: F811
    send(api_client, token, [item()])
    case = opened(api_client, session)
    for change in ({"violation_id": None}, {"trigger": "expiring"}):
        with pytest.raises(IntegrityError), session.begin_nested():
            session.query(Case).filter_by(id=case.id).update(change)
    with pytest.raises(IntegrityError), session.begin_nested():     # one running per violation
        session.add(Case(tenant_id=T, asset_id=case.asset_id, violation_id=case.violation_id,
                         template_id=case.template_id, trigger="unpaid_fine", state="open"))
        session.flush()


# --- the email and the template rules -------------------------------------------------------


def test_the_email_names_the_violation(api_client: TestClient, session: Session, token: str,  # noqa: F811
                                       people: None) -> None:
    send(api_client, token, [item()])
    opened(api_client, session)
    mail = email_render.render(session.query(Notification).one(), "https://x.test/o",
                               "https://x.test/d", utc_now(), TODAY)
    assert "V-1" in mail.text and "1500.00" in mail.text and iso(27) in mail.text


def test_a_violation_template_has_only_persons_steps_with_evidence() -> None:
    step = BALADY_PAY_FINE.steps[0]
    for steps in ((), (StepDef(1, "check_status", "خطوة", "robot"),),
                  (replace(step, requires_evidence=False),), (replace(step, default_role=None),)):
        bad = replace(BALADY_PAY_FINE, steps=steps)
        assert replace(ADAPTER, situation_templates=(bad,)).problems(), steps


def test_the_links_are_created_enabled_once(api_client: TestClient, session: Session,
                                            token: str, people: None) -> None:  # noqa: F811
    send(api_client, token, [item(), item("V-2")])
    opened(api_client, session)
    opened(api_client, session, no="V-2")
    assert session.query(CaseTrigger).filter_by(trigger="unpaid_fine").one().enabled
