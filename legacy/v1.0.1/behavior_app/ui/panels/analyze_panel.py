# -*- coding: utf-8 -*-
"""分析面板 — 选鼠+实验+范式 → 逐鼠分析"""
import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QLabel, QComboBox, QDoubleSpinBox,
    QProgressBar, QMessageBox,
)


class AnalyzePanel(QWidget):
    """分析面板"""

    PARADIGMS = {
        "旷场 (OF)": "OF",
        "新物体识别 (NOR)": "NOR",
        "高架十字 (EPM)": "EPM",
        "三箱社交 (3CT)": "3CT",
    }

    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        self._project_dir = ""
        self._scan_data = None
        self._selected_mice = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # 参数
        g1 = QGroupBox("分析参数")
        g1l = QVBoxLayout(g1)

        hh = QHBoxLayout()
        hh.addWidget(QLabel("实验:"))
        self._cmb_exp = QComboBox()
        self._cmb_exp.setMinimumWidth(200)
        hh.addWidget(self._cmb_exp, 1)

        hh.addWidget(QLabel("行为类型:"))
        self._cmb_type = QComboBox()
        self._cmb_type.addItems(list(self.PARADIGMS.keys()))
        hh.addWidget(self._cmb_type)

        hh.addWidget(QLabel("时长(分):"))
        self._spin_duration = QDoubleSpinBox()
        self._spin_duration.setRange(1, 120)
        self._spin_duration.setValue(5)
        self._spin_duration.setMaximumWidth(70)
        hh.addWidget(self._spin_duration)
        hh.addStretch()
        g1l.addLayout(hh)

        self._lbl_info = QLabel("选择小鼠、实验和行为类型后开始分析")
        g1l.addWidget(self._lbl_info)
        layout.addWidget(g1)

        # 进度
        self._progress_widget = QWidget()
        self._progress_layout = QVBoxLayout(self._progress_widget)
        self._progress_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._progress_widget)

        layout.addStretch()

        btn_h = QHBoxLayout()
        self._btn_start = QPushButton("开始分析")
        self._btn_start.setStyleSheet("background:#FF9800;color:white;font-weight:bold;padding:8px;")
        self._btn_start.clicked.connect(self._run_analysis)
        btn_h.addStretch()
        btn_h.addWidget(self._btn_start)
        layout.addLayout(btn_h)

        self._progress_bars = {}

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
            self._lbl_info.setText(f"将分析: {mids} {more}")

    def refresh(self):
        pass

    def _run_analysis(self):
        if not self._selected_mice:
            QMessageBox.warning(self, "提示", "请先选中要分析的小鼠")
            return
        exp_name = self._cmb_exp.currentText()
        if not exp_name:
            QMessageBox.warning(self, "提示", "请选择实验")
            return

        paradigm_key = self._cmb_type.currentText()
        paradigm = self.PARADIGMS.get(paradigm_key, "OF")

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

        for mid in mouse_ids:
            pb = QProgressBar()
            pb.setMaximum(100)
            pb.setValue(0)
            pb.setFormat(f"{mid}: %p%")
            self._progress_layout.addWidget(pb)
            self._progress_bars[mid] = pb

        params = {"total_min": self._spin_duration.value()}
        total = len(mouse_ids)

        for i, mid in enumerate(mouse_ids):
            self._progress_bars[mid].setValue(10)
            try:
                results = executor.run_analysis([mid], exp_name, paradigm, params)
                ok = not any("error" in r for r in results) if results else False
                self._progress_bars[mid].setValue(100 if ok else 50)
                self._progress_bars[mid].setFormat(
                    f"{mid}: ✅" if ok else f"{mid}: ❌")
            except Exception as e:
                self._progress_bars[mid].setValue(50)
                self._progress_bars[mid].setFormat(f"{mid}: ❌ {str(e)[:20]}")

        self._btn_start.setEnabled(True)
        QMessageBox.information(self, "完成",
            f"分析完成: {total} 只小鼠")
        self._main.refresh_project()

        # 聚合结果
        try:
            executor.aggregate([exp_name])
        except Exception:
            pass
