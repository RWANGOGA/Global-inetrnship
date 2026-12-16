"""Encrypted chat attachments, stored the way WhatsApp stores media.

Every file gets its own random 256-bit key and is encrypted with AES-GCM
before it leaves the API. Only the ciphertext goes to object storage
(Cloudflare R2 / S3 / any S3-compatible bucket); the database keeps the file's
key — itself encrypted ("wrapped") with the server key — plus the name, size
and who may open it. Someone holding only the bucket sees random bytes;
someone holding only the database has no files.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
from pathlib import Path
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_settings


class ObjectStorage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    """Folder on the server. For development and tests."""

    def __init__(self, root: str):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        safe = key.replace("/", "_").replace("\\", "_").replace("..", "_")
        return self.root / safe

    def put(self, key: str, data: bytes) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self._path(key).write_bytes(data)

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path.read_bytes()

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink()
        except FileNotFoundError:
            pass


class S3Storage:
    """Any S3-compatible bucket (Cloudflare R2, AWS S3, Backblaze B2, MinIO)."""

    def __init__(self, endpoint: str, bucket: str, access_key: str, secret_key: str, region: str = "auto"):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint or None,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region or "auto",
            config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
        )

    def put(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType="application/octet-stream")

    def get(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except self.client.exceptions.NoSuchKey as exc:
            raise FileNotFoundError(key) from exc

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


_storage: ObjectStorage | None = None


def get_storage() -> ObjectStorage:
    global _storage
    if _storage is None:
        s = get_settings()
        if s.chat_storage_bucket:
            _storage = S3Storage(s.chat_storage_endpoint, s.chat_storage_bucket, s.chat_storage_access_key,
                                 s.chat_storage_secret_key, s.chat_storage_region)
        else:
            _storage = LocalStorage(os.getenv("CHAT_LOCAL_DIR") or s.chat_local_dir)
    return _storage


def set_storage(storage: ObjectStorage | None) -> None:
    """Tests swap the storage."""
    global _storage
    _storage = storage


def storage_kind() -> str:
    return "object storage" if get_settings().chat_storage_bucket else "local folder"


# ---------- encryption ----------

def _master_key() -> bytes:
    s = get_settings()
    if s.chat_files_key:
        key = base64.b64decode(s.chat_files_key)
        if len(key) != 32:
            raise ValueError("CHAT_FILES_KEY must be 32 bytes, base64-encoded")
        return key
    return HKDF(algorithm=SHA256(), length=32, salt=b"brighterworks-chat-files", info=b"wrap-v1").derive(
        s.effective_secret_key.encode()
    )


def encrypt(data: bytes) -> tuple[bytes, str]:
    """-> (ciphertext for storage, wrapped file key for the database)."""
    file_key = AESGCM.generate_key(bit_length=256)
    nonce = secrets.token_bytes(12)
    blob = nonce + AESGCM(file_key).encrypt(nonce, data, None)
    wrap_nonce = secrets.token_bytes(12)
    wrapped = wrap_nonce + AESGCM(_master_key()).encrypt(wrap_nonce, file_key, b"chat-file-key")
    return blob, base64.b64encode(wrapped).decode()


def decrypt(blob: bytes, wrapped_key: str) -> bytes:
    wrapped = base64.b64decode(wrapped_key)
    file_key = AESGCM(_master_key()).decrypt(wrapped[:12], wrapped[12:], b"chat-file-key")
    return AESGCM(file_key).decrypt(blob[:12], blob[12:], None)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
