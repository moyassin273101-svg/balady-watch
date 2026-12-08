"""S3 storage fails closed (CWE-1188): no explicit endpoint and keys, no store; never AWS by
default, never the machine's AWS credentials. Building a boto3 client does not call the
network."""
from collections.abc import Iterator
from pathlib import Path

import boto3
import pytest

from app.services import storage
from app.services.storage import S3Storage, StorageConfigError, get_storage, set_storage

S3_VARS = ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_ALLOW_AWS", "S3_BUCKET",
           "S3_REGION")


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[pytest.MonkeyPatch]:
    """No S3_* settings, and a machine full of AWS credentials that must never be used."""
    for name in S3_VARS:
        monkeypatch.delenv(name, raising=False)
    creds = tmp_path / "credentials"
    creds.write_text("[default]\naws_access_key_id = AKIAFROMFILE\n"
                     "aws_secret_access_key = file-secret\n", encoding="utf-8")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIAMACHINE")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "machine-secret")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "machine-token")
    monkeypatch.setenv("AWS_PROFILE", "missing-profile")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(creds))
    monkeypatch.setenv("AWS_ENDPOINT_URL", "http://elsewhere.example:9000")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-3")
    set_storage(None)
    yield monkeypatch
    set_storage(None)


def _local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("S3_ENDPOINT", "http://127.0.0.1:8333")
    monkeypatch.setenv("S3_ACCESS_KEY", "local-key")
    monkeypatch.setenv("S3_SECRET_KEY", "local-secret")


def _no_boto3(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("boto3 must not be called without a complete S3 setup")
    monkeypatch.setattr(boto3.session, "Session", refuse)
    monkeypatch.setattr(boto3, "client", refuse)


@pytest.mark.parametrize("missing", ["S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"])
def test_a_missing_setting_refuses_the_store(env: pytest.MonkeyPatch, missing: str) -> None:
    _local(env)
    env.delenv(missing)
    _no_boto3(env)
    with pytest.raises(StorageConfigError, match=missing):
        S3Storage()


def test_a_blank_setting_counts_as_missing(env: pytest.MonkeyPatch) -> None:
    _local(env)
    env.setenv("S3_SECRET_KEY", "   ")
    _no_boto3(env)
    with pytest.raises(StorageConfigError, match="S3_SECRET_KEY"):
        S3Storage()


def test_no_setting_at_all_never_falls_back_to_the_machine(env: pytest.MonkeyPatch) -> None:
    """Every AWS_* variable and a credentials file are present: still refused, in Arabic,
    naming all three settings."""
    _no_boto3(env)
    with pytest.raises(StorageConfigError) as caught:
        get_storage()
    message = str(caught.value)
    assert "غير مكتمل" in message and "S3_ALLOW_AWS=true" in message
    assert all(name in message for name in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"))
    assert storage._storage is None            # the next use checks again


def test_the_client_uses_only_the_s3_settings(env: pytest.MonkeyPatch) -> None:
    _local(env)
    env.setenv("S3_REGION", "me-central-1")
    client = S3Storage().client
    credentials = client._request_signer._credentials
    assert client.meta.endpoint_url == "http://127.0.0.1:8333"   # not AWS_ENDPOINT_URL
    assert client.meta.region_name == "me-central-1"             # not AWS_DEFAULT_REGION
    assert credentials.access_key == "local-key"                 # not AWS_* nor the file
    assert credentials.secret_key == "local-secret"
    assert credentials.token is None                             # not AWS_SESSION_TOKEN


def test_aws_needs_the_explicit_switch(env: pytest.MonkeyPatch) -> None:
    _local(env)
    env.delenv("S3_ENDPOINT")
    env.setenv("S3_ALLOW_AWS", "false")
    with pytest.raises(StorageConfigError, match="S3_ENDPOINT"):
        S3Storage()
    env.setenv("S3_ALLOW_AWS", "true")
    client = S3Storage().client
    assert client.meta.endpoint_url == "https://s3.amazonaws.com"    # AWS itself
    assert client._request_signer._credentials.access_key == "local-key"


def test_aws_still_needs_the_keys(env: pytest.MonkeyPatch) -> None:
    env.setenv("S3_ALLOW_AWS", "true")
    _no_boto3(env)
    with pytest.raises(StorageConfigError, match="S3_ACCESS_KEY"):
        S3Storage()


@pytest.mark.parametrize("value", ["1", "yes", "TRUE ", "on", ""])
def test_only_the_word_true_allows_aws(env: pytest.MonkeyPatch, value: str) -> None:
    _local(env)
    env.delenv("S3_ENDPOINT")
    env.setenv("S3_ALLOW_AWS", value)
    if value.strip().lower() == "true":
        assert S3Storage().client.meta.endpoint_url == "https://s3.amazonaws.com"
    else:
        with pytest.raises(StorageConfigError, match="S3_ENDPOINT"):
            S3Storage()
