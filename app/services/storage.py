"""Object storage (S3 API; SeaweedFS locally) for robot screenshots and case documents.

`get_storage()` returns the configured store. Tests install an in-memory one with
`set_storage(MemoryStorage())`, so unit tests never call S3.
"""
import os
from typing import Any, Protocol

PRESIGNED_SECONDS = 15 * 60


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def url(self, key: str, seconds: int = PRESIGNED_SECONDS) -> str: ...


class S3Storage:
    """S3 via boto3, configured from S3_ENDPOINT / S3_BUCKET / S3_ACCESS_KEY / S3_SECRET_KEY."""

    def __init__(self) -> None:
        import boto3  # imported here: only the API process needs it
        self.bucket = os.getenv("S3_BUCKET", "documents")
        self.client: Any = boto3.client(
            "s3", endpoint_url=os.getenv("S3_ENDPOINT") or None,
            aws_access_key_id=os.getenv("S3_ACCESS_KEY") or None,
            aws_secret_access_key=os.getenv("S3_SECRET_KEY") or None,
            region_name=os.getenv("S3_REGION", "us-east-1"))

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data,
                               ContentType=content_type)

    def url(self, key: str, seconds: int = PRESIGNED_SECONDS) -> str:
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=seconds)


class MemoryStorage:
    """In-process store for tests and the offline demo."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    def url(self, key: str, seconds: int = PRESIGNED_SECONDS) -> str:
        return f"memory://{key}?expires={seconds}"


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
