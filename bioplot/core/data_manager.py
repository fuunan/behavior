"""
数据管理器 —— 管理项目中的所有数据表、图表定义和统计结果
对标 GraphPad Prism 的项目管理概念
"""

from PySide6.QtCore import QObject, Signal
from .table_models import ColumnTable


class DataManager(QObject):
    """
    项目级数据管理
    一个 DataManager 实例 = 一个项目（对标 .pzfx 文件）
    """

    # ---- 信号：通知 UI 数据变化 ----
    data_changed = Signal()          # 任意数据变化
    table_list_changed = Signal()    # 表格列表变化
    active_table_changed = Signal(str)  # 当前活动表格切换

    def __init__(self):
        super().__init__()
        self._tables: list[ColumnTable] = []
        self._active_index: int = -1

    # ---- 表格管理 ----

    @property
    def tables(self) -> list[ColumnTable]:
        return self._tables

    @property
    def active_table(self) -> ColumnTable | None:
        if 0 <= self._active_index < len(self._tables):
            return self._tables[self._active_index]
        return None

    @property
    def active_index(self) -> int:
        return self._active_index

    def add_table(self, table: ColumnTable | None = None,
                  name="Data 1", groups=("Control", "Treatment"),
                  replicates=3):
        """添加新数据表"""
        if table is None:
            table = ColumnTable.from_default(
                name=name, groups=groups, replicates=replicates
            )
        self._tables.append(table)
        self._active_index = len(self._tables) - 1
        self.table_list_changed.emit()
        self.data_changed.emit()

    def remove_table(self, index: int):
        """删除数据表"""
        if 0 <= index < len(self._tables):
            self._tables.pop(index)
            if self._active_index >= len(self._tables):
                self._active_index = len(self._tables) - 1
            self.table_list_changed.emit()
            self.data_changed.emit()

    def set_active_table(self, index: int):
        """切换活动表"""
        if 0 <= index < len(self._tables):
            self._active_index = index
            self.active_table_changed.emit(
                self._tables[index].name
            )

    def update_cell(self, table_index: int, row: int, col: int, value):
        """更新某个单元格的值"""
        if 0 <= table_index < len(self._tables):
            table = self._tables[table_index]
            if col < table.n_groups and 0 <= row < len(table.df):
                group_name = table.group_names[col]
                table.df.iloc[row, col] = value
                self.data_changed.emit()

    @property
    def table_names(self) -> list[str]:
        return [t.name for t in self._tables]

    def to_dict(self) -> dict:
        """序列化为字典（用于项目保存）"""
        return {
            "tables": [t.to_dict() for t in self._tables],
            "active_index": self._active_index,
        }
