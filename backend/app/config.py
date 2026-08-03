"""应用配置 — pydantic-settings"""
import os
import sys
from pathlib import Path

from pydantic_settings import BaseSettings
from functools import lru_cache


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resource_root() -> Path:
    """Return read-only application resources for source and frozen builds."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root).resolve()
    return Path(os.environ.get("BEHAVIORAPP_RESOURCE_ROOT", PROJECT_ROOT)).resolve()


def user_data_root() -> Path:
    """Return the writable application root used by the desktop build."""
    configured = os.environ.get("BEHAVIORAPP_DATA_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return (Path(local_app_data) / "MouseTrack").resolve()
        return (Path.home() / "AppData" / "Local" / "MouseTrack").resolve()
    return PROJECT_ROOT.resolve()


def ensure_runtime_directories(settings: "Settings") -> None:
    """Create missing writable directories without changing database schema."""
    if settings.database_url.startswith("sqlite"):
        database_path = settings.database_url.rsplit("///", 1)[-1]
        if database_path and database_path != ":memory:":
            Path(database_path).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )
    for value in (
        settings.file_storage_root,
        settings.raw_library_root,
        settings.local_project_root,
    ):
        Path(value).expanduser().resolve().mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    # 数据库
    database_url: str = "sqlite:///./data/behaviorapp.db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    secret_key: str = "dev-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours

    # 文件存储
    file_storage_root: str = "./data/files"
    # 原始录像随整个 MouseTrack 数据目录迁移；数据库只保存相对此目录的 storage_key。
    raw_library_root: str = str(PROJECT_ROOT / "raw")

    # 应用
    app_name: str = "MouseTrack"
    debug: bool = True
    standalone_mode: bool = True
    local_user_email: str = "local@behaviorapp"
    local_project_root: str = "./data/projects"
    service_role: str = "api"
    ml_runtime: str = "disabled"
    api_port: int = 8000
    # 计算后端策略：auto 自动探测；cpu_opencv 强制 CPU；cuda_opencv 要求 GPU。
    compute_backend: str = "auto"
    gpu_worker_enabled: bool = True

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
