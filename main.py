"""MouseTrack standalone desktop and embedded API entry point."""

import os
import sys
from pathlib import Path


def prepare_frozen_dll_search_path() -> None:
    """Make Qt's bundled DLL directories explicit before importing PySide6."""
    if not getattr(sys, "frozen", False):
        return
    root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    qt_root = root / "PySide6"
    for directory in (root, qt_root):
        if directory.is_dir():
            os.add_dll_directory(str(directory))
    os.environ["PATH"] = os.pathsep.join(
        [str(qt_root), str(root), os.environ.get("PATH", "")]
    )


def run_api_child() -> None:
    import uvicorn

    from backend.app.config import ensure_runtime_directories, get_settings
    from backend.app.database_migrations import inspect_database, upgrade_database

    settings = get_settings()
    ensure_runtime_directories(settings)
    database_status = inspect_database(settings.database_url)
    if database_status.state == "empty":
        # First install only: existing databases still require an explicit
        # revision-compatible migration and are never changed implicitly.
        upgrade_database(settings.database_url)

    from backend.app.main import app

    port_index = sys.argv.index("--port") + 1
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[port_index]))


if __name__ == "__main__":
    if "--api-child" in sys.argv:
        run_api_child()
    else:
        prepare_frozen_dll_search_path()
        from desktop.app import main

        main()
