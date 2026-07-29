"""
测试 DataManager 项目级数据管理
"""
import numpy as np
from bioplot.core.data_manager import DataManager
from bioplot.core.table_models import ColumnTable


class TestDataManagerCRUD:
    """表格增删改查"""

    def test_add_table_default(self):
        dm = DataManager()
        dm.add_table(name="Exp1")
        assert len(dm.tables) == 1
        assert dm.active_index == 0
        assert dm.active_table.name == "Exp1"

    def test_add_custom_table(self):
        dm = DataManager()
        table = ColumnTable.from_default(name="Custom", groups=("A", "B", "C"), replicates=5)
        dm.add_table(table=table)
        assert dm.active_table.n_groups == 3
        assert dm.active_table.n_replicates == 5

    def test_multiple_tables(self):
        dm = DataManager()
        dm.add_table(name="T1")
        dm.add_table(name="T2")
        dm.add_table(name="T3")
        assert len(dm.tables) == 3
        assert dm.active_index == 2  # 最后一个表

    def test_remove_table(self):
        dm = DataManager()
        dm.add_table(name="T1")
        dm.add_table(name="T2")
        dm.remove_table(0)
        assert len(dm.tables) == 1
        assert dm.active_table.name == "T2"

    def test_remove_last_table(self):
        dm = DataManager()
        dm.add_table(name="T1")
        dm.remove_table(0)
        assert len(dm.tables) == 0
        assert dm.active_table is None
        assert dm.active_index == -1

    def test_set_active_table(self):
        dm = DataManager()
        dm.add_table(name="T1")
        dm.add_table(name="T2")
        dm.set_active_table(0)
        assert dm.active_index == 0
        assert dm.active_table.name == "T1"


class TestDataManagerCellUpdate:
    """单元格更新测试"""

    def test_update_cell(self):
        dm = DataManager()
        dm.add_table(name="Test", groups=("A", "B"), replicates=3)
        dm.update_cell(0, 0, 0, 42.0)
        assert dm.tables[0].df.iloc[0, 0] == 42.0

    def test_update_out_of_bounds_ignored(self):
        """越界更新不应崩溃"""
        dm = DataManager()
        dm.add_table(replicates=3)
        # 不存在的表索引
        dm.update_cell(99, 0, 0, 1.0)
        # 不存在的列
        dm.update_cell(0, 0, 99, 1.0)
        # 不存在的行
        dm.update_cell(0, 99, 0, 1.0)
        # 不应该抛出异常


class TestDataManagerSerialization:
    """序列化测试"""

    def test_to_dict_empty(self):
        dm = DataManager()
        result = dm.to_dict()
        assert result["tables"] == []
        assert result["active_index"] == -1

    def test_to_dict_with_tables(self):
        dm = DataManager()
        dm.add_table(name="T1")
        dm.add_table(name="T2")
        result = dm.to_dict()
        assert len(result["tables"]) == 2
        assert result["tables"][0]["name"] == "T1"
        assert result["tables"][1]["name"] == "T2"
        assert result["active_index"] == 1


class TestDataManagerSignals:
    """信号通知测试"""

    def test_signals_exist(self):
        """信号属性存在"""
        dm = DataManager()
        assert hasattr(dm, 'data_changed')
        assert hasattr(dm, 'table_list_changed')
        assert hasattr(dm, 'active_table_changed')

    def test_table_names_property(self):
        dm = DataManager()
        dm.add_table(name="Alpha")
        dm.add_table(name="Beta")
        assert dm.table_names == ["Alpha", "Beta"]
