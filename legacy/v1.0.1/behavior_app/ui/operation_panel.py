# -*- coding: utf-8 -*-
"""操作面板 v1.0.0 — QDockWidget 容器 + 5 个真实子面板"""
from PySide6.QtWidgets import QWidget, QStackedWidget, QVBoxLayout
from behavior_app.ui.panels.split_panel import SplitPanel
from behavior_app.ui.panels.track_panel import TrackPanel
from behavior_app.ui.panels.analyze_panel import AnalyzePanel
from behavior_app.ui.panels.calibrate_panel import CalibratePanel
from behavior_app.ui.panels.result_panel import ResultPanel


class OperationPanel(QWidget):
    """底栏操作面板，内含 QStackedWidget 切换 5 个真实面板"""

    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        self._project_dir = ""
        self._selected_mice = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self._stack = QStackedWidget()
        self._panels = {}

        # 5 个真实面板
        for key, cls in [
            ("split", SplitPanel),
            ("track", TrackPanel),
            ("analyze", AnalyzePanel),
            ("calibrate", CalibratePanel),
            ("result", ResultPanel),
        ]:
            panel = cls(main_window)
            self._stack.addWidget(panel)
            self._panels[key] = panel

        layout.addWidget(self._stack)

    def show_panel(self, name):
        idx_map = {"split": 0, "track": 1, "analyze": 2, "calibrate": 3, "result": 4}
        idx = idx_map.get(name, 0)
        self._stack.setCurrentIndex(idx)
        panel = self._panels.get(name)
        if panel and hasattr(panel, 'refresh'):
            panel.refresh()

    def set_project_context(self, project_dir, scan_data):
        self._project_dir = project_dir
        for panel in self._panels.values():
            if hasattr(panel, 'set_project_context'):
                panel.set_project_context(project_dir, scan_data)

    def set_selected_mice(self, mice):
        self._selected_mice = mice
        for panel in self._panels.values():
            if hasattr(panel, 'set_selected_mice'):
                panel.set_selected_mice(mice)
