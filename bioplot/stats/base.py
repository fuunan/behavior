"""
统计分析基类 —— 统一的统计结果数据结构和通用工具
"""

from dataclasses import dataclass, field
import numpy as np
from scipy import stats as scipy_stats


@dataclass
class StatsResult:
    """统一的统计分析结果容器"""
    method: str                        # "Unpaired t-test" 等
    test_statistic: float              # t值 / F值 / χ²值
    p_value: float
    significance: str                  # "ns" / "*" / "**" / "***" / "****"
    effect_size: float | None = None   # Cohen's d / η²
    post_hoc: list[dict] | None = None # 事后检验结果 [{group1, group2, p_value, significance}, ...]
    assumptions: dict = field(default_factory=dict)  # {"normality": {...}, "equal_variance": {...}}
    summary: str = ""                  # 完整统计输出文本（类似 Prism 格式）

    @classmethod
    def p_to_significance(cls, p: float) -> str:
        """p 值 → 显著性星号"""
        if p < 0.0001:
            return "****"
        elif p < 0.001:
            return "***"
        elif p < 0.01:
            return "**"
        elif p < 0.05:
            return "*"
        return "ns"


@dataclass 
class AssumptionResult:
    """前提条件检验结果"""
    test_name: str       # "Shapiro-Wilk" / "Levene"
    statistic: float     # W 统计量 / 检验统计量
    p_value: float
    passed: bool         # p >= 0.05 表示满足假设
    interpretation: str  # 人类可读的解释


class StatsChecker:
    """前提条件检验工具集"""

    @staticmethod
    def check_normality(data: list[np.ndarray],
                        group_names: list[str] | None = None) -> dict[str, AssumptionResult]:
        """
        Shapiro-Wilk 正态性检验（每组独立检验）

        Parameters:
        -----------
        data : 每组数据数组的列表
        group_names : 可选的分组名列表，若提供则用作 dict key，否则使用 "Group_0", "Group_1"...

        Returns:
        --------
        {"GroupA": AssumptionResult, "GroupB": ...}
        """
        names = group_names if group_names else [f"Group_{i}" for i in range(len(data))]
        results = {}
        for i, group_data in enumerate(data):
            n = len(group_data)
            if n < 3:
                results[names[i]] = AssumptionResult(
                    test_name="Shapiro-Wilk",
                    statistic=np.nan,
                    p_value=np.nan,
                    passed=False,
                    interpretation=f"样本量不足（n={n}），无法检验正态性",
                )
                continue
            stat, p = scipy_stats.shapiro(group_data)
            results[names[i]] = AssumptionResult(
                test_name="Shapiro-Wilk",
                statistic=round(stat, 4),
                p_value=round(p, 4),
                passed=p >= 0.05,
                interpretation=f"{'符合' if p >= 0.05 else '不符合'}正态分布 (W={stat:.3f}, p={p:.4f})",
            )
        return results

    @staticmethod
    def check_equal_variance(data: list[np.ndarray]) -> AssumptionResult:
        """
        Levene 方差齐性检验

        Parameters:
        -----------
        data : 每组数据数组的列表（至少2组）

        Returns:
        --------
        AssumptionResult
        """
        if len(data) < 2:
            return AssumptionResult(
                test_name="Levene",
                statistic=np.nan,
                p_value=np.nan,
                passed=False,
                interpretation="需要至少2组数据",
            )

        # 过滤掉空组
        valid = [d for d in data if len(d) > 0]
        if len(valid) < 2:
            return AssumptionResult(
                test_name="Levene", statistic=np.nan, p_value=np.nan,
                passed=False,
                interpretation="有效数据组不足",
            )

        stat, p = scipy_stats.levene(*valid)
        return AssumptionResult(
            test_name="Levene",
            statistic=round(stat, 4),
            p_value=round(p, 4),
            passed=p >= 0.05,
            interpretation=f"{'方差' if p >= 0.05 else '不'}齐 (F={stat:.3f}, p={p:.4f})",
        )
