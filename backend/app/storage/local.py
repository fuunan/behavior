"""本地文件存储实现"""
import hashlib
import mimetypes
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from backend.app.storage.base import AbstractFileStore


@dataclass(frozen=True)
class PublishToken:
    key: str
    final_path: Path
    temporary_path: Path | None
    sha256: str


class LocalFileStore(AbstractFileStore):
    def __init__(self, root: str = "/data/files"):
        self.root = Path(root).resolve()

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _is_reparse(path: Path) -> bool:
        if path.is_symlink() or os.path.islink(path):
            return True
        try:
            attributes = getattr(os.lstat(path), "st_file_attributes", 0)
        except OSError:
            return True  # A broken/uninspectable existing component is unsafe.
        return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))

    def _safe_path(self, store_key: str) -> Path:
        if not isinstance(store_key, str) or not store_key or "\\" in store_key:
            raise ValueError("invalid_storage_key")
        key_path = Path(store_key)
        if key_path.is_absolute() or store_key.startswith("//") or (len(store_key) >= 2 and store_key[1] == ":"):
            raise ValueError("invalid_storage_key")
        parts = store_key.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("invalid_storage_key")
        root = self.root.resolve()
        candidate = root.joinpath(*parts)
        current = root
        for part in parts:
            current = current / part
            if os.path.lexists(current) and self._is_reparse(current):
                raise ValueError("storage_escape")
        resolved_parent = candidate.parent.resolve()
        if resolved_parent != root and root not in resolved_parent.parents:
            raise ValueError("storage_escape")
        return candidate

    def save(self, local_path: str, store_key: str) -> str:
        dest = self._safe_path(store_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(local_path, dest)
        return str(dest)

    def get_path(self, store_key: str) -> Path | None:
        p = self._safe_path(store_key)
        return p if p.exists() else None

    def exists(self, store_key: str) -> bool:
        return self._safe_path(store_key).exists()

    def delete(self, store_key: str) -> bool:
        p = self._safe_path(store_key)
        if p.is_file():
            p.unlink()
            return True
        return False

    def ensure_dir(self, store_key: str) -> Path:
        d = self._safe_path(store_key)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def publish(self, source_path: str | Path, store_key: str, *, move_source: bool = False) -> tuple[PublishToken, dict[str, object]]:
        final_path = self._safe_path(store_key)
        final_path.parent.mkdir(parents=True, exist_ok=True)
        if os.path.lexists(final_path):
            raise FileExistsError("publish_failed")
        source = Path(source_path)
        if move_source:
            if not os.path.lexists(source) or self._is_reparse(source) or not source.is_file():
                raise ValueError("invalid_storage_key")
            if source.parent.resolve() != final_path.parent.resolve():
                raise ValueError("storage_escape")
            try:
                with source.open("r+b") as handle:
                    digest = hashlib.sha256(); size = 0
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk); size += len(chunk)
                    os.fsync(handle.fileno())
                os.replace(source, final_path)
                return PublishToken(store_key, final_path, None, digest.hexdigest()), {
                    "sha256": digest.hexdigest(), "byte_size": size,
                    "mime_type": mimetypes.guess_type(final_path.name)[0] or "application/octet-stream",
                }
            except Exception:
                raise
        fd, name = tempfile.mkstemp(prefix=f".{final_path.name}.", suffix=".tmp", dir=final_path.parent)
        temporary_path = Path(name)
        try:
            with os.fdopen(fd, "wb") as destination, source.open("rb") as source_handle:
                digest = hashlib.sha256()
                size = 0
                for chunk in iter(lambda: source_handle.read(1024 * 1024), b""):
                    destination.write(chunk); digest.update(chunk); size += len(chunk)
                destination.flush(); os.fsync(destination.fileno())
            os.replace(temporary_path, final_path)
            return PublishToken(store_key, final_path, None, digest.hexdigest()), {
                "sha256": digest.hexdigest(), "byte_size": size,
                "mime_type": mimetypes.guess_type(final_path.name)[0] or "application/octet-stream",
            }
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

    def compensate_publish(self, token: PublishToken) -> None:
        path = self._safe_path(token.key)
        if path != token.final_path:
            raise ValueError("compensation_failed")
        if path.is_file():
            digest = self._sha256(path)
            if digest != token.sha256:
                raise ValueError("compensation_failed")
            path.unlink()
        if token.temporary_path is not None and token.temporary_path.exists():
            token.temporary_path.unlink()
