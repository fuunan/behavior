"""为 SDK/真实视频端到端测试启动隔离的本机服务。"""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="session", autouse=True)
def live_behaviorapp_server(tmp_path_factory):
    port = _free_port()
    root = PROJECT_ROOT
    runtime = tmp_path_factory.mktemp("behaviorapp-e2e")
    url = f"http://127.0.0.1:{port}"
    os.environ["BEHAVAPP_URL"] = url
    os.environ["BEHAVAPP_E2E_RUNTIME"] = str(runtime)

    environment = os.environ.copy()
    environment.update({
        "DATABASE_URL": f"sqlite+aiosqlite:///{runtime / 'e2e.db'}",
        "FILE_STORAGE_ROOT": str(runtime / "files"),
        "STANDALONE_MODE": "true",
        "DEBUG": "false",
        "COMPUTE_BACKEND": "cpu_opencv",
        "GPU_WORKER_ENABLED": "false",
        "ML_RUNTIME": "disabled",
    })
    from backend.app.database_migrations import upgrade_database

    upgrade_database(environment["DATABASE_URL"])
    process = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "backend.app.main:app",
            "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning",
        ],
        cwd=str(root),
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"E2E 服务启动失败，退出码 {process.returncode}")
        try:
            with opener.open(f"{url}/health", timeout=0.5) as response:
                if response.status == 200:
                    break
        except OSError:
            time.sleep(0.15)
    else:
        process.terminate()
        raise RuntimeError("E2E 服务在 30 秒内未就绪")

    yield url

    process.terminate()
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)
