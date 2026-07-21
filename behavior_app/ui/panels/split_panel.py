# -*- coding: utf-8 -*-
"""分割面板"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QLabel, QComboBox, QTextEdit, QDoubleSpinBox,
    QRadioButton, QButtonGroup,
)


class SplitPanel(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # 源视频选择
        g1 = QGroupBox("源视频")
        g1l = QHBoxLayout(g1)
        g1l.addWidget(QLabel("合并视频目录:"))
        self._raw_edit = QTextEdit()
        self._raw_edit.setMaximumHeight(26)
        g1l.addWidget(self._raw_edit, 1)
        g1l.addWidget(QPushButton("选择"))
        layout.addWidget(g1)

        # 分割模式
        g2 = QGroupBox("分割模式")
        g2l = QVBoxLayout(g2)
        self._mode_group = QButtonGroup(self)
        rb1 = QRadioButton("四分分割")
        rb2 = QRadioButton("掩膜截取")
        rb1.setChecked(True)
        self._mode_group.addButton(rb1, 0)
        self._mode_group.addButton(rb2, 1)
        g2l.addWidget(rb1)
        g2l.addWidget(rb2)
        layout.addWidget(g2)

        # 裁剪
        trim_h = QHBoxLayout()
        trim_h.addWidget(QLabel("截去开头(s):"))
        self._trim_start = QDoubleSpinBox()
        self._trim_start.setRange(0, 9999); self._trim_start.setDecimals(1)
        self._trim_start.setMaximumWidth(80)
        trim_h.addWidget(self._trim_start)
        trim_h.addWidget(QLabel("截去结尾(s):"))
        self._trim_end = QDoubleSpinBox()
        self._trim_end.setRange(0, 9999); self._trim_end.setDecimals(1)
        self._trim_end.setMaximumWidth(80)
        trim_h.addWidget(self._trim_end)
        trim_h.addStretch()
        layout.addLayout(trim_h)

        # 开始按钮
        btn = QPushButton("开始分割")
        btn.setStyleSheet("background:#2196F3;color:white;font-weight:bold;padding:8px;")
        layout.addWidget(btn)
        layout.addStretch()
