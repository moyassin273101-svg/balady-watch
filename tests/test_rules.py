"""Tests for the pure rules engine (app/rules.py)."""
import pytest

from app import rules
from tests.conftest import TODAY


@pytest.mark.parametrize(
    ("days", "expected_level"),
    [
        (400, None),
        (91, None),
        (90, "info"),
        (61, "info"),
        (60, "warn"),
        (31, "warn"),
        (30, "escalate"),
        (8, "escalate"),
        (7, "critical"),
        (0, "critical"),
        (-1, "critical"),
    ],
)
def test_evaluate_day_thresholds(add_license, days, expected_level):
    lic = add_license("commercial_register", days)
    result = rules.evaluate(lic, TODAY)
    if expected_level is None:
        assert result is None
    else:
        assert result is not None
        assert result[0] == expected_level


def test_evaluate_message_includes_days_left(add_license):
    lic = add_license("balady", 45)
    level, msg = rules.evaluate(lic, TODAY)
    assert level == "warn"
    assert "متبقي 45 يوم" in msg


def test_evaluate_expired_message(add_license):
    lic = add_license("balady", -3)
    level, msg = rules.evaluate(lic, TODAY)
    assert level == "critical"
    assert "منتهي منذ 3 يوم" in msg


def test_dependencies_ignored_for_non_balady(add_license):
    lic = add_license("signboard", 20)
    assert rules.check_dependencies(lic) == []


def test_dependencies_missing_civil_defense(add_license):
    lic = add_license("balady", 20)
    issues = rules.check_dependencies(lic)
    assert issues == ["لا توجد شهادة دفاع مدني مسجلة لهذا الفرع"]


def test_dependencies_civil_defense_expires_before_balady(add_license):
    add_license("civil_defense", 10)
    lic = add_license("balady", 20)
    issues = rules.check_dependencies(lic)
    assert len(issues) == 1
    assert "تنتهي قبل ترخيص بلدي" in issues[0]


def test_dependencies_valid_civil_defense(add_license):
    add_license("civil_defense", 300)
    lic = add_license("balady", 20)
    assert rules.check_dependencies(lic) == []


def test_dependencies_same_expiry_is_ok(add_license):
    add_license("civil_defense", 20)
    lic = add_license("balady", 20)
    assert rules.check_dependencies(lic) == []
