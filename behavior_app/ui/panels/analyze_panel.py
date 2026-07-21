# -*- coding: utf-8 -*-
"""分析面板"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QComboBox, QProgressBar, QDoubleSpinBox,
)


class AnalyzePanel(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        hh = QHBoxLayout()
        hh.addWidget(QLabel("行为类型:"))
        self._cmb_type = QComboBox()
        self._cmb_type.addItems(["旷场 (OF)", "新物体识别 (NOR)", "高架十字 (EPM)", "三箱社交 (3CT)"])
        hh.addWidget(self._cmb_type)
        hh.addWidget(QLabel("时长(分钟):"))
        self._spin_duration = QDoubleSpinBox()
        self._spin_duration.setRange(1, 120); self._spin_duration.setValue(5)
        self._spin_duration.setMaximumWidth(80)
        hh.addWidget(self._spin_duration)
        hh.addStretch()
        layout.addLayout(hh)

        self._pbar = QProgressBar()
        self._pbar.setVisible(False)
        layout.addWidget(self._pbar)

        btn = QPushButton("开始分析")
        btn.setStyleSheet("background:#FF9800;color:white;font-weight:bold;padding:8px;")
        layout.addWidget(btn)
        layout.addStretch()
