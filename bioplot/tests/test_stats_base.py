"""
测试统计基类 —— StatsResult / StatsChecker / AssumptionResult
"""
import numpy as np
from bioplot.stats.base import StatsResult, StatsChecker, AssumptionResult


class TestStatsResult:
    """StatsResult 数据类测试"""

    def test_p_to_significance(self):
        """p → 星号映射"""
        assert StatsResult.p_to_significance(0.5) == "ns"
        assert StatsResult.p_to_significance(0.03) == "*"
        assert StatsResult.p_to_significance(0.005) == "**"
        assert StatsResult.p_to_significance(0.0005) == "***"
        assert StatsResult.p_to_significance(0.00005) == "****"

    def test_p_to_significance_boundary(self):
        """边界值测试 — 严格不等号 p < threshold"""
        assert StatsResult.p_to_significance(0.05) == "ns"    # 0.05 not < 0.05
        assert StatsResult.p_to_significance(0.049) == "*"
        assert StatsResult.p_to_significance(0.01) == "*"     # 0.01 < 0.05 但 not < 0.01
        assert StatsResult.p_to_significance(0.009) == "**"   # 0.009 < 0.01
        assert StatsResult.p_to_significance(0.001) == "**"   # 0.001 < 0.05 但 not < 0.001
        assert StatsResult.p_to_significance(0.0009) == "***" # 0.0009 < 0.001
        assert StatsResult.p_to_significance(0.0001) == "***" # 0.0001 not < 0.0001 → falls to ***
        assert StatsResult.p_to_significance(0.000099) == "****"

    def test_p_to_significance_exact_zeros(self):
        assert StatsResult.p_to_significance(0.0) == "****"

    def test_p_to_significance_nan(self):
        """NaN 返回 ns"""
        assert StatsResult.p_to_significance(float('nan')) == "ns"

    def test_full_result_construction(self):
        result = StatsResult(
            method="t-test",
            test_statistic=2.5,
            p_value=0.013,
            significance="*",
            effect_size=0.8,
            post_hoc=None,
            assumptions={},
            summary="Test passed",
        )
        assert result.method == "t-test"
        assert result.test_statistic == 2.5
        assert result.p_value == 0.013
        assert result.effect_size == 0.8


class TestStatsChecker:
    """StatsChecker 前提条件检验测试"""

    def test_check_normality_normal_data(self):
        """正态分布数据应通过 Shapiro-Wilk 检验"""
        rng = np.random.default_rng(42)
        data = [rng.normal(0, 1, 30), rng.normal(0, 1, 30)]
        results = StatsChecker.check_normality(data, ["A", "B"])
        assert "A" in results
        assert "B" in results
        assert results["A"].test_name == "Shapiro-Wilk"
        # 正态数据大概率 p >= 0.05
        assert results["A"].statistic > 0.9

    def test_check_normality_small_sample(self):
        """样本量 < 3 → 返回不可检验结果"""
        data = [np.array([1.0, 2.0])]
        results = StatsChecker.check_normality(data, ["Tiny"])
        assert results["Tiny"].passed == False
        assert np.isnan(results["Tiny"].statistic)
        assert "样本量不足" in results["Tiny"].interpretation

    def test_check_normality_auto_names(self):
        """未提供名称 → 自动生成 Group_0, Group_1"""
        data = [np.array([1.0, 2.0, 3.0, 4.0, 5.0])]
        results = StatsChecker.check_normality(data)
        assert "Group_0" in results

    def test_check_equal_variance_similar(self):
        """方差相似的组 → 通过 Levene 检验"""
        rng = np.random.default_rng(42)
        data = [rng.normal(10, 2, 30), rng.normal(12, 2, 30)]
        result = StatsChecker.check_equal_variance(data)
        assert result.test_name == "Levene"
        # 大概率通过
        assert result.passed

    def test_check_equal_variance_different(self):
        """方差差异大的组 → 不通过 Levene 检验"""
        rng = np.random.default_rng(42)
        data = [rng.normal(10, 1, 30), rng.normal(12, 10, 30)]
        result = StatsChecker.check_equal_variance(data)
        assert result.test_name == "Levene"
        # 大概率不通过
        assert not result.passed or result.p_value < 0.1

    def test_check_equal_variance_insufficient(self):
        """不足2组 → 返回不可用结果"""
        result = StatsChecker.check_equal_variance([np.array([1.0, 2.0])])
        assert result.passed == False
        assert "需要至少2组" in result.interpretation


class TestAssumptionResult:
    """AssumptionResult 数据类测试"""

    def test_construction(self):
        ar = AssumptionResult(
            test_name="MyTest",
            statistic=0.95,
            p_value=0.42,
            passed=True,
            interpretation="一切正常",
        )
        assert ar.test_name == "MyTest"
        assert ar.passed
        assert ar.statistic == 0.95
