# -*- coding: utf-8 -*-
"""追踪面板 — 选鼠+实验 → 逐鼠追踪"""
import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QLabel, QComboBox, QProgressBar,
    QMessageBox,
)
from PySide6.QtCore import Qt


class TrackPanel(QWidget):
    """追踪面板"""

    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        self._project_dir = ""
        self._scan_data = None
        self._selected_mice = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # 实验选择
        g1 = QGroupBox("追踪设置")
        g1l = QVBoxLayout(g1)
        hh = QHBoxLayout()
        hh.addWidget(QLabel("实验:"))
        self._cmb_exp = QComboBox()
        self._cmb_exp.setMinimumWidth(200)
        hh.addWidget(self._cmb_exp, 1)
        hh.addStretch()
        g1l.addLayout(hh)
        self._lbl_info = QLabel("选择小鼠和实验后开始追踪")
        g1l.addWidget(self._lbl_info)
        layout.addWidget(g1)

        # 进度列表
        self._progress_widget = QWidget()
        self._progress_layout = QVBoxLayout(self._progress_widget)
        self._progress_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._progress_widget)

        layout.addStretch()

        # 按钮
        btn_h = QHBoxLayout()
        self._btn_start = QPushButton("开始追踪")
        self._btn_start.setStyleSheet("background:#4CAF50;color:white;font-weight:bold;padding:8px;")
        self._btn_start.clicked.connect(self._run_tracking)
        btn_h.addStretch()
        btn_h.addWidget(self._btn_start)
        layout.addLayout(btn_h)

        self._progress_bars = {}  # {mouse_id: QProgressBar}

    def set_project_context(self, project_dir, scan_data):
        self._project_dir = project_dir
        self._scan_data = scan_data
        self._cmb_exp.clear()
        for ename in scan_data.get("experiment_names", []):
            self._cmb_exp.addItem(ename)

    def set_selected_mice(self, mice):
        self._selected_mice = mice
        if mice:
            mids = ", ".join(m[0] for m in mice[:5])
            more = f"等{len(mice)}只" if len(mice) > 5 else ""
            self._lbl_info.setText(f"将追踪: {mids} {more}")

    def refresh(self):
        pass

    def _run_tracking(self):
        if not self._selected_mice:
            QMessageBox.warning(self, "提示", "请先选中要追踪的小鼠")
            return
        exp_name = self._cmb_exp.currentText()
        if not exp_name:
            QMessageBox.warning(self, "提示", "请选择实验")
            return

        executor = self._main._executor
        if not executor:
            QMessageBox.warning(self, "错误", "请先打开项目")
            return

        # 清理旧进度条
        for pb in self._progress_bars.values():
            self._progress_layout.removeWidget(pb)
            pb.deleteLater()
        self._progress_bars.clear()

        mouse_ids = [m[0] for m in self._selected_mice]
        self._btn_start.setEnabled(False)

        # 创建进度条
        for mid in mouse_ids:
            pb = QProgressBar()
            pb.setMaximum(100)
            pb.setValue(0)
            pb.setFormat(f"{mid}: %p%")
            self._progress_layout.addWidget(pb)
            self._progress_bars[mid] = pb

        # 逐鼠追踪（简化：同步逐只处理 + 进度更新）
        total = len(mouse_ids)
        for i, mid in enumerate(mouse_ids):
            self._progress_bars[mid].setValue(10)
            result = executor.run_tracking([mid], exp_name)
            ok = result[0]["ok"] if result else False
            self._progress_bars[mid].setValue(100 if ok else 50)
            self._progress_bars[mid].setFormat(
                f"{mid}: ✅" if ok else f"{mid}: ❌")

        self._btn_start.setEnabled(True)
        QMessageBox.information(self, "完成",
            f"追踪完成: {total} 只小鼠")
        self._main.refresh_project()
