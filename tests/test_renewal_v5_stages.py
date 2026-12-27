"""Renewal v5: the 12 stages as the API shows them (renewal stages design §2, §3): the
template, the status of each stage, proof items, the fields of CaseDetail / CaseItem /
TaskOut, display names only, and v3/v4 cases unchanged. No network."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Asset, AuditLog, Branch, Case, Company, Tenant, User
from app.portals.adapters.balady import ADAPTER, BALADY_RENEWAL_V4, BALADY_RENEWAL_V5
from app.services import audit, renewal_version
from app.services.cases import open_due_cases
from app.templates import StageDef, stage_problems
from app.tenancy import DEFAULT_TENANT_ID as T
from tests.conftest import auth
from tests.test_renewal_switch import masar_ready
from tests.v5 import (
    MANAGER,
    TODAY,
    add_run,
    advance,
    finish,
    open_v5_case,
    step,
    tasks,
    v5_ready,
)

STATUSES = {"not_started", "running", "needs_human", "done_with_proof", "blocked",
            "not_applicable"}
KEYS = ["masar_request", "masar_reply", "submit", "nafath", "documents", "attach", "fees",
        "payment", "payment_check", "tracking", "license", "archive"]


@pytest.fixture
def case(session: Session, branch: Branch, grant) -> Case:  # noqa: ANN001
    grant(MANAGER, "licensing_manager")
    return open_v5_case(session, branch)


def _detail(api_client: TestClient, case: Case, email: str = MANAGER) -> dict:
    r = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(email))
    assert r.status_code == 200, r.text
    return r.json()


def _stages(api_client: TestClient, case: Case) -> dict[str, dict]:
    return {s["key"]: s for s in _detail(api_client, case)["stages"]}


# --- The template -------------------------------------------------------------------------


def test_v5_is_12_stages_over_v4s_steps_plus_three() -> None:
    steps = BALADY_RENEWAL_V5.steps
    assert [g.key for g in BALADY_RENEWAL_V5.stages] == KEYS
    assert [s.seq for s in steps] == list(range(1, 15))
    assert sorted({s.stage for s in steps if s.stage}) == list(range(1, 13))
    new = {s.key for s in steps} - {s.key for s in BALADY_RENEWAL_V4.steps}
    assert new == {"nafath_verify", "request_documents", "attach_documents"}
    by_key = {s.key: s for s in steps}
    assert by_key["closure_decision"].stage is None          # it ends the case: no stage
    assert (by_key["nafath_approval"].stage, by_key["nafath_approval"].proof) == (4, None)
    assert by_key["nafath_verify"].proof == ("nafath_reading",)
    assert all(s.proof for s in steps if s.stage and s.key != "nafath_approval")
    assert ADAPTER.problems() == []
    assert all(s.stage is None and s.proof is None                      # v3 and v4: no stages
               for t in (ADAPTER.template, BALADY_RENEWAL_V4) for s in t.steps)


@pytest.mark.parametrize(("stages", "problem"), [
    ((StageDef(1, "a", "أ"), StageDef(3, "b", "ب")), "numbered 1..n"),
    ((StageDef(1, "a", "أ"), StageDef(2, "a", "ب")), "stage keys repeat"),
    ((StageDef(1, "a", "أ"),), "no stage 2"),
])
def test_a_broken_stage_list_is_refused(stages: tuple[StageDef, ...], problem: str) -> None:
    steps = BALADY_RENEWAL_V5.steps[:2]                      # stages 1 and 2
    assert any(problem in p for p in stage_problems(steps, stages))


# --- Statuses and the API fields ---------------------------------------------------------


def test_a_new_v5_case_shows_its_stages(api_client: TestClient, session: Session,
                                        case: Case) -> None:
    step(session, case)
    detail = _detail(api_client, case)
    assert (detail["template_version"], detail["stage_total"]) == (5, 12)
    stages = detail["stages"]
    assert [s["key"] for s in stages] == KEYS
    assert [(s["no"], s["display_no"]) for s in stages] == [(n, n) for n in range(1, 13)]
    assert {s["status"] for s in stages} <= STATUSES
    first = stages[0]
    assert (first["status"], first["name_ar"]) == ("running", "طلب إخلاء الطرف من مسار")
    assert [p["state"] for p in first["proof"]] == ["missing"] and first["deadline_at"] is None
    assert all(s["status"] == "not_started" for s in stages[1:])
    brief = {"no": 1, "display_no": 1, "key": "masar_request",
             "name_ar": "طلب إخلاء الطرف من مسار", "status": "running"}
    assert detail["current_stage"] == brief and detail["stage"] == brief
    assert [t["stage_no"] for t in detail["timeline"]] == [1, 2, None, 3, 4, 4, 5, 6, 7, 8,
                                                           9, 10, 11, 12]
    [item] = api_client.get("/api/v1/cases", headers=auth(MANAGER)).json()
    assert item["stage"] == brief and item["template_version"] == 5


def test_a_person_step_is_needs_human_with_its_assignee_and_due_time(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="request_documents")
    stage = _stages(api_client, case)["documents"]
    assert stage["status"] == "needs_human" and stage["due_at"] is not None
    holder = session.get(User, task.assignee_id)
    holder.display_name = "مدير التراخيص"
    session.commit()
    stage = _stages(api_client, case)["documents"]
    assert stage["assignee"] == "مدير التراخيص"
    assert [(p["kind"], p["state"]) for p in stage["proof"]] == [
        ("lease_contract", "missing"), ("cd_certificate", "missing")]
    mine = api_client.get("/api/v1/me/tasks", headers=auth(MANAGER)).json()
    assert [t["stage_no"] for t in mine if t["id"] == task.id] == [5]


def test_done_stages_carry_their_proof_and_who_did_them(api_client: TestClient,
                                                       session: Session, case: Case) -> None:
    advance(session, case, until="approve_fees")
    stages = _stages(api_client, case)
    assert [stages[k]["status"] for k in KEYS[:6]] == ["done_with_proof"] * 6
    submit = stages["submit"]
    assert [(p["kind"], p["value"]) for p in submit["proof"]] == [
        ("portal_request_no", "REQ-0001"), ("portal_screenshot", None)]
    assert all(p["robot_run_id"] and p["state"] == "present" for p in submit["proof"])
    assert submit["done_by"] == {"kind": "robot", "name": "روبوت تقديم طلب التجديد"}
    assert submit["finished_at"] is not None and submit["started_at"] is not None
    docs = stages["documents"]
    assert docs["done_by"]["kind"] == "person"
    assert {(p["filename"], p["content_type"]) for p in docs["proof"]} == {
        ("lease_contract.pdf", "application/pdf"), ("cd_certificate.pdf", "application/pdf")}
    assert all(p["document_id"] and p["by"] for p in docs["proof"])
    assert stages["fees"]["status"] == "needs_human"


def test_stages_show_display_names_never_email_addresses(api_client: TestClient,
                                                        session: Session, case: Case) -> None:
    user = session.query(User).filter_by(email=MANAGER).one()
    user.display_name = "مدير التراخيص"
    session.commit()
    advance(session, case, until="approve_fees")
    detail = _detail(api_client, case)
    text = json.dumps([detail["stages"], detail["current_stage"]], ensure_ascii=False)
    assert "@" not in text and "مدير التراخيص" in text


def test_a_closed_v5_case_is_archived_with_every_stage_proven(
        api_client: TestClient, session: Session, case: Case) -> None:
    assert advance(session, case) is None
    session.expire_all()
    assert case.state == "closed" and case.asset.expiry_date == date(2028, 2, 1)
    detail = _detail(api_client, case)
    assert [s["status"] for s in detail["stages"]] == ["done_with_proof"] * 12
    assert detail["current_stage"] is None
    license_ = {p["kind"]: p for p in detail["stages"][10]["proof"]}
    assert license_["new_expiry"]["value"] == "2028-02-01"
    assert license_["license_file"]["filename"] == "license_pdf.pdf"
    [archive] = detail["stages"][11]["proof"]
    assert (archive["kind"], archive["state"], archive["by"]) == (
        "archive_record", "present", "النظام")
    row = session.query(AuditLog).filter_by(action="case.archive").one()
    assert row.entity_id == str(case.id) and len(row.after["stages"]) == 12
    assert all(set(p) == {"kind", "document_id", "robot_run_id"}        # ids only
               for g in row.after["stages"] for p in g["proof"])


def test_stage_4_runs_until_the_robot_reads_the_approval(api_client: TestClient,
                                                        session: Session, case: Case) -> None:
    task = advance(session, case, until="nafath_approval")
    assert _stages(api_client, case)["nafath"]["status"] == "needs_human"
    r = api_client.post(f"/api/v1/tasks/{task.id}/complete", headers=auth(MANAGER), json={})
    assert r.status_code == 200 and r.json()["state"] == "done"       # no proof of its own
    step(session, case)
    nafath = _stages(api_client, case)["nafath"]
    assert nafath["status"] == "running"                               # the robot's reading
    assert [(p["kind"], p["state"]) for p in nafath["proof"]] == [("nafath_reading", "missing")]
    assert "request_documents" not in tasks(session, case)


def test_a_case_ended_by_the_closure_decision_shows_the_rest_as_not_applicable(
        api_client: TestClient, session: Session, case: Case) -> None:
    reply = advance(session, case, until="masar_clearance_reply")
    finish(session, reply)
    reply.outcome = "closure"
    session.commit()
    step(session, case)
    decision = tasks(session, case)["closure_decision"]
    assert _detail(api_client, case)["current_stage"] is None         # outside the stages
    decision.state, decision.outcome = "done", "cancel"
    session.commit()
    assert step(session, case).action == "closed"
    statuses = [s["status"] for s in _detail(api_client, case)["stages"]]
    assert statuses == ["done_with_proof"] * 2 + ["not_applicable"] * 10
    assert session.query(AuditLog).filter_by(action="case.archive").count() == 0


# --- v3 and v4 are unchanged ------------------------------------------------------------


def _plain_case(session: Session, branch: Branch, version: int) -> Case:
    if version == 4:
        masar_ready(session)
        renewal_version.set_version(session, T, "balady_renewal", 4, audit.CLI)
    session.add_all([
        Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="LIC-OLD",
              expiry_date=date(2027, 2, 1)),
        Asset(tenant_id=T, branch_id=branch.id, kind="civil_defense", number="CD-OLD",
              expiry_date=date(2027, 9, 1))])
    session.commit()
    [case] = open_due_cases(session, today=TODAY)
    return case


@pytest.mark.parametrize("version", [3, 4])
def test_v3_and_v4_cases_have_no_stages_and_close_without_proof(
        api_client: TestClient, session: Session, branch: Branch, grant,  # noqa: ANN001
        version: int) -> None:
    grant(MANAGER, "licensing_manager")
    case = _plain_case(session, branch, version)
    step(session, case)
    detail = _detail(api_client, case)
    assert detail["template_version"] == version
    assert (detail["stages"], detail["stage_total"], detail["stage"],
            detail["current_stage"]) == (None, None, None, None)
    assert {t["stage_no"] for t in detail["timeline"]} == {None}
    for _ in range(40):                       # every step marked done, no proof anywhere
        if step(session, case).action == "closed":
            break
        for task in tasks(session, case).values():
            if task.state not in ("done", "skipped"):
                task.state = "done"
                task.outcome = "no_closure" if task.step.outcomes else None
        session.commit()
    session.expire_all()
    assert case.state == "closed"
    actions = {a.action for a in session.query(AuditLog)}
    assert not actions & {"task.proof_missing", "case.archive"}


def test_a_v3_robot_result_is_accepted_as_before(session: Session, branch: Branch) -> None:
    """The proof values are demanded of a staged step's robot only."""
    from app.services import stage_gate, stage_proof
    v5_ready(session)                                       # robots exist; version stays 3
    case = _plain_case(session, branch, 3)
    step(session, case)
    task = tasks(session, case)["submit_renewal"]
    run = add_run(session, task, "submit_renewal", {"request_number": ""}, shot=False)
    assert stage_proof.result_problems(run, {"request_number": ""}) == []
    stage_gate.require(session, task, None)                 # never refuses a v3 step


