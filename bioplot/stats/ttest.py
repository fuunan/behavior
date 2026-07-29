"""
t 检验模块 —— 独立样本 / 配对 t 检验
"""

import numpy as np
from scipy import stats as scipy_stats
from .base import StatsResult, StatsChecker, AssumptionResult


def unpaired_ttest(data1: np.ndarray, data2: np.ndarray,
                   name1="Group 1", name2="Group 2") -> StatsResult:
    """
    独立样本 t 检验（Welch's t-test，不假设方差齐）

    Parameters:
    -----------
    data1, data2 : 两组数据
    name1, name2 : 分组名称

    Returns:
    --------
    StatsResult
    """
    n1, n2 = len(data1), len(data2)
    if n1 < 2 or n2 < 2:
        return StatsResult(
            method=f"Unpaired t-test: {name1} vs {name2}",
            test_statistic=np.nan,
            p_value=np.nan,
            significance="ns",
            summary="样本量不足，无法进行 t 检验",
        )

    # Welch's t-test（不假设方差齐）
    t_stat, p_value = scipy_stats.ttest_ind(data1, data2, equal_var=False)

    # Cohen's d 效应量
    pooled_sd = np.sqrt((np.std(data1, ddof=1)**2 + np.std(data2, ddof=1)**2) / 2)
    cohens_d = (np.mean(data1) - np.mean(data2)) / pooled_sd if pooled_sd > 0 else 0

    # 前提条件
    checker = StatsChecker()
    normality = checker.check_normality([data1, data2])
    equal_var = checker.check_equal_variance([data1, data2])

    # 构建摘要
    lines = [
        f"=== Unpaired t-test (Welch's) ===",
        f"Comparison: {name1} vs {name2}",
        f"",
        f"  Group            N     Mean     SD      SEM",
        f"  {name1:<15} {n1:>5}  {np.mean(data1):>7.3f} {np.std(data1, ddof=1):>7.3f} {np.std(data1, ddof=1)/np.sqrt(n1):>7.3f}",
        f"  {name2:<15} {n2:>5}  {np.mean(data2):>7.3f} {np.std(data2, ddof=1):>7.3f} {np.std(data2, ddof=1)/np.sqrt(n2):>7.3f}",
        f"",
        f"  t = {t_stat:.4f}, df ≈ {min(n1, n2)-1:.0f}",
        f"  p = {p_value:.6f}  {StatsResult.p_to_significance(p_value)}",
        f"  Cohen's d = {abs(cohens_d):.3f}",
        f"",
        f"=== Assumption Checks ===",
        f"  Normality ({name1}): {normality['Group_0'].interpretation}",
        f"  Normality ({name2}): {normality['Group_1'].interpretation}",
        f"  Equal variance: {equal_var.interpretation}",
    ]

    return StatsResult(
        method=f"Unpaired t-test: {name1} vs {name2}",
        test_statistic=round(t_stat, 4),
        p_value=round(p_value, 6),
        significance=StatsResult.p_to_significance(p_value),
        effect_size=round(abs(cohens_d), 3),
        assumptions={
            "normality": {
                name1: normality["Group_0"].__dict__,
                name2: normality["Group_1"].__dict__,
            },
            "equal_variance": equal_var.__dict__,
        },
        summary="\n".join(lines),
    )


def paired_ttest(data1: np.ndarray, data2: np.ndarray,
                 name1="Before", name2="After") -> StatsResult:
    """
    配对 t 检验（适用于自身前后对照）

    Parameters:
    -----------
    data1, data2 : 两组配对数据（长度必须相等）
    """
    n = len(data1)
    if n < 3:
        return StatsResult(
            method=f"Paired t-test: {name1} vs {name2}",
            test_statistic=np.nan,
            p_value=np.nan,
            significance="ns",
            summary="样本量不足，无法进行配对 t 检验",
        )

    t_stat, p_value = scipy_stats.ttest_rel(data1, data2)
    diff = data1 - data2
    cohens_d = np.mean(diff) / np.std(diff, ddof=1) if np.std(diff, ddof=1) > 0 else 0

    lines = [
        f"=== Paired t-test ===",
        f"Comparison: {name1} vs {name2}",
        f"",
        f"  N = {n}",
        f"  Mean difference = {np.mean(data1 - data2):.4f}",
        f"  t = {t_stat:.4f}, df = {n-1}",
        f"  p = {p_value:.6f}  {StatsResult.p_to_significance(p_value)}",
        f"  Cohen's d = {abs(cohens_d):.3f}",
    ]

    return StatsResult(
        method=f"Paired t-test: {name1} vs {name2}",
        test_statistic=round(t_stat, 4),
        p_value=round(p_value, 6),
        significance=StatsResult.p_to_significance(p_value),
        effect_size=round(abs(cohens_d), 3),
        summary="\n".join(lines),
    )
