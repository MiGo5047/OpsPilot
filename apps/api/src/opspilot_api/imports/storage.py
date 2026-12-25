"""Object storage behind one small interface. Production uses the S3 API."""

from functools import lru_cache
from pathlib import Path
from typing import Protocol

import anyio

from opspilot_api.core.config import get_settings


class ObjectStorage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def get(self, key: str) -> bytes: ...


class S3Storage:
    def __init__(self, bucket: str, endpoint_url: str | None, region: str) -> None:
        import boto3

        self._bucket = bucket
        self._client = boto3.client("s3", endpoint_url=endpoint_url, region_name=region)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        await anyio.to_thread.run_sync(
            lambda: self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )
        )

    async def get(self, key: str) -> bytes:
        def _get() -> bytes:
            body: bytes = self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
            return body

        return await anyio.to_thread.run_sync(_get)


class LocalStorage:
    """Filesystem stand-in for local development only."""

    def __init__(self, root: str) -> None:
        self._root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        p = (self._root / key).resolve()
        if not p.is_relative_to(self._root):
            raise ValueError("Invalid storage key")
        return p

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        await anyio.Path(p.parent).mkdir(parents=True, exist_ok=True)
        await anyio.Path(p).write_bytes(data)

    async def get(self, key: str) -> bytes:
        return await anyio.Path(self._path(key)).read_bytes()


@lru_cache
def get_storage() -> ObjectStorage:
    s = get_settings()
    if s.storage_backend == "s3":
        return S3Storage(s.s3_bucket, s.s3_endpoint_url, s.s3_region)
    return LocalStorage(s.local_storage_path)
