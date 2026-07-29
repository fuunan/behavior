"""
测试 ColumnTable 数据表模型 —— 对标 Prism 的 Data Table
"""
import numpy as np
import pandas as pd
from bioplot.core.table_models import ColumnTable


class TestColumnTableFactory:
    """工厂方法测试"""

    def test_from_default(self):
        table = ColumnTable.from_default(name="Exp1", groups=("Ctrl", "Treat"), replicates=5)
        assert table.name == "Exp1"
        assert table.group_names == ["Ctrl", "Treat"]
        assert table.n_groups == 2
        assert table.n_replicates == 5
        # 默认值应为 NaN
        assert table.df.isna().all().all()

    def test_from_default_default_args(self):
        table = ColumnTable.from_default()
        assert table.name == "Data 1"
        assert table.group_names == ["Control", "Treatment"]
        assert table.n_replicates == 3

    def test_from_dataframe(self):
        df = pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]})
        table = ColumnTable.from_dataframe(df, "MyData")
        assert table.name == "MyData"
        assert table.group_names == ["A", "B"]
        assert table.n_groups == 2
        assert table.n_replicates == 2


class TestColumnTableProperties:
    """属性测试"""

    def test_n_groups(self):
        table = ColumnTable.from_default(groups=("A", "B", "C"))
        assert table.n_groups == 3

    def test_n_replicates(self):
        table = ColumnTable.from_default(replicates=4)
        assert table.n_replicates == 4

    def test_is_empty_new(self):
        """全新表格（全 NaN）→ is_empty = True"""
        table = ColumnTable.from_default()
        assert table.is_empty

    def test_is_empty_with_data(self):
        """有数据 → is_empty = False"""
        df = pd.DataFrame({"A": [1.0], "B": [2.0]})
        table = ColumnTable.from_dataframe(df)
        assert not table.is_empty

    def test_is_empty_nan_column(self):
        """单列含 NaN，非空，is_empty=False"""
        df = pd.DataFrame({"A": [np.nan, 1.0]})
        table = ColumnTable.from_dataframe(df)
        assert not table.is_empty


class TestColumnTableDataAccess:
    """数据获取测试"""

    def test_get_column_data_no_nan(self):
        df = pd.DataFrame({"A": [1.0, 2.0, 3.0], "B": [4.0, 5.0, 6.0]})
        table = ColumnTable.from_dataframe(df)
        assert np.allclose(table.get_column_data("A"), [1.0, 2.0, 3.0])

    def test_get_column_data_with_nan(self):
        """NaN 应被去除"""
        df = pd.DataFrame({"A": [1.0, np.nan, 3.0]})
        table = ColumnTable.from_dataframe(df)
        result = table.get_column_data("A")
        assert len(result) == 2
        assert np.allclose(result, [1.0, 3.0])

    def test_get_all_data(self):
        df = pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, np.nan]})
        table = ColumnTable.from_dataframe(df)
        all_data = table.get_all_data()
        assert len(all_data) == 2
        assert np.allclose(all_data[0], [1.0, 2.0])
        assert np.allclose(all_data[1], [3.0])


class TestColumnTableStatistics:
    """描述性统计测试"""

    def test_get_statistics(self):
        df = pd.DataFrame({"Ctrl": [10.0, 12.0, 11.0], "Treat": [20.0, 22.0, 21.0]})
        table = ColumnTable.from_dataframe(df)
        stats = table.get_statistics()
        assert stats.loc[0, "Group"] == "Ctrl"
        assert abs(stats.loc[0, "Mean"] - 11.0) < 1e-6
        assert stats.loc[0, "N"] == 3
        assert stats.loc[1, "Group"] == "Treat"
        assert abs(stats.loc[1, "Mean"] - 21.0) < 1e-6

    def test_get_statistics_empty_column(self):
        df = pd.DataFrame({"A": [np.nan, np.nan], "B": [1.0, 2.0]})
        table = ColumnTable.from_dataframe(df)
        stats = table.get_statistics()
        assert stats.loc[0, "N"] == 0
        assert np.isnan(stats.loc[0, "Mean"])


class TestColumnTableMutation:
    """增删行/列操作"""

    def test_add_group(self):
        table = ColumnTable.from_default(groups=("A",), replicates=3)
        table.add_group("B", n_replicates=5)
        assert table.n_groups == 2
        assert "B" in table.group_names
        # 因为 n_replicates=5 > 当前 3 行 → 扩展到 5 行
        assert table.n_replicates == 5

    def test_remove_group(self):
        table = ColumnTable.from_default(groups=("A", "B", "C"))
        table.remove_group("B")
        assert table.n_groups == 2
        assert "B" not in table.group_names

    def test_set_replicates_increase(self):
        table = ColumnTable.from_default(groups=("A", "B"), replicates=2)
        table.set_replicates(5)
        assert table.n_replicates == 5

    def test_set_replicates_decrease(self):
        table = ColumnTable.from_default(groups=("A", "B"), replicates=5)
        table.set_replicates(3)
        assert table.n_replicates == 3

    def test_set_replicates_same(self):
        table = ColumnTable.from_default(replicates=4)
        table.set_replicates(4)
        assert table.n_replicates == 4


class TestColumnTableSerialization:
    """序列化测试"""

    def test_to_dict_roundtrip(self):
        df = pd.DataFrame({"A": [1.0, None], "B": [3.0, 4.0]})
        table = ColumnTable.from_dataframe(df, "Test")
        result = table.to_dict()
        assert result["name"] == "Test"
        assert result["groups"] == ["A", "B"]
        assert "data" in result
        # None → null 兼容
        assert result["data"]["A"] == [1.0, None]
