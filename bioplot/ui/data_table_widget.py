"""
数据表格控件 —— 可编辑的科学数据表格
对标 GraphPad Prism 的数据输入体验
"""

import numpy as np
from PySide6.QtWidgets import (
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QUndoStack, QUndoCommand


class _CellEditCommand(QUndoCommand):
    """单元格编辑命令 —— 记录修改前后的值，支持撤销/重做"""

    def __init__(self, table, row: int, col: int, old_text: str, new_text: str):
        super().__init__("编辑单元格")
        self._table = table
        self._row = row
        self._col = col
        self._old_text = old_text
        self._new_text = new_text

    def undo(self):
        """撤销：恢复旧值"""
        self._table._is_undoing = True
        item = self._table.item(self._row, self._col)
        if item is None:
            item = QTableWidgetItem()
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._table.setItem(self._row, self._col, item)
        item.setText(self._old_text)
        self._table._prev_text[(self._row, self._col)] = self._old_text
        self._table._is_undoing = False

    def redo(self):
        """重做：应用新值"""
        self._table._is_undoing = True
        item = self._table.item(self._row, self._col)
        if item is None:
            item = QTableWidgetItem()
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._table.setItem(self._row, self._col, item)
        item.setText(self._new_text)
        self._table._prev_text[(self._row, self._col)] = self._new_text
        self._table._is_undoing = False


class DataTableWidget(QTableWidget):
    """
    可编辑的科学数据表

    功能：
    - 直接双击编辑单元格
    - 列头显示分组名称
    - 行头显示重复编号
    - 数据变更自动发送信号
    - Tab/Enter 自然导航
    - Ctrl+Z / Ctrl+Y 撤销/重做
    - NaN 单元格高亮
    """

    data_changed = Signal()  # 任何单元格值变化

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_updating = False  # 防止递归刷新
        self._is_undoing = False   # 防止 undo/redo 触发新的 undo 记录
        self._undo_stack = QUndoStack(self)
        self._undo_stack.setUndoLimit(50)  # 限制撤销步数，防止内存无限增长
        self._prev_text = {}       # 记录编辑前的文本 {(row, col): text}
        self._setup_appearance()
        self._setup_behavior()
        self.cellChanged.connect(self._on_cell_changed)

    def _setup_appearance(self):
        """设置表格外观"""
        # 选择行为：选中单个单元格
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        # 交替行颜色
        self.setAlternatingRowColors(True)

        # 表头样式
        self.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.verticalHeader().setVisible(True)
        self.verticalHeader().setDefaultSectionSize(28)

        # 禁止通过拖动调整行列顺序（保持数据完整性）
        self.horizontalHeader().setSectionsMovable(False)
        self.verticalHeader().setSectionsMovable(False)

    def _setup_behavior(self):
        """设置交互行为"""
        self.setTabKeyNavigation(True)

    def keyPressEvent(self, event):
        """Ctrl+C / Ctrl+V / Ctrl+Z / Ctrl+Y 支持"""
        from PySide6.QtGui import QKeySequence
        from PySide6.QtWidgets import QApplication

        if event.matches(QKeySequence.StandardKey.Copy):
            self._copy_selection()
        elif event.matches(QKeySequence.StandardKey.Paste):
            self._paste_selection()
        elif event.matches(QKeySequence.StandardKey.Undo):
            self._undo_stack.undo()
        elif event.matches(QKeySequence.StandardKey.Redo):
            self._undo_stack.redo()
        else:
            super().keyPressEvent(event)

    def _copy_selection(self):
        """复制选中单元格（Tab 分隔）"""
        from PySide6.QtWidgets import QApplication
        selected = self.selectedRanges()
        if not selected:
            return
        r = selected[0]
        lines = []
        for row in range(r.topRow(), r.bottomRow() + 1):
            cells = []
            for col in range(r.leftColumn(), r.rightColumn() + 1):
                item = self.item(row, col)
                cells.append(item.text() if item else "")
            lines.append("\t".join(cells))
        QApplication.clipboard().setText("\n".join(lines))

    def _paste_selection(self):
        """粘贴到选中单元格"""
        from PySide6.QtWidgets import QApplication
        text = QApplication.clipboard().text()
        if not text:
            return
        selected = self.selectedRanges()
        if not selected:
            return
        r = selected[0]
        rows = text.strip().split("\n")
        start_row, start_col = r.topRow(), r.leftColumn()
        for i, line in enumerate(rows):
            cells = line.split("\t")
            for j, val in enumerate(cells):
                target_row = start_row + i
                target_col = start_col + j
                if (target_row < self.rowCount() and
                        target_col < self.columnCount()):
                    self.setItem(target_row, target_col,
                                 QTableWidgetItem(val.strip()))

    # ---- 数据加载 ----

    def load_table(self, df):
        """
        从 pandas DataFrame 加载数据到表格

        Parameters:
        -----------
        df : pandas DataFrame — 列=分组，行=重复
        """
        self._is_updating = True

        n_rows, n_cols = df.shape

        self.setRowCount(n_rows)
        self.setColumnCount(n_cols)

        # 设置列头 = 分组名
        self.setHorizontalHeaderLabels(list(df.columns))

        # 设置行头 = 重复编号
        row_labels = [f"Rep {i+1}" for i in range(n_rows)]
        self.setVerticalHeaderLabels(row_labels)

        # 填充数据
        for row in range(n_rows):
            for col in range(n_cols):
                val = df.iloc[row, col]
                is_nan = val is None or (isinstance(val, float) and np.isnan(val))
                if is_nan:
                    item = QTableWidgetItem("—")
                    item.setBackground(Qt.GlobalColor.lightGray)
                else:
                    item = QTableWidgetItem(str(val))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.setItem(row, col, item)

        self._undo_stack.clear()
        self._prev_text.clear()
        self._is_updating = False

    def get_dataframe(self):
        """
        将当前表格数据导出为 pandas DataFrame

        Returns:
        --------
        pd.DataFrame，空白单元格视为 NaN，文本值保留原始字符串
        """
        import pandas as pd

        n_rows = self.rowCount()
        n_cols = self.columnCount()

        columns = []
        for col in range(n_cols):
            header = self.horizontalHeaderItem(col)
            columns.append(header.text() if header else f"Col {col+1}")

        data = {}
        for col_idx, col_name in enumerate(columns):
            col_data = []
            for row in range(n_rows):
                item = self.item(row, col_idx)
                text = item.text().strip() if item else ""
                if text == "" or text == "\u2014":
                    col_data.append(np.nan)
                else:
                    try:
                        col_data.append(float(text))
                    except ValueError:
                        # 非数值文本保留原始字符串（用于分组列等）
                        col_data.append(text)
            data[col_name] = col_data

        return pd.DataFrame(data)

    # ---- 单元格事件 ----

    def _on_cell_changed(self, row: int, col: int):
        """单元格值变化时发送信号（跳过程序化更新和 undo/redo 操作）"""
        if self._is_updating or self._is_undoing:
            return

        key = (row, col)
        new_text = ""
        item = self.item(row, col)
        if item:
            new_text = item.text()

        old_text = self._prev_text.get(key, "")
        if old_text != new_text:
            cmd = _CellEditCommand(self, row, col, old_text, new_text)
            self._undo_stack.push(cmd)

        self._prev_text[key] = new_text
        self.data_changed.emit()

    # ---- 编辑便利方法 ----

    def add_replicate(self):
        """在表格末尾添加一行"""
        self.setRowCount(self.rowCount() + 1)
        self.setVerticalHeaderItem(
            self.rowCount() - 1,
            QTableWidgetItem(f"Rep {self.rowCount()}")
        )

    def remove_replicate(self):
        """删除最后一行"""
        if self.rowCount() > 0:
            self.setRowCount(self.rowCount() - 1)

    def append_row(self):
        """在表格末尾追加一行空行"""
        n_cols = self.columnCount()
        if n_cols == 0:
            return
        row = self.rowCount()
        self.setRowCount(row + 1)
        self.setVerticalHeaderItem(
            row,
            QTableWidgetItem(f"Rep {row + 1}")
        )
        for col in range(n_cols):
            item = QTableWidgetItem("")
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.setItem(row, col, item)
