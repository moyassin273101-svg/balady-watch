"""Object storage (S3 API; SeaweedFS locally) for robot screenshots and case documents.

`get_storage()` returns the configured store. Tests install an in-memory one with
`set_storage(MemoryStorage())`, so unit tests never call S3.

Fail closed: S3 needs an explicit endpoint and keys (S3_ENDPOINT / S3_ACCESS_KEY /
S3_SECRET_KEY). A missing one refuses to start the store; it never falls back to AWS or to
the machine's AWS credentials (~/.aws, AWS_* variables). Real AWS only with S3_ALLOW_AWS=true
(the endpoint may then be empty; the keys are still required).
"""
import os
from dataclasses import dataclass
from typing import Any, Protocol

PRESIGNED_SECONDS = 15 * 60


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def url(self, key: str, seconds: int = PRESIGNED_SECONDS) -> str: ...
    def delete(self, key: str) -> None: ...


class StorageConfigError(RuntimeError):
    """The S3 settings are incomplete (Arabic message naming the missing variables)."""


@dataclass(frozen=True)
class S3Config:
    endpoint: str | None          # None only with S3_ALLOW_AWS=true (AWS's own endpoint)
    access_key: str
    secret_key: str
    bucket: str
    region: str


def s3_config() -> S3Config:
    """The S3 settings from S3_* only, or StorageConfigError. Never reads AWS_*."""
    env = {name: os.getenv(name, "").strip()
           for name in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY")}
    allow_aws = os.getenv("S3_ALLOW_AWS", "").strip().lower() == "true"
    missing = [name for name, value in env.items()
               if not value and not (name == "S3_ENDPOINT" and allow_aws)]
    if missing:
        raise StorageConfigError(
            "إعداد التخزين (S3) غير مكتمل؛ المتغيرات الناقصة: " + "، ".join(missing)
            + ". اضبطها في ملف .env (القيم المحلية في .env.example)، ولا يُستخدم AWS إلا بضبط "
            "S3_ALLOW_AWS=true صراحةً.")
    return S3Config(endpoint=env["S3_ENDPOINT"] or None, access_key=env["S3_ACCESS_KEY"],
                    secret_key=env["S3_SECRET_KEY"],
                    bucket=os.getenv("S3_BUCKET", "").strip() or "documents",
                    region=os.getenv("S3_REGION", "").strip() or "us-east-1")


def s3_client(config: S3Config) -> Any:
    """A boto3 S3 client from `config` alone: the explicit keys, endpoint and region, with
    the shared AWS config/credentials files and AWS_ENDPOINT_URL* ignored."""
    import boto3  # imported here: only the processes that store files need it
    import botocore.session
    from botocore.config import Config

    # botocore's own (misspelt) name, not a public API: an upgrade that renames it fails
    # tests/test_storage.py::test_the_client_uses_only_the_s3_settings, not silently.
    from botocore.configprovider import BOTOCORE_DEFAUT_SESSION_VARIABLES as DEFAULTS
    # Every botocore setting without its AWS_* environment variable, and no shared files.
    no_env = {name: (key, None, default, convert)
              for name, (key, _env, default, convert) in DEFAULTS.items()}
    core = botocore.session.Session(session_vars=no_env)
    core.set_config_variable("config_file", os.devnull)        # not ~/.aws/config
    core.set_config_variable("credentials_file", os.devnull)   # not ~/.aws/credentials
    session = boto3.session.Session(
        botocore_session=core, aws_access_key_id=config.access_key,
        aws_secret_access_key=config.secret_key, region_name=config.region)
    return session.client("s3", endpoint_url=config.endpoint,
                          config=Config(ignore_configured_endpoint_urls=True))


class S3Storage:
    """S3 via boto3 from S3_ENDPOINT / S3_BUCKET / S3_ACCESS_KEY / S3_SECRET_KEY (fail
    closed: see the module docstring)."""

    def __init__(self) -> None:
        config = s3_config()
        self.bucket = config.bucket
        self.client: Any = s3_client(config)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data,
                               ContentType=content_type)

    def url(self, key: str, seconds: int = PRESIGNED_SECONDS) -> str:
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=seconds)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


class MemoryStorage:
    """In-process store for tests and the offline demo."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def url(self, key: str, seconds: int = PRESIGNED_SECONDS) -> str:
        return f"memory://{key}?expires={seconds}"

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = S3Storage()
    return _storage


def set_storage(storage: Storage | None) -> None:
    """Install a store (tests); None goes back to S3 on next use."""
    global _storage
    _storage = storage
