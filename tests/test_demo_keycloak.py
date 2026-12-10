"""python cli.py demo-users (#51 note 2): the demo's people in the local Keycloak, through a
fake Keycloak Admin API (httpx.MockTransport, no network)."""
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from app.runtime import ProductionRefusedError
from app.services import demo_keycloak
from app.services.demo_keycloak import DemoUsersError, demo_people, ensure_demo_users

PASSWORD = "demo-pass-never-shown"
ADMIN_PASSWORD = "admin-pass-never-shown"
TOKEN = "admin-token-never-shown"
BASE = "http://127.0.0.1:8180"


class FakeKeycloak:
    """The Admin API calls demo-users makes, on an in-memory realm."""

    def __init__(self, users: list[str], realm: bool = True, login_status: int = 200) -> None:
        self.users = {u: {"id": f"id-{i}", "username": u} for i, u in enumerate(users)}
        self.realm, self.login_status = realm, login_status
        self.passwords: dict[str, str] = {}
        self.requests: list[str] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        self.requests.append(f"{method} {path}")
        if path == "/realms/master/protocol/openid-connect/token":
            return httpx.Response(self.login_status, json={"access_token": TOKEN})
        if request.headers.get("Authorization") != f"Bearer {TOKEN}":
            return httpx.Response(401)
        if path == "/admin/realms/deraah":
            return httpx.Response(200 if self.realm else 404, json={})
        if path == "/admin/realms/deraah/users" and method == "GET":
            name = request.url.params["username"]
            return httpx.Response(200, json=[u for n, u in self.users.items() if n == name])
        body: Any = json.loads(request.content) if request.content else None
        if path == "/admin/realms/deraah/users" and method == "POST":
            self.users[body["username"]] = {"id": f"id-{len(self.users)}", **body}
            self.passwords[body["username"]] = body["credentials"][0]["value"]
            return httpx.Response(201)
        by_id = {u["id"]: n for n, u in self.users.items()}
        parts = path.split("/")
        name = by_id[parts[5]]
        if path.endswith("/reset-password"):
            self.passwords[name] = body["value"]
        else:
            self.users[name].update(body)
        return httpx.Response(204)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handle))


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KC_DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("KC_ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("KEYCLOAK_URL", BASE)


def _people() -> list[str]:
    return [p["username"] for p in demo_people()]


def test_the_import_file_lists_every_demo_user() -> None:
    assert {"admin@deraah.test", "licensing.manager@deraah.test", "accountant@deraah.test",
            "officer.ryd001@deraah.test", "robot.operator@deraah.test"} <= set(_people())


def test_every_demo_user_has_a_first_and_last_name() -> None:
    """Keycloak 26's user profile requires both: a user without one is asked to update
    the profile and cannot sign in ("Account is not fully set up")."""
    missing = [p["username"] for p in demo_people()
               if not p["firstName"].strip() or not p["lastName"].strip()]
    assert missing == []


def test_missing_users_are_created_and_existing_ones_reset(env: None) -> None:
    kc = FakeKeycloak(["admin@deraah.test", "someone@company.example"])
    result = ensure_demo_users(kc.client())
    assert result.updated == ["admin@deraah.test"]
    assert sorted(result.created) == sorted(set(_people()) - {"admin@deraah.test"})
    for name in _people():
        user = kc.users[name]
        assert user["enabled"] and user["emailVerified"] and user["requiredActions"] == []
        assert kc.passwords[name] == PASSWORD
    assert "someone@company.example" not in kc.passwords          # never touched
    assert not any("id-1" in r for r in kc.requests)                 # its id never used


def test_running_it_twice_changes_nothing_more(env: None) -> None:
    kc = FakeKeycloak([])
    ensure_demo_users(kc.client())
    before = json.dumps(kc.users, sort_keys=True)
    again = ensure_demo_users(kc.client())
    assert again.created == [] and sorted(again.updated) == sorted(_people())
    assert json.dumps(kc.users, sort_keys=True) == before


def test_a_user_outside_the_demo_domain_in_the_file_is_skipped(env: None,
                                                                tmp_path: Path) -> None:
    realm = tmp_path / "realm.json"
    realm.write_text(json.dumps({"users": [{"username": "real@company.example"},
                                           {"username": "viewer@deraah.test"}]}))
    kc = FakeKeycloak([])
    assert ensure_demo_users(kc.client(), realm).created == ["viewer@deraah.test"]
    assert list(kc.users) == ["viewer@deraah.test"]


def test_production_is_refused_before_any_request(env: None,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    kc = FakeKeycloak([])
    with pytest.raises(ProductionRefusedError):
        ensure_demo_users(kc.client())
    assert kc.requests == []


@pytest.mark.parametrize("url", ["https://sso.deraah.com.sa", "http://10.0.0.5:8180",
                                 "http://keycloak:8080"])
def test_a_keycloak_off_this_machine_is_refused(env: None, monkeypatch: pytest.MonkeyPatch,
                                                url: str) -> None:
    monkeypatch.setenv("KEYCLOAK_URL", url)
    kc = FakeKeycloak([])
    with pytest.raises(DemoUsersError, match="محلي فقط"):
        ensure_demo_users(kc.client())
    assert kc.requests == []


def test_no_demo_password_no_change(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KC_DEMO_PASSWORD")
    kc = FakeKeycloak([])
    with pytest.raises(DemoUsersError, match="KC_DEMO_PASSWORD"):
        ensure_demo_users(kc.client())
    assert kc.requests == []


def test_errors_name_the_problem_without_a_secret(env: None) -> None:
    for kc, expected in ((FakeKeycloak([], login_status=401), "الحالة 401"),
                         (FakeKeycloak([], realm=False), "غير موجود")):
        with pytest.raises(DemoUsersError, match=expected) as e:
            ensure_demo_users(kc.client())
        assert not {PASSWORD, ADMIN_PASSWORD, TOKEN} & set(str(e.value).split())

    def down(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")
    with pytest.raises(DemoUsersError, match="تعذّر الاتصال") as e:
        ensure_demo_users(httpx.Client(transport=httpx.MockTransport(down)))
    assert e.value.__cause__ is None and e.value.__suppress_context__


def _cli(monkeypatch: pytest.MonkeyPatch, kc: FakeKeycloak, *args: str) -> Any:
    import cli
    monkeypatch.setattr("cli_demo.ensure_demo_users",
                        lambda: demo_keycloak.ensure_demo_users(kc.client()))
    return CliRunner().invoke(cli.cli, ["demo-users", *args])


def test_the_cli_needs_yes_and_never_prints_a_secret(env: None,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    kc = FakeKeycloak([])
    result = _cli(monkeypatch, kc)
    assert result.exit_code == 1 and kc.requests == [] and "--yes" in result.output
    result = _cli(monkeypatch, kc, "--yes")
    assert result.exit_code == 0, result.output
    assert "مستخدمو العرض جاهزون" in result.output
    for secret in (PASSWORD, ADMIN_PASSWORD, TOKEN):
        assert secret not in result.output


def test_the_cli_shows_a_refusal(env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KEYCLOAK_URL", "https://sso.deraah.com.sa")
    result = _cli(monkeypatch, FakeKeycloak([]), "--yes")
    assert result.exit_code == 1 and "محلي فقط" in result.output
