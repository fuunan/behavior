# -*- coding: utf-8 -*-
"""旧项目导入向导"""
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QVBoxLayout, QHBoxLayout,
    QLabel, QTextEdit, QPushButton, QFileDialog, QProgressBar,
    QMessageBox,
)


class ImportOldDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("导入旧项目")
        self.setMinimumWidth(500)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("选择旧版项目的输出目录（含 split/tracked/analyzed 结构）："))

        self._src_edit = QTextEdit()
        self._src_edit.setMaximumHeight(26)
        layout.addWidget(self._src_edit)

        btn_row = QHBoxLayout()
        btn_row.addWidget(QPushButton("选择", clicked=self._pick_src))
        layout.addLayout(btn_row)

        layout.addWidget(QLabel("目标项目目录："))
        self._dst_edit = QTextEdit()
        self._dst_edit.setMaximumHeight(26)
        layout.addWidget(self._dst_edit)
        btn_row2 = QHBoxLayout()
        btn_row2.addWidget(QPushButton("选择", clicked=self._pick_dst))
        layout.addLayout(btn_row2)

        self._pbar = QProgressBar()
        self._pbar.setVisible(False)
        layout.addWidget(self._pbar)

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.button(QDialogButtonBox.Ok).setText("开始导入")
        btn_box.accepted.connect(self._do_import)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _pick_src(self):
        d = QFileDialog.getExistingDirectory(self, "选择旧项目输出目录")
        if d:
            self._src_edit.setText(d)

    def _pick_dst(self):
        d = QFileDialog.getExistingDirectory(self, "选择新项目目录")
        if d:
            self._dst_edit.setText(d)

    def _do_import(self):
        src = self._src_edit.toPlainText().strip()
        dst = self._dst_edit.toPlainText().strip()
        if not src or not dst:
            QMessageBox.warning(self, "提示", "请选择源目录和目标目录")
            return
        # 导入占位：实际逻辑后续实现
        QMessageBox.information(self, "提示", f"导入功能开发中...\n源: {src}\n目标: {dst}")
