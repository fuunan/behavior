# -*- coding: utf-8 -*-
"""模式验证对话框 — 从 main.py 拆出"""
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem, QComboBox, QLabel,
)
from PySide6.QtGui import QColor


SEGMENT_LABELS = ["编号", "基因型", "性别", "阶段", "固定文本", "笼号", "处理", "日期", "其他", "忽略此段"]


class PatternVerifyDialog(QDialog):
    """命名模式验证和修正对话框"""

    def __init__(self, pattern_info, parent=None):
        super().__init__(parent)
        self.setWindowTitle("验证命名模式")
        self.setMinimumWidth(600)
        self.pattern_info = pattern_info
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 提示
        hint = QLabel(f"从 {self.pattern_info['sample_count']} 个文件名中检测到以下模式，请确认或修正：")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # Segments 表格
        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["位置", "样本值", "检测类型", "修正为"])
        segments = self.pattern_info["segments"]
        self._table.setRowCount(len(segments))

        self._combos = []
        for i, seg in enumerate(segments):
            self._table.setItem(i, 0, QTableWidgetItem(str(seg["position"] + 1)))
            self._table.setItem(i, 1, QTableWidgetItem(seg["sample"]))
            detected = QTableWidgetItem(seg["label"])
            detected.setBackground(QColor("#fff3e0"))
            self._table.setItem(i, 2, detected)
            combo = QComboBox()
            combo.addItems(SEGMENT_LABELS)
            if seg["label"] in SEGMENT_LABELS:
                combo.setCurrentText(seg["label"])
            else:
                combo.setCurrentText("其他")
            self._table.setCellWidget(i, 3, combo)
            self._combos.append(combo)

        self._table.resizeColumnsToContents()
        layout.addWidget(self._table)

        # 分隔符选择
        delim_layout = QHBoxLayout()
        delim_layout.addWidget(QLabel("分隔符:"))
        self._delim_combo = QComboBox()
        self._delim_combo.addItems(["_", "-", " ", "."])
        current_delim = self.pattern_info.get("delimiter", "_")
        if current_delim in ["_", "-", " ", "."]:
            self._delim_combo.setCurrentText(current_delim)
        delim_layout.addWidget(self._delim_combo)
        delim_layout.addStretch()
        layout.addLayout(delim_layout)

        # 模式预览
        self._lbl_preview = QLabel()
        self._lbl_preview.setStyleSheet("background:#e8f5e9; padding:8px; font-family:monospace; font-size:12px;")
        layout.addWidget(self._lbl_preview)
        self._update_preview()

        for combo in self._combos:
            combo.currentTextChanged.connect(lambda _: self._update_preview())
        self._delim_combo.currentTextChanged.connect(lambda _: self._update_preview())

        # 按钮
        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _update_preview(self):
        """根据当前修正和分隔符生成模式预览"""
        delim = self._delim_combo.currentText()
        parts = []
        for i, combo in enumerate(self._combos):
            label = combo.currentText()
            if label == "忽略此段":
                continue
            seg = self.pattern_info["segments"][i]
            if label == "固定文本":
                parts.append(seg["sample"] or f"seg{i+1}")
            else:
                parts.append(f"{{{label}}}")
        self._lbl_preview.setText(f"模式: {delim.join(parts)}")

    def get_confirmed_segments(self):
        """返回用户确认后的 segments 列表"""
        segments = []
        for i, combo in enumerate(self._combos):
            label = combo.currentText()
            if label == "忽略此段":
                continue
            seg = dict(self.pattern_info["segments"][i])
            seg["label"] = label
            segments.append(seg)
        return segments

    def get_confirmed_delimiter(self):
        return self._delim_combo.currentText()
