# -*- coding: utf-8 -*-
"""操作面板 — QDockWidget 容器"""
from PySide6.QtWidgets import QWidget, QStackedWidget, QVBoxLayout, QLabel
from PySide6.QtCore import Qt


class OperationPanel(QWidget):
    """底栏操作面板，含 QStackedWidget 切换 5 页"""

    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        self._project_dir = ""
        self._selected_mice = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self._stack = QStackedWidget()

        # 5 个占位页（后续填充）
        self._panels = {}
        for name in ["split", "track", "analyze", "calibrate", "result"]:
            placeholder = QLabel(f"{name} 面板 — 待实现")
            placeholder.setAlignment(Qt.AlignCenter)
            placeholder.setMinimumHeight(120)
            placeholder.setStyleSheet("color:#999; font-size:14px; background:#f5f5f5;")
            self._stack.addWidget(placeholder)
            self._panels[name] = placeholder

        layout.addWidget(self._stack)

    def show_panel(self, name):
        """切换到指定面板"""
        idx_map = {"split": 0, "track": 1, "analyze": 2, "calibrate": 3, "result": 4}
        idx = idx_map.get(name, 0)
        self._stack.setCurrentIndex(idx)

    def set_project_context(self, project_dir, scan_data):
        self._project_dir = project_dir

    def set_selected_mice(self, mice):
        self._selected_mice = mice
