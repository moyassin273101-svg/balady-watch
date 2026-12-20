"""Rule 5 (AGENTS.md "Security non-negotiables"): no password or token in plain text.

The platform stores no password at all (Keycloak owns them). Every token column holds a
SHA-256 hash: email links (notifications.token_hash), robot callbacks and the tab beacon
(robot_runs.callback_token_hash, launch_token_hash). The hash-only behaviour itself is tested
in test_robots.py (callback/launch tokens) and test_human_tasks_api.py (email links); this
file fails on a new column that would hold a secret in clear, and on a log line with the
demo password.
"""
import logging
import re

import pytest
from sqlalchemy import String

import app.models  # noqa: F401  (every table on the metadata)
from app.db import Base
from app.services import demo_keycloak
from tests.test_demo_keycloak import ADMIN_PASSWORD, PASSWORD, TOKEN, FakeKeycloak, _cli

SECRET_NAME = re.compile(r"password|passwd|secret|token|api_key|otp|credential", re.I)
# Columns about a secret that are not the secret: timestamps of the email link token, and the
# NAME of the UiPath Orchestrator credential asset (the portal password lives in Orchestrator).
NOT_A_SECRET = {("notifications", "token_expires_at"), ("notifications", "token_used_at"),
                ("portal_accounts", "credential_asset")}
HASHED = {("notifications", "token_hash"), ("robot_runs", "callback_token_hash"),
          ("robot_runs", "launch_token_hash"), ("robot_clients", "token_hash")}


def _secret_columns() -> set[tuple[str, str]]:
    return {(t.name, c.name) for t in Base.metadata.sorted_tables for c in t.columns
            if SECRET_NAME.search(c.name)} - NOT_A_SECRET


def test_every_secret_column_is_a_sha256_hash() -> None:
    found = _secret_columns()
    assert found == HASHED, ("A new column looks like it holds a secret: store only its "
                             f"SHA-256 (name it *_hash, String(64)). New: {found - HASHED}")
    for table, name in found:
        column = Base.metadata.tables[table].c[name]
        assert name.endswith("_hash") and isinstance(column.type, String)
        assert column.type.length == 64, (table, name)        # hex SHA-256, nothing longer


def test_no_table_stores_a_password() -> None:
    assert not [(t.name, c.name) for t in Base.metadata.sorted_tables for c in t.columns
                if re.search(r"pass", c.name, re.I)]


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KC_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("KC_ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("KEYCLOAK_URL", "http://127.0.0.1:8180")


def test_logs_never_carry_the_demo_password(env: None, monkeypatch: pytest.MonkeyPatch,
                                            caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        demo_keycloak.ensure_demo_users(FakeKeycloak(["admin@deraah.test"]).client())
        result = _cli(monkeypatch, FakeKeycloak([]), "--yes")
    assert result.exit_code == 0, result.output
    assert caplog.records, "nothing was logged: the check would prove nothing"
    for secret in (PASSWORD, ADMIN_PASSWORD, TOKEN):
        assert secret not in caplog.text
        assert secret not in result.output
