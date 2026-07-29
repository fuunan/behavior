"""
测试数据变换工具 —— log2 / zscore / %Control / minmax
"""
import numpy as np
import pytest
from bioplot.core.transforms import (
    log2_transform, zscore_transform,
    percent_of_control, min_max_normalize,
)


class TestLog2Transform:
    """log2 变换测试"""

    def test_basic(self):
        result = log2_transform(np.array([1.0, 2.0, 4.0]))
        expected = np.log2(np.array([2.0, 3.0, 5.0]))  # x + 1
        assert np.allclose(result, expected)

    def test_default_offset_handles_zeros(self):
        """offset=1 可处理含零的列（避免 log2(0)）"""
        result = log2_transform(np.array([0.0, 1.0, 3.0]))
        assert np.allclose(result, np.log2(np.array([1.0, 2.0, 4.0])))
        assert not np.any(np.isinf(result))

    def test_custom_offset(self):
        result = log2_transform(np.array([0.0, 1.0]), offset=0.5)
        assert np.allclose(result, np.log2(np.array([0.5, 1.5])))

    def test_negative_values(self):
        """offset 足够大时负值也能工作"""
        result = log2_transform(np.array([-0.5, 0.5]), offset=2.0)
        assert np.allclose(result, np.log2(np.array([1.5, 2.5])))

    def test_single_value(self):
        result = log2_transform(np.array([7.0]))
        assert np.allclose(result, np.log2(8.0))


class TestZScoreTransform:
    """Z-Score 标准化测试"""

    def test_basic(self):
        result = zscore_transform(np.array([1.0, 2.0, 3.0]))
        assert abs(np.mean(result)) < 1e-10
        assert abs(np.std(result, ddof=1) - 1.0) < 1e-10

    def test_constant_input(self):
        """所有值相同 → std=0 → 返回全零"""
        result = zscore_transform(np.array([5.0, 5.0, 5.0]))
        assert np.allclose(result, 0.0)

    def test_negative_values(self):
        result = zscore_transform(np.array([-10.0, 0.0, 10.0]))
        assert abs(np.mean(result)) < 1e-10
        assert abs(np.std(result, ddof=1) - 1.0) < 1e-10


class TestPercentOfControl:
    """%Control 变换测试"""

    def test_basic(self):
        """以第一个值为对照"""
        result = percent_of_control(np.array([10.0, 5.0, 20.0]))
        expected = np.array([100.0, 50.0, 200.0])
        assert np.allclose(result, expected)

    def test_explicit_control(self):
        result = percent_of_control(np.array([5.0, 10.0, 20.0]), control_value=10.0)
        expected = np.array([50.0, 100.0, 200.0])
        assert np.allclose(result, expected)

    def test_control_zero_raises(self):
        """对照值为 0 → 抛出 ValueError"""
        with pytest.raises(ValueError, match="对照值不能为 0"):
            percent_of_control(np.array([0.0, 1.0, 2.0]))

    def test_fractional_control(self):
        result = percent_of_control(np.array([0.2, 0.1, 0.4]), control_value=0.2)
        expected = np.array([100.0, 50.0, 200.0])
        assert np.allclose(result, expected)


class TestMinMaxNormalize:
    """Min-Max 归一化测试"""

    def test_basic(self):
        result = min_max_normalize(np.array([10.0, 20.0, 30.0]))
        expected = np.array([0.0, 0.5, 1.0])
        assert np.allclose(result, expected)

    def test_constant_input(self):
        """所有值相同 → 返回全零"""
        result = min_max_normalize(np.array([5.0, 5.0, 5.0]))
        assert np.allclose(result, 0.0)

    def test_negative_values(self):
        result = min_max_normalize(np.array([-10.0, 0.0, 10.0]))
        expected = np.array([0.0, 0.5, 1.0])
        assert np.allclose(result, expected)

    def test_single_value(self):
        result = min_max_normalize(np.array([42.0]))
        assert np.allclose(result, 0.0)
