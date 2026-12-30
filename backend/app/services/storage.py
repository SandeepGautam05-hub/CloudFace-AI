from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from urllib.parse import quote

from app.config import settings
from app.security import generate_signed_url_token

logger = logging.getLogger(__name__)


class StorageBackend(ABC):
    @abstractmethod
    def save(self, storage_key: str, data: bytes, content_type: str = "image/jpeg") -> str:
        """Persist raw bytes under storage_key and return storage_key."""

    @abstractmethod
    def read(self, storage_key: str) -> bytes:
        """Read raw bytes from storage_key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete object if present."""

    @abstractmethod
    def get_signed_url(
        self,
        storage_key: str,
        *,
        download: bool = False,
        filename: str | None = None,
        expires_in: int | None = None,
    ) -> str:
        """Return a short-lived authorized preview or download URL."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        pass


class LocalStorageBackend(StorageBackend):
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @property
    def backend_name(self) -> str:
        return "local-signed"

    def _resolve(self, storage_key: str) -> Path:
        safe_rel = Path(storage_key.replace("\\", "/").lstrip("/"))
        target = (self.root / safe_rel).resolve()
        if not str(target).startswith(str(self.root)):
            raise ValueError("Invalid storage key path traversal attempt.")
        return target

    def save(self, storage_key: str, data: bytes, content_type: str = "image/jpeg") -> str:
        target = self._resolve(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return storage_key

    def read(self, storage_key: str) -> bytes:
        target = self._resolve(storage_key)
        if not target.exists():
            raise FileNotFoundError(f"Stored image not found: {storage_key}")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve(storage_key)
        if target.exists():
            target.unlink()

    def get_signed_url(
        self,
        storage_key: str,
        *,
        download: bool = False,
        filename: str | None = None,
        expires_in: int | None = None,
    ) -> str:
        sig, exp = generate_signed_url_token(storage_key, download=download, expires_in=expires_in)
        encoded_key = quote(storage_key, safe="/")
        dl = "1" if download else "0"
        url = f"/api/storage/signed/{encoded_key}?sig={sig}&exp={exp}&dl={dl}"
        if filename:
            url += f"&fn={quote(filename)}"
        return url


class S3StorageBackend(StorageBackend):
    def __init__(self) -> None:
        import boto3

        if not settings.AWS_S3_BUCKET:
            raise ValueError("AWS_S3_BUCKET must be set when STORAGE_BACKEND=s3")

        client_kwargs: dict[str, str] = {"region_name": settings.AWS_REGION}
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            client_kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
            client_kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY

        self.bucket = settings.AWS_S3_BUCKET
        self.client = boto3.client("s3", **client_kwargs)

    @property
    def backend_name(self) -> str:
        return "aws-s3"

    def save(self, storage_key: str, data: bytes, content_type: str = "image/jpeg") -> str:
        self.client.put_object(
            Bucket=self.bucket,
            Key=storage_key,
            Body=data,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
        return storage_key

    def read(self, storage_key: str) -> bytes:
        resp = self.client.get_object(Bucket=self.bucket, Key=storage_key)
        return resp["Body"].read()

    def delete(self, storage_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=storage_key)

    def get_signed_url(
        self,
        storage_key: str,
        *,
        download: bool = False,
        filename: str | None = None,
        expires_in: int | None = None,
    ) -> str:
        params: dict[str, str] = {"Bucket": self.bucket, "Key": storage_key}
        if download:
            safe_name = (filename or Path(storage_key).name).replace('"', "")
            params["ResponseContentDisposition"] = f'attachment; filename="{safe_name}"'
        return self.client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=expires_in or settings.SIGNED_URL_EXPIRE_SECONDS,
        )


_storage_instance: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage_instance
    if _storage_instance is None:
        if settings.STORAGE_BACKEND == "s3":
            logger.info("Initializing AWS S3 storage backend (bucket=%s)", settings.AWS_S3_BUCKET)
            _storage_instance = S3StorageBackend()
        else:
            logger.info("Initializing local signed storage backend at %s", settings.LOCAL_STORAGE_PATH)
            _storage_instance = LocalStorageBackend(settings.LOCAL_STORAGE_PATH)
    return _storage_instance
