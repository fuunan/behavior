# -*- coding: utf-8 -*-
"""结果面板"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QComboBox, QTableWidget, QTableWidgetItem,
)


class ResultPanel(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        hh = QHBoxLayout()
        hh.addWidget(QLabel("实验:"))
        self._cmb_experiment = QComboBox()
        hh.addWidget(self._cmb_experiment, 1)
        btn_export = QPushButton("导出 CSV")
        hh.addWidget(btn_export)
        layout.addLayout(hh)

        self._table = QTableWidget()
        self._table.setAlternatingRowColors(True)
        layout.addWidget(self._table, 1)
