"""
测试 GroupedData 数据结构 —— 核心数据层
"""
import numpy as np
from bioplot.plots.grouped_data import GroupedData


class TestGroupedData:
    """GroupedData 数据类单元测试"""

    def test_from_wide_format_single_series(self):
        """宽格式 → 单系列 GroupedData"""
        gdata = GroupedData.from_wide_format(
            [np.array([1.0, 2.0, 3.0]), np.array([4.0, 5.0, 6.0])],
            ["Control", "Treatment"],
        )
        assert gdata.n_categories == 2
        assert gdata.n_series == 1
        assert gdata.is_single_series
        assert not gdata.is_empty
        assert gdata.categories == ["Control", "Treatment"]
        assert gdata.series_labels == ["Value"]
        assert np.allclose(gdata.values[0][0], [1.0, 2.0, 3.0])
        assert np.allclose(gdata.values[1][0], [4.0, 5.0, 6.0])

    def test_from_groupby_multi_series(self):
        """groupby 聚合 → 多系列 GroupedData"""
        gdata = GroupedData.from_groupby(
            ["Control", "DrugA"],
            ["Weight", "Height"],
            [
                [np.array([21.0, 22.0]), np.array([10.0, 11.0])],
                [np.array([25.0, 26.0]), np.array([12.0, 13.0])],
            ],
        )
        assert gdata.n_categories == 2
        assert gdata.n_series == 2
        assert gdata.is_multi_series
        assert gdata.values[0][0][0] == 21.0
        assert gdata.values[1][1][0] == 12.0

    def test_as_category_groups(self):
        """as_category_groups 转换为柱状图/箱线图格式"""
        gdata = GroupedData.from_groupby(
            ["A", "B"],
            ["X"],
            [[np.array([1, 2])], [np.array([3, 4])]],
        )
        groups = gdata.as_category_groups()
        assert len(groups) == 2
        assert groups[0][0][0] == 1
        assert groups[1][0][0] == 3

    def test_as_series_lines(self):
        """as_series_lines 转换为折线图格式"""
        gdata = GroupedData.from_groupby(
            ["T1", "T2"],
            ["S1", "S2"],
            [
                [np.array([1, 2]), np.array([3, 4])],
                [np.array([5, 6]), np.array([7, 8])],
            ],
        )
        lines = gdata.as_series_lines()
        assert len(lines) == 2  # 2 个系列
        assert len(lines[0]) == 2  # 每个系列 2 个时间点
        assert np.allclose(lines[0][0], [1, 2])

    def test_empty_data(self):
        """空数据 → is_empty = True"""
        gdata = GroupedData.from_wide_format([], [])
        assert gdata.is_empty

    def test_get_flat_data(self):
        """get_flat_data 兼容旧代码"""
        gdata = GroupedData.from_wide_format(
            [np.array([1.0]), np.array([2.0])],
            ["A", "B"],
        )
        flat = gdata.get_flat_data()
        assert len(flat) == 2
        assert flat[0][0] == 1.0


class TestGroupedDataEdgeCases:
    """边界情况测试"""

    def test_single_category(self):
        gdata = GroupedData.from_wide_format(
            [np.array([1.0, 2.0])],
            ["Only"],
        )
        assert gdata.n_categories == 1
        assert not gdata.is_empty

    def test_nan_handling(self):
        """NaN 值应被保留在原始数据中（由图表层自行处理）"""
        gdata = GroupedData.from_wide_format(
            [np.array([1.0, np.nan, 3.0])],
            ["A"],
        )
        assert len(gdata.values[0][0]) == 3
        assert np.isnan(gdata.values[0][0][1])
