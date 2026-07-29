"""本地文件存储实现"""
import os
import shutil
from pathlib import Path
from backend.app.storage.base import AbstractFileStore


class LocalFileStore(AbstractFileStore):
    def __init__(self, root: str = "/data/files"):
        self.root = Path(root)

    def save(self, local_path: str, store_key: str) -> str:
        dest = self.root / store_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(local_path, dest)
        return str(dest)

    def get_path(self, store_key: str) -> Path | None:
        p = self.root / store_key
        return p if p.exists() else None

    def exists(self, store_key: str) -> bool:
        return (self.root / store_key).exists()

    def delete(self, store_key: str) -> bool:
        p = self.root / store_key
        if p.exists():
            p.unlink()
            return True
        return False

    def ensure_dir(self, store_key: str) -> Path:
        d = self.root / store_key
        d.mkdir(parents=True, exist_ok=True)
        return d
