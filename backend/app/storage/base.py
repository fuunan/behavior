"""文件存储抽象基类"""
from abc import ABC, abstractmethod
from pathlib import Path


class AbstractFileStore(ABC):
    @abstractmethod
    def save(self, local_path: str, store_key: str, *, replace: bool = False) -> str:
        """保存文件，返回存储路径"""
        ...

    @abstractmethod
    def get_path(self, store_key: str) -> Path | None:
        """获取文件本地路径"""
        ...

    @abstractmethod
    def exists(self, store_key: str) -> bool:
        ...

    @abstractmethod
    def delete(self, store_key: str) -> bool:
        ...

    @abstractmethod
    def ensure_dir(self, store_key: str) -> Path:
        ...