# --- Scope: another tenant, another branch ----------------------------------------------


def test_another_tenants_v5_case_is_a_404(api_client: TestClient, session: Session,
                                          case: Case) -> None:
    session.add(Tenant(id="other", name="Other"))
    co = Company(tenant_id="other", name="Other Retail")
    session.add(co)
    session.flush()
    theirs = Branch(tenant_id="other", company_id=co.id, code="OTH-001", name="فرع آخر",
                    city="جدة")
    session.add(theirs)
    session.commit()
    other = open_v5_case(session, theirs, tid="other", number="LIC-OTH")
    task = advance(session, other, until="request_documents")
    assert api_client.get(f"/api/v1/cases/{other.id}", headers=auth(MANAGER)).status_code == 404
    listed = api_client.get("/api/v1/cases", headers=auth(MANAGER)).json()
    assert [c["id"] for c in listed] == [case.id]
    for path, body in ((f"/api/v1/tasks/{task.id}/complete", {}),
                       (f"/api/v1/tasks/{task.id}/portal-submission",
                        {"portal_request_no": "REQ-9", "document_id": 1,
                         "submitted_at": "2026-12-27T09:00:00Z"})):
        r = api_client.post(path, headers=auth(MANAGER), json=body)
        assert r.status_code == 404, (path, r.text)
    session.expire_all()
    assert task.state == "assigned"


def test_a_v5_case_outside_the_branch_scope_is_a_404(api_client: TestClient,
                                                     session: Session, case: Case,
                                                     grant) -> None:  # noqa: ANN001
    far = Branch(tenant_id=T, company_id=case.asset.branch.company_id, code="JED-001",
                 name="فرع جدة", city="جدة")
    session.add(far)
    session.commit()
    task = advance(session, case, until="request_documents")
    grant("near@deraah.test", "branch_officer", "branch", "RYD-001")
    grant("far@deraah.test", "branch_officer", "branch", "JED-001")
    near = api_client.get(f"/api/v1/cases/{case.id}", headers=auth("near@deraah.test"))
    assert near.status_code == 200 and near.json()["stage_total"] == 12
    assert api_client.get(f"/api/v1/cases/{case.id}",
                          headers=auth("far@deraah.test")).status_code == 404
    assert api_client.get("/api/v1/cases", headers=auth("far@deraah.test")).json() == []
    r = api_client.post(f"/api/v1/tasks/{task.id}/complete", headers=auth("far@deraah.test"),
                        json={})
    assert r.status_code in (403, 404), r.text
    session.expire_all()
    assert task.state == "assigned"
