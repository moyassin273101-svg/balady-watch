"""Portal Adapters: a new portal is one PortalAdapter, with no change to the core.

`SALAMA` below is defined only in this file. Registering it is enough for the platform to
know the asset kind, open its renewal cases, set up its portal account and robots, show
the run button, run its robots (mock), file the robot's PDF, read its certificates and
import it from Excel. The step engine (app.services.engine, the Temporal activity) walks
its case from step to step; `finish_step` stands in for the agent and the people.
"""
from collections.abc import Iterator
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.extractor import build_prompt
from app.models import Branch, Case, Company, PortalAccount, Region, RobotDefinition, Task
from app.portals import (
    AccountSpec,
    AdapterError,
    ExtractionSpec,
    PortalAdapter,
    RobotSpec,
    all_adapters,
    asset_kinds,
    register,
    unregister,
)
from app.portals.adapters.balady import ADAPTER as BALADY
from app.portals.registry import import_aliases
from app.services.cases import open_due_cases
from app.services.dashboard import LICENSE_TYPE_AR
from app.services.engine import step_case
from app.services.robot_registry import ensure_robot_setup
from app.services.storage import MemoryStorage, set_storage
from app.templates import DAY, StepDef, TemplateDef
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY, auth
from .test_cases import _asset

ADMIN = "admin@deraah.test"
OPERATOR = "salama.operator@deraah.test"

SALAMA = PortalAdapter(
    key="salama",
    name_ar="منصة سلامة",
    asset_kind="salama",
    asset_label_ar="سلامة",
    template=TemplateDef(
        kind="salama_renewal", asset_kind="salama", name="تجديد شهادة سلامة", version=1,
        steps=(
            StepDef(1, "check_requirements", "فحص المتطلبات", "agent_check",
                    check_strategy="dependencies"),
            # Same step key as Balady's: robots are matched per template, never by key alone.
            StepDef(2, "submit_renewal", "تقديم طلب التجديد على سلامة", "robot", sla_minutes=DAY),
            StepDef(3, "upload_receipt", "رفع إيصال الدفع", "human",
                    default_role="branch_officer", requires_evidence=True),
            StepDef(4, "download_license", "تنزيل الشهادة الجديدة", "robot"),
            StepDef(5, "close_case", "إغلاق الحالة", "agent_check", check_strategy="close"),
        )),
    account=AccountSpec("salama_main", "حساب سلامة الرئيسي", "BW_Portal_salama_main"),
    robots=(
        RobotSpec("salama_submit", "روبوت تقديم سلامة", "submit_renewal", "submit_renewal",
                  "Salama_Certificate"),
        RobotSpec("salama_download", "روبوت تنزيل شهادة سلامة", "download_license",
                  "download_license", "Salama_Certificate"),
    ),
    extraction=ExtractionSpec(
        document_name_ar="شهادة سلامة (الدفاع المدني)",
        hints_ar=("رقم الشهادة يبدأ بـ SLM.",),
        import_aliases=("سلامة", "شهادة سلامة"),
    ),
)


@pytest.fixture
def salama() -> Iterator[PortalAdapter]:
    register(SALAMA)
    yield SALAMA
    unregister(SALAMA.key)


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


# --- The registry -----------------------------------------------------------------------


def test_balady_is_the_first_adapter() -> None:
    assert [a.key for a in all_adapters()] == ["balady"]
    assert BALADY.problems() == []
    assert asset_kinds() == ["balady", "civil_defense", "commercial_register", "signboard",
                             "ad_board_permit", "work_permit_24h", "cleaning_contract",
                             "other"]


def test_registering_an_adapter_adds_its_kind_everywhere(salama: PortalAdapter) -> None:
    assert [a.key for a in all_adapters()] == ["balady", "salama"]
    assert "salama" in asset_kinds() and asset_kinds()[-1] == "other"
    assert LICENSE_TYPE_AR["salama"] == "سلامة"            # dashboard labels (frozen UI)
    assert import_aliases()["شهادة سلامة"] == "salama"      # Excel import type column
    prompt = build_prompt()                                  # certificate extraction
    assert "شهادة سلامة (الدفاع المدني) ← type = salama" in prompt and "SLM" in prompt
    types = prompt.split('"type": "', 1)[1].split('"', 1)[0].split(" | ")
    assert types == asset_kinds()


