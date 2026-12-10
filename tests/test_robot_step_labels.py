"""The live panel shows each robot step in Arabic (#51 note 6: "open_portal", "login_done"
were shown to people): every contract step has an Arabic label, and the API serves it as
name_ar next to the contract's name."""
import re

from orchestrator.contract import STEP_NAMES_AR, STEPS


def test_every_contract_step_has_an_arabic_label() -> None:
    assert set(STEP_NAMES_AR) == {s.name for s in STEPS}
    for name, label in STEP_NAMES_AR.items():
        assert re.search(r"[ء-ي]", label) and not re.search(r"[A-Za-z_]", label), name
