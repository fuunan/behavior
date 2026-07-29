# -*- coding: utf-8 -*-
"""本地文件监听 — 监控 raw/ 目录，自动发现新视频"""
import os
import time
from PySide6.QtCore import QThread, Signal


class FileWatcher(QThread):
    """目录监控线程 — 检测新视频文件"""

    new_files_detected = Signal(list)  # 新文件路径列表

    def __init__(self, watch_dir: str, interval: float = 2.0):
        super().__init__()
        self.watch_dir = watch_dir
        self.interval = interval
        self._known_files = set()
        self._running = False

    def run(self):
        self._running = True
        if os.path.isdir(self.watch_dir):
            self._known_files = self._scan()

        while self._running:
            time.sleep(self.interval)
            current = self._scan()
            new = current - self._known_files
            if new:
                self.new_files_detected.emit(list(new))
            self._known_files = current

    def stop(self):
        self._running = False

    def _scan(self) -> set:
        try:
            return {
                os.path.join(self.watch_dir, f)
                for f in os.listdir(self.watch_dir)
                if f.lower().endswith(('.avi', '.mp4'))
            }
        except Exception:
            return set()
