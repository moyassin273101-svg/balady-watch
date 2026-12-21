"""The adapter shape for several template versions and accounts (renewal v4 design §a, PR 3d):
`template_versions`, `extra_accounts`, `RobotSpec.account_key` and `mode`, the registry by
(kind, version), and `ensure_robot_setup` for robots on an account a tenant may not have.
SALAMA2 is defined only here; no shipped adapter uses the shape before template v4 (PR 4)."""
from collections.abc import Iterator
from dataclasses import replace

import pytest
from sqlalchemy.orm import Session

from app.models import PortalAccount, RobotDefinition
from app.portals import AccountSpec, AdapterError, PortalAdapter, RobotSpec, register, unregister
from app.portals.registry import template_def
from app.services.robot_definitions import adapter_for_account, definitions_by_step, robot_steps
from app.services.robot_registry import ensure_robot_setup
from app.templates import StepDef, TemplateDef
from app.tenancy import DEFAULT_TENANT_ID as T

from .test_portal_adapters import SALAMA

QUEUE = StepDef(1, "masar_open_request", "فتح طلب", "robot")
V2 = TemplateDef(kind="salama_renewal", asset_kind="salama", name="تجديد سلامة 2", version=2,
                 steps=(QUEUE, *(replace(s, seq=s.seq + 1) for s in SALAMA.template.steps)))
QUEUE_ACCOUNT = AccountSpec("salama_queue", "حساب الطابور", "BW_Portal_salama_queue",
                            portal="salama_queue")
QUEUE_ROBOT = RobotSpec("salama_queue_open", "روبوت الطابور", "masar_open_request",
                        "masar_open_request", "Salama_Queue", account_key="salama_queue",
                        mode="batch")
SALAMA2 = replace(SALAMA, template_versions=(V2,), extra_accounts=(QUEUE_ACCOUNT,),
                  robots=(*SALAMA.robots, QUEUE_ROBOT))


@pytest.fixture
def salama2() -> Iterator[PortalAdapter]:
    register(SALAMA2)
    yield SALAMA2
    unregister(SALAMA2.key)


def test_the_valid_shape_and_template_lookup(salama2: PortalAdapter) -> None:
    assert SALAMA2.problems() == []
    assert template_def("salama_renewal") is SALAMA.template          # the default version
    assert template_def("salama_renewal", 2) is V2
    assert template_def("salama_renewal", 9) is None
    assert SALAMA2.account_of(QUEUE_ROBOT) == "salama_queue"
    assert SALAMA2.account_of(SALAMA.robots[0]) == "salama_main"
    assert adapter_for_account("salama_queue", "salama_queue") == SALAMA2   # by its key
    assert adapter_for_account("salama", "salama_main") == SALAMA2


@pytest.mark.parametrize(("change", "problem"), [
    ({"template_versions": (replace(V2, version=1),)}, "repeats a version"),
    ({"template_versions": (replace(V2, kind="other_renewal"),)}, "must be another version"),
    ({"template_versions": (replace(V2, steps=(*V2.steps, QUEUE)),)}, "repeats a step key"),
    ({"extra_accounts": (QUEUE_ACCOUNT, QUEUE_ACCOUNT)}, "account keys repeat"),
    ({"robots": (*SALAMA.robots, replace(QUEUE_ROBOT, account_key="nowhere"))},
     "account 'nowhere' is not the adapter's"),
    ({"robots": (*SALAMA.robots, replace(QUEUE_ROBOT, mode="push"))}, "unknown mode 'push'"),
    ({"robots": SALAMA.robots}, "robot step 'masar_open_request' has no robot definition"),
    ({"template_versions": ()}, "no step 'masar_open_request' in the template"),
])
def test_invalid_versions_and_accounts_are_refused(change: dict, problem: str) -> None:
    with pytest.raises(AdapterError, match=problem):
        register(replace(SALAMA2, **change))


def test_two_adapters_cannot_share_a_kind_version_or_an_extra_account(
        salama2: PortalAdapter) -> None:
    twin = replace(SALAMA2, key="salama_b", asset_kind="salama_b", template_versions=(),
                   template=replace(V2, asset_kind="salama_b"), robots=(),
                   account=AccountSpec("salama_b", "x", "y"), extra_accounts=())
    with pytest.raises(AdapterError, match="template 'salama_renewal v2' is also used"):
        register(replace(twin, template=replace(twin.template, steps=SALAMA.template.steps[:1])))
    with pytest.raises(AdapterError, match="account 'salama_queue' is also used"):
        register(replace(twin, template=replace(twin.template, kind="salama_b_renewal",
                                                steps=SALAMA.template.steps[:1]),
                         extra_accounts=(QUEUE_ACCOUNT,)))


def test_robot_steps_cover_every_version_on_the_step_robots_account(
        salama2: PortalAdapter) -> None:
    steps = {(s["template_kind"], s["step_key"]): s for s in robot_steps()}
    assert steps[("salama_renewal", "masar_open_request")]["account_key"] == "salama_queue"
    assert steps[("salama_renewal", "submit_renewal")]["account_key"] == "salama_main"
    assert len([k for k in steps if k == ("salama_renewal", "submit_renewal")]) == 1


def test_setup_never_creates_the_extra_account_and_seeds_its_robot_once_it_exists(
        session: Session, salama2: PortalAdapter) -> None:
    ensure_robot_setup(session, T)
    keys = {a.key for a in session.query(PortalAccount).filter_by(tenant_id=T)}
    assert "salama_main" in keys and "salama_queue" not in keys
    assert session.query(RobotDefinition).filter_by(key="salama_queue_open").first() is None
    session.add(PortalAccount(tenant_id=T, key="salama_queue", portal="salama_queue",
                              display_name_ar="حساب الطابور", credential_asset="BW_q"))
    session.flush()
    ensure_robot_setup(session, T)
    robot = session.query(RobotDefinition).filter_by(key="salama_queue_open").one()
    assert (robot.account_key, robot.mode, robot.is_active) == ("salama_queue", "batch", True)
    assert set(definitions_by_step(session, T, "salama_renewal", 2)) == {
        "masar_open_request", "submit_renewal", "download_license"}
    assert "masar_open_request" not in definitions_by_step(session, T, "salama_renewal")
    assert "masar_open_request" not in definitions_by_step(session, T, "salama_renewal", 7)
