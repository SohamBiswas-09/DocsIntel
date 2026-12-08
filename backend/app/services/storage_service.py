"""Storage abstraction for safely persisting uploaded documents."""

import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from app.config.settings import Settings, get_settings
from app.core.exceptions import BadRequestError, NotFoundError


class StorageBackend(ABC):
    """Abstract interface for document file storage (local disk, S3, etc.)."""

    @abstractmethod
    def save(self, *, document_id: uuid.UUID, extension: str, data: bytes) -> str:
        """Persist raw bytes and return a relative storage key."""

    @abstractmethod
    def save_page_image(self, *, document_id: uuid.UUID, page_number: int, data: bytes) -> str:
        """Persist a rendered page PNG and return its relative storage key."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Read file contents by storage key."""

    @abstractmethod
    def resolve_path(self, storage_key: str) -> Path:
        """Resolve local filesystem path for a storage key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete a stored object if it exists."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Check whether the storage key exists."""


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage using UUID-only filenames to prevent path traversal."""

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.uploads_dir = self.base_dir / "uploads"
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        candidate = (self.base_dir / storage_key).resolve()
        if self.base_dir not in candidate.parents:
            raise BadRequestError("Invalid storage path")
        return candidate

    def save(self, *, document_id: uuid.UUID, extension: str, data: bytes) -> str:
        clean_ext = extension if extension.startswith(".") else f".{extension}"
        relative_key = f"uploads/{document_id}{clean_ext.lower()}"
        target = self._safe_resolve(relative_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return relative_key

    def save_page_image(self, *, document_id: uuid.UUID, page_number: int, data: bytes) -> str:
        relative_key = f"pages/{document_id}_p{page_number}.png"
        target = self._safe_resolve(relative_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return relative_key

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._safe_resolve(storage_key)
        if not target.is_file():
            raise NotFoundError("Stored document file was not found")
        return target.read_bytes()

    def resolve_path(self, storage_key: str) -> Path:
        target = self._safe_resolve(storage_key)
        if not target.is_file():
            raise NotFoundError("Stored document file was not found")
        return target

    def delete(self, storage_key: str) -> None:
        target = self._safe_resolve(storage_key)
        if target.is_file():
            target.unlink()

    def exists(self, storage_key: str) -> bool:
        target = self._safe_resolve(storage_key)
        return target.is_file()


def get_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """FastAPI dependency factory returning the configured storage backend."""
    cfg = settings or get_settings()
    return LocalStorageBackend(cfg.storage_dir)
