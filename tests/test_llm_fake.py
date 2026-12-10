"""A missing LLM configuration never surfaces as a per-request 5xx: production refuses to
start without a provider, and LLM_PROVIDER=fake (local/test only) extracts offline."""
import socket
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agents.renewal.llm import LLMConfigError, build_model
from app.extractor import ExtractorError, extract
from app.extractor_fake import FAKE_RESULT
from app.llm_probe import check_provider
from app.llm_startup import LLMStartupError, check_llm_config
from app.models import Branch, Company, License
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import auth

ADMIN = "admin@deraah.test"


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch):
    """Set APP_ENV / LLM_PROVIDER / GEMINI_API_KEY (None = unset)."""
    def set_env(app_env: str | None, provider: str | None, key: str | None = None) -> None:
        for name, value in (("APP_ENV", app_env), ("LLM_PROVIDER", provider),
                            ("GEMINI_API_KEY", key)):
            if value is None:
                monkeypatch.delenv(name, raising=False)
            else:
                monkeypatch.setenv(name, value)
    return set_env


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """A connection off this machine fails the test (asyncio's own loopback pair is fine)."""
    connect, create = socket.socket.connect, socket.create_connection

    def _local(address: object) -> bool:
        return isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1", "localhost")

    def guarded_connect(sock: socket.socket, address: object) -> None:
        if not _local(address):
            raise AssertionError(f"network call attempted: {address}")
        connect(sock, address)

    def guarded_create(address: object, *args: object, **kwargs: object) -> socket.socket:
        if not _local(address):
            raise AssertionError(f"network call attempted: {address}")
        return create(address, *args, **kwargs)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create)


# --- startup ------------------------------------------------------------------------

@pytest.mark.parametrize("provider, key", [("gemini", None), (None, None), ("nope", "k")])
def test_production_refuses_to_start_without_a_usable_provider(env, provider, key) -> None:
    env("production", provider, key)
    with pytest.raises(LLMStartupError, match="APP_ENV=production"):
        check_llm_config()


def test_the_api_itself_does_not_start(env, monkeypatch: pytest.MonkeyPatch) -> None:
    env("production", "gemini")
    monkeypatch.setenv("WEB_ORIGINS", "https://watch.example")       # HTTPS check passes
    monkeypatch.setenv("RPA_CALLBACK_BASE_URL", "https://api.watch.example")
    import api.main as api_main
    # A Postgres engine as in production: on SQLite refuse_sqlite() (#56) would stop it first.
    monkeypatch.setattr(api_main, "engine",
                        SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    with pytest.raises(LLMStartupError, match="GEMINI_API_KEY"), TestClient(api_main.app):
        pass


def test_production_with_a_key_starts(env) -> None:
    env("production", "gemini", "configured-key")
    check_llm_config()


def test_development_without_a_key_still_starts(env) -> None:
    env("development", "gemini")
    check_llm_config()


@pytest.mark.parametrize("app_env", ["production", "staging", "prod"])
def test_the_fake_provider_is_refused_outside_local_and_test(env, app_env, tmp_path) -> None:
    env(app_env, "fake")
    with pytest.raises(LLMStartupError, match="LLM_PROVIDER=fake"):
        check_llm_config()
    cert = tmp_path / "cert.pdf"
    cert.write_bytes(b"%PDF-1.4 any")
    with pytest.raises(ExtractorError) as e:                # the call refuses too
        extract(str(cert))
    assert e.value.kind == "config"
    with pytest.raises(LLMConfigError, match="LLM_PROVIDER=fake"):   # and the agent's model
        build_model()


@pytest.mark.parametrize("app_env", [None, "development", "local", "test"])
def test_the_fake_provider_is_allowed_locally(env, app_env) -> None:
    env(app_env, "fake")
    check_llm_config()


# --- the offline extraction ----------------------------------------------------------

def test_the_fake_extraction_is_fixed_and_offline(env, no_network, tmp_path) -> None:
    env("test", "fake")
    cert = tmp_path / "cert.png"
    cert.write_bytes(b"\x89PNG anything")
    assert extract(str(cert)) == FAKE_RESULT
    assert check_provider().ok


def test_the_agent_gets_the_scripted_model_with_the_fake_provider(env, monkeypatch) -> None:
    env("test", "fake")
    monkeypatch.delenv("AGENT_MODEL", raising=False)
    assert build_model().model_name == "scripted"


@pytest.fixture
def client(api_client, grant, session):
    co = Company(tenant_id=T, name="Demo")
    session.add(co)
    session.flush()
    session.add(Branch(tenant_id=T, company_id=co.id, code="RYD-001", name="فرع العليا",
                       city="الرياض"))
    session.commit()
    grant(ADMIN, "admin")
    api_client.headers.update(auth(ADMIN))
    return api_client


def test_upload_with_the_fake_provider_creates_the_fixed_license(env, no_network, client,
                                                                session) -> None:
    env("test", "fake")
    r = client.post("/licenses/upload", data={"branch_code": "RYD-001"},
                    files={"file": ("cert.pdf", b"%PDF-1.4 any", "application/pdf")})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extracted"]["number"] == FAKE_RESULT["number"]
    assert body["license"]["type"] == "balady"
    assert body["license"]["expiry_date"] == FAKE_RESULT["expiry_date"]
    lic = session.query(License).filter_by(number="FAKE-0001").one()
    assert str(lic.issue_date) == FAKE_RESULT["issue_date"]
