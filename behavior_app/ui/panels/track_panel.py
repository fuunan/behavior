# -*- coding: utf-8 -*-
"""追踪面板"""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QProgressBar


class TrackPanel(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self._lbl_info = QLabel("选择小鼠后开始追踪")
        layout.addWidget(self._lbl_info)

        self._pbar = QProgressBar()
        self._pbar.setVisible(False)
        layout.addWidget(self._pbar)

        btn = QPushButton("开始追踪")
        btn.setStyleSheet("background:#4CAF50;color:white;font-weight:bold;padding:8px;")
        layout.addWidget(btn)
        layout.addStretch()