@pytest.mark.parametrize(("change", "problem"), [
    ({"robots": SALAMA.robots[:1]}, "robot step 'download_license' has no robot definition"),
    ({"robots": (*SALAMA.robots, RobotSpec("salama_pay", "x", "pay_fees", "submit_renewal",
                                           "P"))}, "unknown action 'pay_fees'"),
    ({"robots": (*SALAMA.robots, RobotSpec("salama_x", "x", "check_status", "upload_receipt",
                                           "P"))}, "step 'upload_receipt' is a human step"),
    ({"asset_kind": "balady"}, "renews 'salama', not 'balady'"),
    ({"extraction": ExtractionSpec("")}, "document_name_ar is empty"),
])
def test_invalid_adapters_are_refused(change: dict, problem: str) -> None:
    with pytest.raises(AdapterError, match=problem.replace("(", r"\(")):
        register(replace(SALAMA, **change))
    assert [a.key for a in all_adapters()] == ["balady"]


def test_an_adapter_cannot_take_another_ones_keys() -> None:
    clash = replace(SALAMA, account=AccountSpec("balady_main", "x", "y"))
    with pytest.raises(AdapterError, match="account 'balady_main' is also used by balady"):
        register(clash)


# --- A whole case on the new portal, through the API ------------------------------------------


def finish_step(session: Session, task: Task) -> None:
    """Stand-in for the agent's check or a person's answer: the step is done."""
    task.state = "done"
    session.commit()


def test_a_whole_case_runs_on_a_new_portal(api_client: TestClient, session: Session,
                                           salama: PortalAdapter, grant) -> None:
    co = Company(tenant_id=T, name="Demo")
    region = Region(tenant_id=T, code="central", name="الوسطى")
    session.add_all([co, region])
    session.flush()
    branch = Branch(tenant_id=T, company_id=co.id, code="RYD-001", name="فرع", region_id=region.id)
    session.add(branch)
    session.commit()
    _asset(session, branch.id, "salama", 30, number="SLM-778")
    _asset(session, branch.id, "balady", 20, number="BAL-1")
    grant(ADMIN, "admin")
    operator = grant(OPERATOR, "robot_operator").user_id

    # 1. The kind is known to the API.
    kinds = {k["key"]: k for k in api_client.get("/asset-kinds", headers=auth(ADMIN)).json()}
    assert kinds["salama"] == {"key": "salama", "label_ar": "سلامة", "portal": "salama",
                               "template_kind": "salama_renewal"}
    assert kinds["civil_defense"]["portal"] is None
    [item] = api_client.get("/assets", params={"kind": "salama"}, headers=auth(ADMIN)).json()
    assert item["number"] == "SLM-778"
    assert api_client.get("/assets", params={"kind": "nope"},
                          headers=auth(ADMIN)).status_code == 422

    # 2. The daily check opens its case on its template and sets up its account and robots.
    assert api_client.post("/check", headers=auth(ADMIN)).status_code == 200
    case = session.query(Case).join(Case.template).filter_by(kind="salama_renewal").one()
    assert case.asset.number == "SLM-778"
    account = session.query(PortalAccount).filter_by(key="salama_main").one()
    assert account.portal == "salama"
    assert {d.key for d in session.query(RobotDefinition).filter_by(account_key="salama_main")} \
        == {"salama_submit", "salama_download"}
    body = {"nafath_owner_user_id": None, "robot_operator_user_id": operator}
    assert api_client.put("/admin/portal-accounts/salama_main", json=body,
                          headers=auth(ADMIN)).status_code == 200

    # 3. The engine walks every step. Robot steps: the operator's button runs the robot.
    for step in sorted(case.template.steps, key=lambda s: s.seq):
        assert step_case(session, T, case.id).action in ("check", "wait")
        session.refresh(case)
        [task] = [t for t in case.tasks if t.step_id == step.id]
        if step.type != "robot":
            finish_step(session, task)
            continue
        detail = api_client.get(f"/cases/{case.id}", headers=auth(OPERATOR)).json()
        view = next(t for t in detail["timeline"] if t["id"] == task.id)
        robot = next(r for r in salama.robots if r.step_key == step.key)
        assert view["robot"]["key"] == robot.key and view["can_run_robot"] is True
        r = api_client.post(f"/tasks/{task.id}/robot-run", headers=auth(OPERATOR))
        assert r.status_code == 201, r.text
        assert r.json()["launch"]["process_name"] == "Salama_Certificate"
        session.refresh(task)
        assert task.state == "checking"            # the (mock) robot is done; agent_check next
        finish_step(session, task)

    assert step_case(session, T, case.id).action == "closed"
    session.refresh(case)

    # 4. Everything the case produced is visible on the case.
    detail = api_client.get(f"/cases/{case.id}", headers=auth(ADMIN)).json()
    assert detail["state"] == "closed" and detail["template_kind"] == "salama_renewal"
    assert [t["state"] for t in detail["timeline"]] == ["done"] * len(SALAMA.template.steps)
    assert [d["kind"] for d in detail["documents"]] == ["license_pdf"]
    runs = api_client.get(f"/cases/{case.id}/robot-runs", headers=auth(ADMIN)).json()
    assert [(x["robot"]["key"], x["status"], x["portal_account"]) for x in runs] == [
        ("salama_download", "done", "salama_main"), ("salama_submit", "done", "salama_main")]
    # Balady is untouched: its own case, its own account, no run.
    balady = session.query(Case).join(Case.template).filter_by(kind="balady_renewal").one()
    assert api_client.get(f"/cases/{balady.id}/robot-runs", headers=auth(ADMIN)).json() == []


