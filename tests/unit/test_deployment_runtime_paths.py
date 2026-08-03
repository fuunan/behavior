"""Deployment runtime path boundary tests."""

from pathlib import Path
import sys

from backend.app.config import Settings, ensure_runtime_directories, user_data_root


def test_configured_user_data_root_is_used(monkeypatch, tmp_path):
    configured = tmp_path / "MouseTrack"
    monkeypatch.setenv("BEHAVIORAPP_DATA_ROOT", str(configured))

    assert user_data_root() == configured.resolve()


def test_frozen_user_data_root_uses_local_app_data(monkeypatch, tmp_path):
    local_app_data = tmp_path / "LocalAppData"
    monkeypatch.delenv("BEHAVIORAPP_DATA_ROOT", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    assert user_data_root() == (local_app_data / "MouseTrack").resolve()


def test_startup_creates_writable_directories_without_migration(tmp_path):
    database = tmp_path / "data" / "behaviorapp.db"
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{database.as_posix()}",
        file_storage_root=str(tmp_path / "files"),
        raw_library_root=str(tmp_path / "raw"),
        local_project_root=str(tmp_path / "projects"),
    )

    ensure_runtime_directories(settings)

    assert database.parent.is_dir()
    assert Path(settings.file_storage_root).is_dir()
    assert Path(settings.raw_library_root).is_dir()
    assert Path(settings.local_project_root).is_dir()
    assert not database.exists()
