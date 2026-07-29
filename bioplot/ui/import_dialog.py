"""
CSV 导入预览对话框 —— 文件选择、编码、分隔符配置 + 数据预览
对标 GraphPad Prism 的 Import 向导
"""

import os
import pandas as pd
import numpy as np
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QCheckBox,
    QPushButton, QTableWidget, QTableWidgetItem,
    QFileDialog, QDialogButtonBox, QMessageBox,
)
from PySide6.QtCore import Qt


class ImportPreviewDialog(QDialog):
    """CSV 导入预览对话框 —— 配置导入参数并预览数据"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("导入 CSV 数据")
        self.resize(700, 550)
        self._df = None
        self._file_path = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # ===== 文件选择 =====
        file_group = QGroupBox("文件")
        file_layout = QHBoxLayout(file_group)
        self.edit_path = QLineEdit()
        self.edit_path.setPlaceholderText("选择 CSV / TSV 文件...")
        file_layout.addWidget(self.edit_path)
        btn_browse = QPushButton("浏览...")
        btn_browse.clicked.connect(self._on_browse)
        file_layout.addWidget(btn_browse)
        layout.addWidget(file_group)

        # ===== 导入选项 =====
        opt_group = QGroupBox("导入选项")
        opt_layout = QVBoxLayout(opt_group)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("编码:"))
        self.cmb_encoding = QComboBox()
        self.cmb_encoding.addItems([
            "UTF-8", "GBK", "Latin-1", "ISO-8859-1",
            "UTF-16", "ASCII",
        ])
        self.cmb_encoding.setCurrentText("UTF-8")
        row1.addWidget(self.cmb_encoding)

        row1.addWidget(QLabel("分隔符:"))
        self.cmb_separator = QComboBox()
        self.cmb_separator.addItems([
            "逗号 (,)", "Tab (\\t)", "分号 (;)", "自动检测",
        ])
        self.cmb_separator.setCurrentText("自动检测")
        row1.addWidget(self.cmb_separator)
        row1.addStretch()
        opt_layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.chk_header = QCheckBox("首行为表头")
        self.chk_header.setChecked(True)
        row2.addWidget(self.chk_header)
        row2.addStretch()
        opt_layout.addLayout(row2)

        layout.addWidget(opt_group)

        # ===== 预览按钮 =====
        btn_preview = QPushButton("预览")
        btn_preview.clicked.connect(self._on_preview)
        btn_preview.setMinimumHeight(32)
        layout.addWidget(btn_preview)

        # ===== 列类型检测标签 =====
        self.label_types = QLabel("")
        self.label_types.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self.label_types)

        # ===== 预览表格 =====
        preview_group = QGroupBox("数据预览（前 10 行）")
        preview_layout = QVBoxLayout(preview_group)
        self.preview_table = QTableWidget()
        self.preview_table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self.preview_table.setAlternatingRowColors(True)
        preview_layout.addWidget(self.preview_table)
        layout.addWidget(preview_group)

        # ===== 对话框按钮 =====
        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.button(QDialogButtonBox.StandardButton.Ok).setText("导入")
        btn_box.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    # ---- 事件处理 ----

    def _on_browse(self):
        """浏览文件"""
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 CSV 文件",
            "",
            "CSV/TSV 文件 (*.csv *.tsv *.txt);;所有文件 (*.*)",
        )
        if path:
            self.edit_path.setText(path)

    def _detect_separator(self, path: str) -> str:
        """自动检测分隔符"""
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                first_line = f.readline()
            # 统计各分隔符出现次数
            counts = {
                "\t": first_line.count("\t"),
                ",": first_line.count(","),
                ";": first_line.count(";"),
            }
            # 返回出现最多的分隔符
            best = max(counts, key=lambda k: counts[k])
            if counts[best] == 0:
                return ","
            return best
        except Exception:
            return ","

    def _get_separator(self) -> str:
        """获取用户选择的分隔符"""
        sep_text = self.cmb_separator.currentText()
        if sep_text == "逗号 (,)":
            return ","
        elif sep_text == "Tab (\\t)":
            return "\t"
        elif sep_text == "分号 (;)":
            return ";"
        else:  # 自动检测
            return "auto"

    def _on_preview(self):
        """预览数据"""
        path = self.edit_path.text().strip()
        if not path:
            QMessageBox.warning(self, "警告", "请先选择文件")
            return

        if not os.path.exists(path):
            QMessageBox.warning(self, "警告", f"文件不存在: {path}")
            return

        encoding = self.cmb_encoding.currentText()
        sep = self._get_separator()
        has_header = self.chk_header.isChecked()

        try:
            # 自动检测分隔符
            if sep == "auto":
                sep = self._detect_separator(path)

            # 读取 CSV（预览用前 100 行，导入时读取全量）
            header_row = 0 if has_header else None
            self._df = pd.read_csv(
                path,
                encoding=encoding,
                sep=sep,
                header=header_row,
                nrows=100,  # 预览仅显示前 100 行
            )
            self._file_path = path

            # 显示预览
            preview_rows = min(10, len(self._df))
            self.preview_table.setRowCount(preview_rows)
            self.preview_table.setColumnCount(len(self._df.columns))

            # 设置列头
            col_labels = [str(c) for c in self._df.columns]
            self.preview_table.setHorizontalHeaderLabels(col_labels)

            for row in range(preview_rows):
                for col in range(len(self._df.columns)):
                    val = self._df.iloc[row, col]
                    text = ""
                    if val is not None and not (isinstance(val, float) and np.isnan(val)):
                        text = str(val)
                    item = QTableWidgetItem(text)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.preview_table.setItem(row, col, item)

            # 自动调整列宽
            self.preview_table.resizeColumnsToContents()

            # 检测列类型
            self._detect_column_types()

        except UnicodeDecodeError:
            QMessageBox.warning(
                self, "编码错误",
                f"无法用 {encoding} 编码读取文件，请尝试其他编码（如 GBK）"
            )
        except Exception as e:
            QMessageBox.warning(self, "错误", f"读取文件失败:\n{str(e)}")

    def _detect_column_types(self):
        """检测每列的数据类型并显示"""
        if self._df is None or len(self._df) == 0:
            self.label_types.setText("")
            return

        type_info = []
        for col in self._df.columns:
            col_data = self._df[col].dropna()
            if len(col_data) == 0:
                type_info.append(f"{col}: 空列")
                continue

            # 尝试转换为数值
            numeric_data = pd.to_numeric(col_data, errors='coerce')
            numeric_ratio = numeric_data.notna().sum() / len(col_data)

            if numeric_ratio > 0.8:
                # 检查是否为整数
                if (numeric_data.dropna() % 1 == 0).all():
                    type_info.append(f"{col}: 整数")
                else:
                    type_info.append(f"{col}: 数值")
            else:
                # 检查是否为日期
                date_data = pd.to_datetime(col_data, errors='coerce', format='mixed')
                date_ratio = date_data.notna().sum() / len(col_data)
                if date_ratio > 0.5:
                    type_info.append(f"{col}: 日期")
                else:
                    type_info.append(f"{col}: 文本")

        self.label_types.setText(" | ".join(type_info))

    def _on_accept(self):
        """确认导入"""
        if self._df is None or self._file_path is None:
            QMessageBox.warning(self, "警告", "请先预览数据")
            return

        if len(self._df) == 0:
            QMessageBox.warning(self, "警告", "数据为空，无法导入")
            return

        self.accept()

    @property
    def dataframe(self):
        """获取完整的 DataFrame（导入时重新读取全量数据）"""
        if self._file_path is None:
            return None
        sep = self._get_separator()
        if sep == "auto":
            sep = self._detect_separator(self._file_path)
        encoding = self.cmb_encoding.currentText()
        has_header = self.chk_header.isChecked()
        header_row = 0 if has_header else None
        return pd.read_csv(
            self._file_path,
            encoding=encoding,
            sep=sep,
            header=header_row,
        )

    @property
    def file_path(self):
        """获取文件路径"""
        return self._file_path

    @staticmethod
    def get_import_data(parent=None):
        """
        打开导入对话框并返回导入的数据

        Returns:
        --------
        (df, path) — DataFrame 和文件路径，或 (None, None) 如果用户取消
        """
        dialog = ImportPreviewDialog(parent)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog.dataframe, dialog.file_path
        return None, None
