# -*- coding: utf-8 -*-
"""BehaviorApp 单机桌面壳：自动启动本机 API 并加载 React 界面。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import sys
from urllib.error import URLError
from urllib.request import urlopen

from PySide6.QtCore import QProcess, QProcessEnvironment, QTimer, QUrl
from PySide6.QtGui import QAction
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QMainWindow, QMenu, QSystemTrayIcon,
)


class DesktopApp(QMainWindow):
    """无登录、只监听回环地址的 Windows 单机客户端。"""

    required_api_capabilities = {
        "folder_upload_v1",
        "graphical_calibration_frame_v1",
        "assigned_video_tracking_v1",
        # R2-A writes per-phase provenance.  An API without this capability
        # can render the current UI but cannot correctly resolve multi-phase
        # review videos, so it must not be reused by a newer desktop shell.
        "analysis_provenance_v1",
    }

    def __init__(self, api_url: str = "http://127.0.0.1:8000"):
        super().__init__()
        self.api_url = api_url.rstrip("/")
        self.project_root = Path(__file__).resolve().parents[1]
        self.api_process: QProcess | None = None
        self.health_attempts = 0
        self.health_timer: QTimer | None = None
        self.api_log_path = self.project_root / "data" / "logs" / "desktop-api.log"
        self.startup_error: str | None = None

        self.setWindowTitle("BehaviorApp")
        self.resize(1400, 900)
        self.setMinimumSize(1100, 720)

        self.webview = QWebEngineView()
        self.webview.page().profile().downloadRequested.connect(
            self._handle_download
        )
        self.webview.setHtml(
            "<html><body style='font-family:Segoe UI;display:grid;place-items:center;"
            "height:100vh;color:#4d626b;background:#f3f6f6'>"
            "<div><h2>BehaviorApp 正在启动</h2><p>正在准备本机分析服务…</p></div>"
            "</body></html>"
        )
        self.setCentralWidget(self.webview)
        self._setup_tray()

        if self._api_is_ready() and self._api_is_compatible():
            self._load_app()
        else:
            if self._api_is_ready():
                # 8000 端口可能残留着旧版 BehaviorApp。不要结束未知进程，
                # 改用新的回环端口启动与当前界面匹配的 API。
                self.api_url = (
                    f"http://127.0.0.1:{self._available_loopback_port()}"
                )
            elif not self._port_is_available(self._api_port()):
                self.api_url = (
                    f"http://127.0.0.1:{self._available_loopback_port()}"
                )
            self._start_api()
            self.health_timer = QTimer(self)
            self.health_timer.timeout.connect(self._wait_for_api)
            self.health_timer.start(350)

    def _api_is_ready(self) -> bool:
        try:
            with urlopen(f"{self.api_url}/health", timeout=0.35) as response:
                return response.status == 200
        except (URLError, TimeoutError, OSError):
            return False

    def _api_is_compatible(self) -> bool:
        try:
            with urlopen(f"{self.api_url}/health", timeout=0.5) as response:
                payload = json.loads(response.read().decode("utf-8"))
            capabilities = set(payload.get("capabilities") or [])
            return self.required_api_capabilities.issubset(capabilities)
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            return False

    @staticmethod
    def _port_is_available(port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
            candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                candidate.bind(("127.0.0.1", port))
            except OSError:
                return False
        return True

    def _api_port(self) -> int:
        try:
            return int(self.api_url.rsplit(":", 1)[-1])
        except (TypeError, ValueError):
            return 8000

    @staticmethod
    def _available_loopback_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
            candidate.bind(("127.0.0.1", 0))
            return int(candidate.getsockname()[1])

    def _start_api(self):
        self.api_process = QProcess(self)
        self.api_process.setWorkingDirectory(str(self.project_root))
        self.api_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.api_process.readyReadStandardError.connect(self._capture_api_stderr)
        self.api_process.readyReadStandardOutput.connect(self._capture_api_stdout)
        self.api_process.errorOccurred.connect(self._api_process_error)
        self.api_process.finished.connect(self._api_process_finished)
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("STANDALONE_MODE", "true")
        environment.insert("SERVICE_ROLE", "desktop-api")
        environment.insert("ML_RUNTIME", "disabled")
        self.api_process.setProcessEnvironment(environment)
        self.api_process.start(
            sys.executable,
            [
                "-m", "uvicorn", "backend.app.main:app",
                "--host", "127.0.0.1",
                "--port", self.api_url.rsplit(":", 1)[-1],
            ],
        )

    def _append_api_log(self, payload: bytes) -> None:
        if not payload:
            return
        with self.api_log_path.open("ab") as log_file:
            log_file.write(payload)

    def _capture_api_stderr(self) -> None:
        if self.api_process:
            self._append_api_log(bytes(self.api_process.readAllStandardError()))

    def _capture_api_stdout(self) -> None:
        if self.api_process:
            self._append_api_log(bytes(self.api_process.readAllStandardOutput()))

    def _api_process_error(self, _error) -> None:
        if self.api_process:
            self.startup_error = self.api_process.errorString()

    def _api_process_finished(self, exit_code: int, _exit_status) -> None:
        if self.health_timer and self.health_timer.isActive():
            self.startup_error = (
                self.startup_error
                or f"local API exited before readiness (code {exit_code})"
            )
            self._show_startup_error()

    def _show_startup_error(self) -> None:
        if self.health_timer:
            self.health_timer.stop()
        self.webview.setHtml(
            "<html><body style='font-family:Segoe UI;padding:40px'>"
            "<h2>BehaviorApp local service failed to start</h2>"
            f"<p>{self.startup_error or 'unknown startup error'}</p>"
            f"<p>Log: {self.api_log_path}</p>"
            "</body></html>"
        )

    def _wait_for_api(self):
        self.health_attempts += 1
        if self._api_is_ready():
            if self.health_timer:
                self.health_timer.stop()
            self._load_app()
        elif self.health_attempts >= 60:
            self.health_timer.stop()
            self.webview.setHtml(
                "<html><body style='font-family:Segoe UI;padding:40px'>"
                "<h2>本机服务启动失败</h2>"
                "<p>请查看应用日志，或确认 8000 端口未被其他程序占用。</p>"
                "</body></html>"
            )

    def _load_app(self):
        self.webview.setUrl(QUrl(self.api_url))

    def _handle_download(self, download):
        """Give Qt WebEngine downloads an explicit user-visible destination."""
        suggested_name = (
            download.suggestedFileName()
            or download.downloadFileName()
            or "mousetrack-export"
        )
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "保存 MouseTrack 导出文件",
            str(Path.home() / "Downloads" / suggested_name),
        )
        if not destination:
            download.cancel()
            return
        selected = Path(destination)
        download.setDownloadDirectory(str(selected.parent))
        download.setDownloadFileName(selected.name)
        download.accept()

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip("BehaviorApp · 本机运行")
        menu = QMenu()
        show_action = QAction("显示窗口", self)
        show_action.triggered.connect(self.show)
        menu.addAction(show_action)
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.show()
            self.activateWindow()

    def closeEvent(self, event):
        if hasattr(self, "tray") and self.tray.isVisible():
            self.hide()
            event.ignore()
        else:
            event.accept()

    def _quit(self):
        if hasattr(self, "tray"):
            self.tray.hide()
        if self.health_timer:
            self.health_timer.stop()
        if self.api_process and self.api_process.state() != QProcess.NotRunning:
            self.api_process.terminate()
            if not self.api_process.waitForFinished(2500):
                self.api_process.kill()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("BehaviorApp")
    app.setOrganizationName("BehaviorApp")
    api_url = os.environ.get("BEHAVAPP_API_URL", "http://127.0.0.1:8000")
    window = DesktopApp(api_url)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
