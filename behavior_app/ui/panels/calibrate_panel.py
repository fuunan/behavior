# -*- coding: utf-8 -*-
"""标定面板"""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QComboBox, QHBoxLayout


class CalibratePanel(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self._lbl_info = QLabel("选择小鼠和实验进行标定")
        layout.addWidget(self._lbl_info)

        hh = QHBoxLayout()
        hh.addWidget(QLabel("标定类型:"))
        self._cmb_calib = QComboBox()
        self._cmb_calib.addItems(["旷场 (OF)", "新物体识别 (NOR)", "高架十字 (EPM)", "三箱社交 (3CT)"])
        hh.addWidget(self._cmb_calib)
        hh.addStretch()
        layout.addLayout(hh)

        btn = QPushButton("开始标定")
        btn.setStyleSheet("background:#9C27B0;color:white;font-weight:bold;padding:8px;")
        layout.addWidget(btn)
        layout.addStretch()
