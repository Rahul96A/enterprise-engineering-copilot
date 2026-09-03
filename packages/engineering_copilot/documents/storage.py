"""S3-compatible object storage with local filesystem fallback."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from engineering_copilot.config import get_settings
from engineering_copilot.shared.time import utcnow


class ObjectStore(ABC):
    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str) -> str: ...

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def signed_url(self, key: str, *, expires: int | None = None, download_name: str | None = None) -> str: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...


class LocalObjectStore(ObjectStore):
    def __init__(self, root: str | None = None) -> None:
        settings = get_settings()
        self.root = Path(root or settings.local_storage_path)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Prevent path traversal
        safe = key.replace("..", "").lstrip("/").replace("\\", "/")
        path = (self.root / safe).resolve()
        if not str(path).startswith(str(self.root.resolve())):
            raise ValueError("Invalid storage key")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        meta = path.with_suffix(path.suffix + ".meta")
        meta.write_text(content_type, encoding="utf-8")
        return key

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def signed_url(self, key: str, *, expires: int | None = None, download_name: str | None = None) -> str:
        # Local adapter: API streams the file; this is a relative download path, not a secret.
        ttl = expires or get_settings().signed_url_ttl_seconds
        return f"/api/v1/documents/files/{key}?ttl={ttl}"

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


class S3ObjectStore(ObjectStore):
    def __init__(self) -> None:
        import boto3
        from botocore.config import Config as BotoConfig

        s = get_settings()
        self.bucket = s.object_storage_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=s.object_storage_endpoint or None,
            aws_access_key_id=s.object_storage_access_key,
            aws_secret_access_key=s.object_storage_secret_key,
            region_name=s.object_storage_region,
            use_ssl=s.object_storage_use_ssl,
            config=BotoConfig(signature_version="s3v4"),
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except Exception:
            try:
                self._client.create_bucket(Bucket=self.bucket)
            except Exception:
                pass

    def put(self, key: str, data: bytes, content_type: str) -> str:
        self._client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        return key

    def get(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=self.bucket, Key=key)
        return resp["Body"].read()

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket, Key=key)

    def signed_url(self, key: str, *, expires: int | None = None, download_name: str | None = None) -> str:
        ttl = expires or get_settings().signed_url_ttl_seconds
        params = {"Bucket": self.bucket, "Key": key}
        if download_name:
            params["ResponseContentDisposition"] = f'attachment; filename="{download_name}"'
        return self._client.generate_presigned_url("get_object", Params=params, ExpiresIn=ttl)

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False


_store: ObjectStore | None = None


def get_object_store() -> ObjectStore:
    global _store
    if _store is None:
        s = get_settings()
        if s.object_storage_provider == "local" or s.app_env == "test":
            _store = LocalObjectStore()
        else:
            try:
                _store = S3ObjectStore()
            except Exception:
                _store = LocalObjectStore()
    return _store


def reset_object_store() -> None:
    global _store
    _store = None


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def storage_key_for(*, organization_id: UUID, document_id: UUID, revision_id: UUID, filename: str) -> str:
    safe_name = Path(filename).name.replace("..", "")
    return f"org/{organization_id}/docs/{document_id}/rev/{revision_id}/{safe_name}"


def read_stream(file: BinaryIO) -> bytes:
    return file.read()