def test_open_due_cases_ignores_kinds_without_an_adapter(session: Session, grant) -> None:
    co = Company(tenant_id=T, name="Demo")
    session.add(co)
    session.flush()
    branch = Branch(tenant_id=T, company_id=co.id, code="RYD-001", name="فرع")
    session.add(branch)
    session.commit()
    _asset(session, branch.id, "salama", 10)           # no adapter registered here
    assert open_due_cases(session, today=TODAY) == []
    assert ensure_robot_setup(session, T)[0].key == "balady_main"


def test_robot_setup_seeds_missing_robots_and_keeps_admin_edits(session: Session,
                                                                salama: PortalAdapter,
                                                                grant) -> None:
    """Definitions are admin-managed: the adapter seeds a robot only when it is missing and
    never overwrites an admin's edit (owner, 2026-12-08). The account's names still follow
    the adapter; its people do not."""
    operator = grant(OPERATOR, "robot_operator").user_id
    ensure_robot_setup(session, T)
    account = session.query(PortalAccount).filter_by(tenant_id=T, key="salama_main").one()
    account.robot_operator_user_id = operator
    d = session.query(RobotDefinition).filter_by(tenant_id=T, key="salama_submit").one()
    d.display_name_ar, d.provider, d.is_active = "اسم الأدمن", "uipath", False
    session.commit()
    changed = replace(SALAMA, account=replace(SALAMA.account, name_ar="سلامة - الحساب الجديد"),
                      robots=(replace(SALAMA.robots[0], process_name="Salama_v2",
                                      name_ar="اسم الكود"), SALAMA.robots[1]))
    unregister(SALAMA.key)
    register(changed)
    ensure_robot_setup(session, T)
    session.commit()
    session.refresh(account)
    session.refresh(d)
    assert account.display_name_ar == "سلامة - الحساب الجديد"
    assert account.robot_operator_user_id == operator
    assert (d.display_name_ar, d.uipath_process_name, d.provider, d.is_active) == (
        "اسم الأدمن", "Salama_Certificate", "uipath", False)


def test_a_robot_no_adapter_declares_stays_as_the_admin_left_it(session: Session,
                                                                 salama: PortalAdapter) -> None:
    ensure_robot_setup(session, T)
    session.commit()
    unregister(SALAMA.key)
    register(replace(SALAMA, robots=SALAMA.robots[:1],
                     template=replace(SALAMA.template, steps=SALAMA.template.steps[:3])))
    ensure_robot_setup(session, T)
    session.commit()
    active = {d.key: d.is_active for d in session.query(RobotDefinition).filter_by(tenant_id=T)}
    assert active["salama_submit"] is True and active["salama_download"] is True
