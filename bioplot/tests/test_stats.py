"""
测试统计分析模块 —— t 检验 & ANOVA
"""
import numpy as np
from bioplot.stats.ttest import unpaired_ttest, paired_ttest
from bioplot.stats.anova import one_way_anova


class TestTTest:
    """t 检验单元测试"""

    def test_unpaired_significant(self):
        """两组差异显著"""
        data1 = np.array([10, 11, 12, 10, 11])
        data2 = np.array([20, 22, 21, 23, 20])
        result = unpaired_ttest(data1, data2, "Ctrl", "Treat")
        assert result.p_value < 0.01
        assert result.significance in ("**", "***", "****")
        assert result.effect_size > 1.0  # Cohen's d 应该很大

    def test_unpaired_not_significant(self):
        """两组差异不显著"""
        data1 = np.array([10, 11, 12, 10, 11])
        data2 = np.array([10, 12, 11, 10, 12])
        result = unpaired_ttest(data1, data2)
        assert result.p_value > 0.05
        assert result.significance == "ns"

    def test_paired_significant(self):
        """配对 t 检验显著差异"""
        before = np.array([100, 110, 105, 108, 102])
        after = np.array([80, 85, 82, 83, 79])
        result = paired_ttest(before, after, "Before", "After")
        assert result.p_value < 0.01
        assert "Paired t-test" in result.method

    def test_unpaired_small_sample(self):
        """样本量不足 → 返回 NaN"""
        result = unpaired_ttest(
            np.array([1.0]),
            np.array([2.0]),
        )
        assert np.isnan(result.p_value)

    def test_descriptive_stats(self):
        """描述性统计包含在 summary 中"""
        data1 = np.array([1.0, 2.0, 3.0])
        data2 = np.array([4.0, 5.0, 6.0])
        result = unpaired_ttest(data1, data2, "A", "B")
        assert "N" in result.summary
        assert "Mean" in result.summary


class TestANOVA:
    """ANOVA 单元测试"""

    def test_three_groups_significant(self):
        """3 组显著差异"""
        data = [
            np.array([10, 11, 10, 12, 11]),
            np.array([20, 22, 21, 23, 20]),
            np.array([30, 32, 31, 33, 30]),
        ]
        result = one_way_anova(data, ["Low", "Mid", "High"])
        assert result.p_value < 0.01
        assert "One-way ANOVA" in result.method

    def test_identical_groups(self):
        """3 组无差异"""
        data = [
            np.array([10, 11, 10, 12, 11]),
            np.array([10, 11, 10, 12, 11]),
            np.array([10, 11, 10, 12, 11]),
        ]
        result = one_way_anova(data, ["A", "B", "C"])
        assert result.p_value > 0.05
        assert result.significance == "ns"

    def test_post_hoc_with_significance(self):
        """显著 ANOVA → 有事后检验结果"""
        data = [
            np.array([10, 11, 10, 12, 11, 10]),
            np.array([20, 22, 21, 23, 20, 22]),
            np.array([14, 15, 13, 14, 16, 15]),
        ]
        result = one_way_anova(data, ["Ctrl", "High", "Low"])
        if result.p_value < 0.05:
            assert result.post_hoc is not None
            assert len(result.post_hoc) >= 1

    def test_two_groups_valid(self):
        """2 组也应能运行 ANOVA"""
        data = [
            np.array([10, 11, 10]),
            np.array([20, 22, 21]),
        ]
        result = one_way_anova(data, ["A", "B"])
        assert result.method is not None

    def test_insufficient_groups(self):
        """不足 2 组 → 返回 NaN"""
        result = one_way_anova([np.array([1.0, 2.0])], ["A"])
        assert np.isnan(result.p_value)

    def test_effect_size_eta_sq(self):
        """η² 效应量在合理范围"""
        data = [
            np.array([10, 11, 10, 12, 11]),
            np.array([30, 32, 31, 33, 30]),
        ]
        result = one_way_anova(data, ["A", "B"])
        assert 0 <= result.effect_size <= 1.0


class TestNonParametric:
    """非参数检验单元测试"""

    def test_mann_whitney_significant(self):
        """两组显著差异（M-W U）"""
        from bioplot.stats.nonparametric import mann_whitney_u
        data1 = np.array([10, 11, 12, 13, 14, 15])
        data2 = np.array([30, 32, 31, 33, 34, 35])
        result = mann_whitney_u(data1, data2, "Ctrl", "Treat")
        assert result.p_value < 0.05
        assert result.significance != "ns"

    def test_mann_whitney_no_difference(self):
        """两组无差异（M-W U）"""
        from bioplot.stats.nonparametric import mann_whitney_u
        data1 = np.array([10, 11, 12, 13, 14])
        data2 = np.array([10, 11, 12, 13, 14])
        result = mann_whitney_u(data1, data2, "A", "B")
        assert result.p_value > 0.05
        assert result.significance == "ns"

    def test_wilcoxon_significant(self):
        """配对 Wilcoxon 显著差异 — 需要足够大的样本量和差值"""
        from bioplot.stats.nonparametric import wilcoxon_signed_rank
        np.random.seed(42)
        n = 10
        before = np.random.normal(10, 2, n)
        after = before + np.random.normal(15, 1, n)  # 明显偏移
        result = wilcoxon_signed_rank(before, after, "Before", "After")
        assert result.p_value < 0.05
        assert result.significance != "ns"

    def test_kruskal_wallis_significant(self):
        """3 组 Kruskal-Wallis 显著差异"""
        from bioplot.stats.nonparametric import kruskal_wallis
        data = [
            np.array([10, 11, 10, 12, 11, 10]),
            np.array([20, 22, 21, 23, 20, 22]),
            np.array([30, 32, 31, 33, 30, 31]),
        ]
        result = kruskal_wallis(data, ["Low", "Mid", "High"])
        assert result.p_value < 0.05
        assert result.significance != "ns"
        # 显著时应有事后检验
        if result.p_value < 0.05:
            assert result.post_hoc is not None
